"""Conveniences specific to the installed, runtime-bound command."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from .evidence import incomplete
from .local import exists, linked

ROOT = Path(__file__).resolve().parents[1]
LAST = "last-workspace.json"


def version() -> str:
    # Source ZIPs have no Git metadata. Identify this CLI build without
    # advertising a release tag that has not been published.
    digest = hashlib.sha256()
    for path in sorted((ROOT / "oee_workspace").glob("*.py")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    toolkit = json.loads((ROOT / "oee-toolkit.lock.json").read_bytes())
    course = json.loads((ROOT / "oee-curriculum.lock.json").read_bytes())
    return (f"OEE Workspace source build {digest.hexdigest()[:12]} "
            f"(Toolkit {toolkit['toolVersion']}, curriculum {course['releaseId']})")


def remember(runtime: Path, root: Path) -> None:
    """Only called after verification and successful local server activation."""
    target = runtime / LAST
    try:
        if linked(target) or (exists(target) and not target.is_file()):
            raise OSError("unsafe preference file")
        with tempfile.TemporaryDirectory(dir=runtime, prefix=".oee-pref-") as staging:
            temp = Path(staging) / LAST
            temp.write_text(json.dumps({"folder": str(root)}), encoding="utf-8")
            temp.chmod(0o600)
            os.replace(temp, target)
    except OSError:
        print("Could not remember this folder. Use oee-workspace open PATH next time.",
              file=sys.stderr)


def previous(runtime: Path) -> Path | None:
    target = runtime / LAST
    if not exists(target):
        return None
    try:
        if linked(target) or not target.is_file() or target.stat().st_size > 1024 * 1024:
            raise ValueError
        folder = Path(json.loads(target.read_bytes())["folder"])
        if folder.is_absolute() and not linked(folder) and folder.is_dir():
            return folder
    except (OSError, ValueError, KeyError, TypeError):
        pass
    print("The last folder is unavailable. Choose an existing folder or create a new one.",
          file=sys.stderr)
    return None


def default_folder() -> Path:
    return Path.home() / "OEE Study"


def choose(runtime: Path, *, no_browser: bool, create: bool = False) -> tuple[Path, bool]:
    folder = None if create else previous(runtime)
    if folder is not None:
        return folder, False
    hint = "Use oee-workspace create PATH or oee-workspace open PATH."
    if no_browser or not sys.stdin.isatty() or not sys.stderr.isatty():
        incomplete(hint, "WSC003")
    try:
        print("Choose a study folder. Your work stays on this computer.")
        choice = "1" if create else input("[1] Create a new folder  [2] Open an existing folder  [Enter] Cancel: ").strip()
        if choice in ("1", "2"):
            default = default_folder()
            path = input(f"Folder path (without quotes) [Enter = {default}]: ").strip()
            if path:
                return Path(path).expanduser(), choice == "1"
            if choice == "1":
                # Pressing Enter at the path prompt uses the home-folder
                # default: create it on a first run, reopen it afterwards.
                return default, not default.exists()
            if default.exists():
                return default, False
    except (EOFError, KeyboardInterrupt):
        pass
    incomplete("No folder selected. " + hint, "WSC003")
