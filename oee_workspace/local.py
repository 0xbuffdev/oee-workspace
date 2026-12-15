"""Local workspace publication shared by the Python CLI.

Publication stages writes before committing them to the learner's filesystem.
Existing-file updates require explicit revision checks.
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
import stat
import re
from pathlib import Path
import shutil
import tempfile

class PublicationError(Exception):
    pass

class PublicationConflict(PublicationError):
    pass


class NoteSaveConflict(PublicationConflict):
    def __init__(self, message: str, recovery: Path):
        super().__init__(message)
        self.recovery = recovery


NOTE_ROOT = Path("notes")
NOTE_RECOVERY = NOTE_ROOT / ".oee-note-saves"


def note_relative(relative: Path) -> Path:
    """Validate one relative Markdown note path under notes/."""
    if (relative.suffix != ".md" or not relative.is_relative_to(NOTE_ROOT)
            or relative == NOTE_ROOT):
        raise PublicationError("provide a relative Markdown path in notes")
    return relative

def exists(path: Path) -> bool:
    return os.path.lexists(path)

def linked(path: Path) -> bool:
    """Reject symlinks and Windows reparse points, including junctions."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return (stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    ))


# Windows device names are reserved even with an extension, including
# superscript digits 1–3. Strip spaces before the extension as Windows does.
_WINDOWS_DEVICES = frozenset(
    ("CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$")
    + tuple(prefix + digit for prefix in ("COM", "LPT")
            for digit in "123456789¹²³")
)


def windows_reserved_name(component: str) -> bool:
    return component.split(".", 1)[0].rstrip(" ").upper() in _WINDOWS_DEVICES


def relative_destination(path: Path) -> Path:
    if path.is_absolute() or path.drive or not path.parts:
        raise PublicationError("output must be a confined relative workspace path")
    for part in path.parts:
        if (part in ("", ".", "..") or part.endswith((".", " "))
                or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', part)
                or windows_reserved_name(part)):
            raise PublicationError("unsafe relative publication destination")
    return path


def inspect_destination(root: Path, relative: Path) -> Path:
    """Read-only preflight; never follow a linked destination component."""
    real_directory(root, "workspace root")
    relative_destination(relative)
    target = root / relative
    current = root
    for part in relative.parts[:-1]:
        current /= part
        if exists(current):
            real_directory(current, "destination parent")
    if exists(target) and (linked(target) or not target.is_file()):
        raise PublicationError("destination is not a real file: " + relative.as_posix())
    return target


def real_directory(path: Path, label: str) -> None:
    if linked(path) or not path.is_dir():
        raise PublicationError(f"{label} is not a real directory: {path}")

def workspace_root(directory: Path) -> Path:
    directory = Path(directory).expanduser()
    if linked(directory) or not directory.is_dir():
        raise PublicationError(f"learner destination must exist and not be a symlink: {directory}")
    root = directory.resolve(strict=True)
    return root

def safe_parents(root: Path, relative: Path) -> None:
    """Make missing parent directories, rejecting a symlink at every component."""
    relative_destination(relative)
    current = root
    for name in relative.parts[:-1]:
        if name in ("", ".", ".."):
            raise PublicationError("unsafe relative publication destination")
        current = current / name
        if exists(current):
            real_directory(current, "destination parent")
        else:
            current.mkdir()
            real_directory(current, "destination parent")

def publish(root: Path, stage: Path, destinations: list[Path]) -> list[Path]:
    """Publish fully staged course/project directories without touching existing ones.

    Multiple top-level directories cannot be renamed atomically together.
    If a normal late error occurs, newly owned published directories are
    rolled back when they still match their staged file bytes. If another
    process has modified them, preserve them rather than deleting learner work.
    OS process termination/power loss can leave a partially published tree.
    """
    root, stage = Path(root), Path(stage)
    real_directory(root, "workspace root")
    real_directory(stage, "staging directory")
    if stage.parent != root or not stage.name.startswith(".oee-stage-"):
        raise PublicationError("stage must be directly inside workspace")
    if not destinations or len(set(destinations)) != len(destinations):
        raise PublicationError("empty or repeated destinations")
    for rel in destinations:
        if rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts):
            raise PublicationError("invalid relative destination")
        source, target = stage / rel, root / rel
        real_directory(source, "staged output")
        if exists(target):
            raise PublicationError(f"destination already exists; nothing overwritten: {target}")
        current = root
        for part in rel.parts[:-1]:
            current /= part
            if exists(current):
                real_directory(current, "destination parent")

    # Record exactly what belongs to the new staged output for safe rollback.
    import hashlib
    def fingerprint(directory: Path) -> tuple:
        result = []
        for path in sorted(directory.rglob("*")):
            rel = path.relative_to(directory).as_posix()
            if path.is_symlink():
                raise PublicationError("symlink found inside generated output")
            if path.is_file():
                result.append((rel, "file", hashlib.sha256(path.read_bytes()).hexdigest()))
            elif path.is_dir():
                result.append((rel, "dir", None))
            else:
                raise PublicationError("unsupported generated entry type")
        return tuple(result)

    staged_fingerprints = {rel: fingerprint(stage / rel) for rel in destinations}
    installed: list[Path] = []
    try:
        for rel in destinations:
            safe_parents(root, rel)
            target = root / rel
            if exists(target):
                raise PublicationError(f"destination appeared during publication: {target}")
            os.rename(stage / rel, target)
            installed.append(target)
    except (OSError, PublicationError) as exc:
        retained = []
        for target in reversed(installed):
            rel = target.relative_to(root)
            try:
                if (target.is_symlink() or not target.is_dir() or
                        fingerprint(target) != staged_fingerprints[rel]):
                    retained.append(str(rel))
                else:
                    shutil.rmtree(target)
            except OSError:
                retained.append(str(rel))
        if retained:
            raise PublicationError(
                f"publication failed; changed/generated directories were preserved: {retained}; {exc}"
            ) from exc
        raise PublicationError(f"publication failed, new files rolled back: {exc}") from exc
    return installed

def publish_file_new(root: Path, rel: Path, data: bytes) -> Path:
    """Write a private temporary file and atomically link it into an absent path.

    A hard link is intentionally used instead of os.replace/os.rename, which
    would silently overwrite an existing file on some supported platforms.
    Unsupported hard-link filesystems fail safely, never fall back to clobber.
    """
    real_directory(root, "workspace root")
    relative_destination(rel)
    inspect_destination(root, rel)
    safe_parents(root, rel)
    target = root / rel
    if exists(target):
        raise PublicationError(f"output already exists: {rel.as_posix()}")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=target.parent, prefix=f".{target.name}.", suffix=".tmp",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if exists(target):
            raise PublicationError(f"output appeared during staging: {rel.as_posix()}")
        os.link(temporary, target)
    except OSError as exc:
        raise PublicationError(f"cannot safely publish new file {rel.as_posix()}: {exc}") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return target


def replace_file_at_revision(root: Path, rel: Path, previous: bytes, data: bytes) -> None:
    """Serialize cooperating writers and compare the original bytes before replacement."""
    target = inspect_destination(root, rel)
    guard = inspect_destination(root, rel.with_name(f".{rel.name}.lock"))
    try:
        guard.touch(exist_ok=False)
    except FileExistsError as exc:
        raise PublicationConflict("another update is in progress") from exc

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=target.parent, prefix=f".{target.name}.",
            suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        target = inspect_destination(root, rel)
        try:
            with target.open("rb") as stream:
                current = stream.read(len(previous) + 1)
        except FileNotFoundError as exc:
            raise PublicationConflict("the file disappeared before it could be saved") from exc
        if current != previous:
            raise PublicationConflict("the file changed during the update; reopen it before saving")
        os.replace(temporary, target)
    finally:
        try:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        finally:
            guard.unlink(missing_ok=True)


def save_note_at_revision(root: Path, rel: Path, previous: bytes, data: bytes) -> None:
    """Save a browser draft and retain the inode displaced by an external editor race."""
    note_relative(rel)
    inspect_destination(root, rel)
    versions = NOTE_RECOVERY / rel.parent.relative_to(NOTE_ROOT) / rel.name
    safe_parents(root, versions / "draft.md")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = Path(tempfile.mkdtemp(prefix=f"{stamp}-", dir=root / versions))
    recovery = folder.relative_to(root)
    draft = folder / "draft.md"
    displaced = recovery / "previous.md"

    # Keep an independent snapshot of the intended bytes. The published inode
    # can subsequently be changed in place by an editor.
    with draft.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())

    def matches(path: Path, snapshot: bytes) -> bool:
        with inspect_destination(root, path).open("rb") as stream:
            return stream.read(len(snapshot) + 1) == snapshot

    # Moving to a fresh name retains whatever inode was at the note path at
    # that instant, including writes made after the form revision was checked.
    try:
        target = inspect_destination(root, rel)
        os.rename(target, root / displaced)
    except (OSError, PublicationError) as exc:
        raise NoteSaveConflict("The note could not be moved for saving. Check the current file.",
                               recovery) from exc

    try:
        if not matches(displaced, previous):
            raise PublicationConflict("The note was edited during the save.")
        # If an editor recreated the note after the move, publication fails
        # without replacing it. Restore the displaced note only into an empty path.
        publish_file_new(root, rel, data)
    except (OSError, PublicationError) as exc:
        try:
            retained = inspect_destination(root, displaced)
            if not exists(inspect_destination(root, rel)):
                os.link(retained, target)
        except (OSError, PublicationError):
            # The recovery directory still holds both versions.
            pass
        raise NoteSaveConflict("The note could not be saved over the current file.", recovery) from exc

    # An editor with an open descriptor can still modify the displaced inode.
    # Keep it permanently recoverable even if that write happens after we return.
    try:
        unchanged = matches(displaced, previous) and matches(rel, data)
    except (PublicationError, OSError):
        unchanged = False
    if not unchanged:
        raise NoteSaveConflict("A file changed during the save. Check the current note.", recovery)
