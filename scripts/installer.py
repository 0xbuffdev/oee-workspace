"""Install OEE Workspace for this user. The application and study folders stay separate."""
from __future__ import annotations

import sys

if __name__ == "__main__" and not sys.flags.isolated:
    # Keep imports in the installer and its children independent of PYTHONPATH.
    import subprocess
    raise SystemExit(subprocess.call([sys.executable, "-I", *sys.argv]))

import argparse
from contextlib import contextmanager, suppress
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import stat
import subprocess
import tempfile
import zipfile

ROOT = Path.home().resolve() / ".oee-workspace"
BIN = ROOT / "bin"
COMMAND = BIN / ("oee-workspace.cmd" if os.name == "nt" else "oee-workspace")
ARCHIVE = Path(os.path.abspath(sys.argv[0]))
LAST = "runtime/last-workspace.json"
RECEIPT = ROOT / "path.json"
SHORTCUT_RECEIPT = ROOT / "shortcut.json"
LOCK = "oee-curriculum.lock.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def linked(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def regular(path):
    require(not linked(path) and path.is_file(), f"Expected an ordinary file at {path}")
    return path


def digest(path):
    with regular(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def unpack(source, app):
    """Check the complete internal file list. Release trust comes from outside the ZIP."""
    with zipfile.ZipFile(source) as archive:
        files = json.loads(archive.read("files.json"))
        names = archive.namelist()
        require(isinstance(files, dict) and len(names) == len(files) + 1
                and set(names) == set(files) | {"files.json"}
                and {"__main__.py", "app/scripts/setup-workspace.py", "app/" + LOCK} <= files.keys(),
                "Incomplete or duplicate installer files")
        app.mkdir()
        for name, expected in files.items():
            data = archive.read(name)
            require(hashlib.sha256(data).hexdigest() == expected, "Damaged installer file " + name)
            if name == "__main__.py":
                continue
            parts = name.split("/")
            require(parts[0] == "app" and len(parts) > 1
                    and all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", p) and not p.endswith(".")
                            and not Path(p).is_reserved() for p in parts[1:]), "Unsafe archive path")
            target = app.joinpath(*parts[1:])
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)


def ask(question, default=False):
    if not sys.stdin or not sys.stdin.isatty():
        return False
    try:
        reply = input(question + (" [Y/n] " if default else " [y/N] ")).strip().lower()
    except EOFError:
        return False
    return reply in ("y", "yes") or (not reply and default)


def launcher(folder):
    if os.name == "nt":
        python = sys.executable.replace("%", "%%")
        # End the batch context before Python can replace or remove this file.
        # The caller runs Python synchronously and gets its exit status.
        # https://stackoverflow.com/a/20333152
        return ('@setlocal DisableDelayedExpansion\r\n'
                f'@(goto) 2>nul & "{python}" -I "%~dp0..\\{folder.name}\\setup.pyz" --installed %*\r\n'
                ).encode("mbcs")
    args = shlex.join([sys.executable, "-I", str(folder / "setup.pyz"), "--installed"])
    return f'#!/bin/sh\nexec {args} "$@"\n'.encode()


def active(folder):
    require(folder.parent == ROOT and folder.name.startswith("build-") and not linked(folder)
            and not linked(ROOT) and not linked(BIN)
            and regular(COMMAND).read_bytes() == launcher(folder),
            "This is not the active Workspace installation. Check your command path.")


@contextmanager
def modifying(old):
    require(not any(os.path.lexists(p / LOCK) for p in (ROOT, *ROOT.parents)),
            "Cannot install inside a study folder")
    for path in (ROOT, BIN):
        require(not linked(path), f"Refusing a linked installation directory at {path}")
        path.mkdir(mode=0o700, exist_ok=True)
    lock = ROOT / ".installing"
    try:
        lock.mkdir()
    except FileExistsError:
        raise ValueError("Another setup may be running. Check the installation lock at " + str(lock))
    try:
        if old:
            active(old)
            require(not any(old.glob(".session-*")), "Stop all Workspace sessions before continuing.")
        else:
            require(not os.path.lexists(COMMAND), "Already installed. Run oee-workspace setup.")
            require(not any(BIN.iterdir()) and set(ROOT.iterdir()) == {BIN, lock},
                    "Installation directory has other files. Inspect it before retrying.")
        yield
    finally:
        lock.rmdir()


def inventory(folder, known=None):
    result = {}
    for parent, dirs, files in os.walk(folder):
        for name in dirs[:] + files:
            path = Path(parent) / name
            relative = path.relative_to(folder).as_posix()
            if known is not None and relative not in known and relative != LAST:
                if name in dirs:
                    dirs.remove(name)
                continue
            if linked(path):
                if name in dirs:
                    dirs.remove(name)
                value = "link:" + os.readlink(path)
            else:
                value = "directory" if name in dirs else digest(path)
            result[relative] = value
    return result


def retire(folder):
    """Only unlink files we installed. Leave unexpected or edited files for inspection."""
    record = regular(folder / "inventory.json")
    expected = json.loads(record.read_bytes())
    actual = inventory(folder, expected)
    for name, value in sorted(actual.items(), reverse=True):
        if name == "inventory.json":
            continue
        path = folder / name
        if name == LAST and not linked(path) and path.is_file():
            with suppress(ValueError, TypeError):
                data = json.loads(path.read_bytes())
                if isinstance(data, dict) and set(data) == {"folder"} and Path(data["folder"]).is_absolute():
                    path.unlink()
        elif expected.get(name) == value:
            if value == "directory":
                with suppress(OSError):
                    path.rmdir()
            else:
                path.unlink()
    record.unlink()
    try:
        folder.rmdir()
    except OSError:
        print(f"Kept changed or additional files in {folder}")


def copy_assets(source, runtime):
    require(not linked(source) and not linked(source / "wheels"), "Linked offline cache")
    dest = runtime / "assets"
    (dest / "wheels").mkdir(parents=True)
    specs = runpy.run_path(str(runtime.parent / "app/scripts/install-official-curriculum.py"))
    for name in specs["asset_specs"]():
        shutil.copyfile(regular(source / name), dest / name)
    for item in (source / "wheels").glob("*.whl"):
        shutil.copyfile(regular(item), dest / "wheels" / item.name)


def run_checked(argv, label):
    print(label, flush=True)
    result = subprocess.run(argv, capture_output=True, timeout=1200)
    if result.returncode:
        detail = (result.stderr or result.stdout).decode(errors="replace").strip()
        raise ValueError(detail[-1500:] or label + " failed")


def study_argv(folder, args):
    env = folder / "runtime/venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return [str(python), "-I", "-B", str(env / "workspace.py"), *args]


def run_study(folder, args):
    if args in (["-h"], ["--help"]):
        print("Installation commands: setup, update, uninstall. Use COMMAND --help for details.",
              flush=True)
    argv = study_argv(folder, args)
    # Prevent an update or removal from retiring code used by a live session.
    with tempfile.NamedTemporaryFile(prefix=".session-", dir=folder):
        require(not os.path.lexists(ROOT / ".installing"), "Setup is in progress. Try again shortly.")
        active(folder)
        return subprocess.call(argv)


def install(source, assets, old=None, approved=None):
    """Build at the final path. Only the tiny launcher changes at activation."""
    with modifying(old):
        folder = Path(tempfile.mkdtemp(prefix="build-", dir=ROOT))
        app, runtime = folder / "app", folder / "runtime"
        package = folder / "setup.pyz"
        staged = folder / "next-command"
        try:
            shutil.copyfile(regular(source), package)
            if approved:
                require(digest(package) == approved, "Installer SHA-256 mismatch. Update cancelled.")
            unpack(package, app)
            if old:
                with zipfile.ZipFile(old / "setup.pyz") as current:
                    require(json.loads(current.read("app/" + LOCK)) == json.loads((app / LOCK).read_bytes()),
                            "This update would switch curriculum. The current release stays selected.")
            if assets:
                copy_assets(assets, runtime)
            run_checked([sys.executable, "-I", "-B", str(app / "scripts/setup-workspace.py"),
                         "--runtime", str(runtime), "--mode", "install" if assets else "setup"],
                        "Checking cached files and installing offline..." if assets else
                        "Downloading and verifying the Toolkit, signed curriculum and dependencies...")
            run_checked(study_argv(folder, ["doctor"]), "Checking the installed curriculum offline...")
            if old and os.path.lexists(old / LAST):
                require(not linked(old / "runtime"), "Unsafe runtime directory")
                shutil.copyfile(regular(old / LAST), folder / LAST)
            (folder / "inventory.json").write_text(json.dumps(inventory(folder)), encoding="utf-8")
            staged.write_bytes(launcher(folder))
            staged.chmod(0o700)
            if old:
                active(old)
                os.replace(staged, COMMAND)
            else:
                os.link(staged, COMMAND)
                staged.unlink()
        except BaseException:
            # Also cover interruption immediately after the atomic activation.
            if not COMMAND.is_file() or COMMAND.read_bytes() != launcher(folder):
                shutil.rmtree(folder)
            raise
        if old:
            try:
                retire(old)
            except (OSError, ValueError) as error:
                print(f"Kept the prior installation for inspection: {error}")
    print(f"Workspace is ready. Command: {COMMAND}", flush=True)
    print("Run oee-workspace to start studying.")
    return folder


def path_tools(folder):
    # Use the trusted packaged helper, even if the installed application needs repair.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "workspace-command.py"
        with zipfile.ZipFile(folder / "setup.pyz") as archive:
            path.write_bytes(archive.read("app/scripts/workspace-command.py"))
        return runpy.run_path(str(path))


def register(folder, choice):
    if choice is None:
        choice = ask("Add oee-workspace to your user PATH so you can run it from any folder?", True)
    if choice:
        try:
            if os.path.lexists(RECEIPT):
                regular(RECEIPT)
            added = path_tools(folder)["add_to_path"](BIN)
            if added and not RECEIPT.exists():
                with RECEIPT.open("x", encoding="utf-8") as stream:
                    json.dump(added, stream)
        except (OSError, ValueError) as error:
            print(f"PATH needs attention: {error}. Use the full command path above.", file=sys.stderr)


def shortcuts_supported():
    return os.name == "nt" or sys.platform.startswith("linux") or sys.platform == "darwin"


def register_shortcut(folder, choice):
    if not shortcuts_supported():
        if choice:
            print("Desktop shortcuts are not created on this platform yet.", file=sys.stderr)
        return
    if choice is None:
        if os.name == "nt":
            question = "Add OEE Workspace to your Start menu and Desktop?"
        elif sys.platform == "darwin":
            question = "Add OEE Workspace to your Applications folder?"
        else:
            question = "Add OEE Workspace to your applications menu and Desktop?"
        choice = ask(question, True)
    if choice:
        try:
            icon = folder / "app" / "oee_workspace" / "favicon.ico"
            created = path_tools(folder)["create_shortcut"](
                COMMAND, icon if icon.is_file() else None)
            if created:
                entries = [{"path": str(path), "sha256": digest(path)} for path in created]
                if os.path.lexists(SHORTCUT_RECEIPT):
                    regular(SHORTCUT_RECEIPT)
                SHORTCUT_RECEIPT.write_text(json.dumps(entries), encoding="utf-8")
                print("Shortcut created. Launch OEE Workspace from it any time.")
        except (OSError, ValueError) as error:
            print(f"Shortcut needs attention: {error}. Use the full command path above.",
                  file=sys.stderr)


def _prune_app_bundle(path):
    """Remove emptied bundle directories, stopping at the .app root."""
    for parent in path.parents:
        if parent.name.endswith(".app"):
            with suppress(OSError):
                parent.rmdir()
            return
        if parent.name not in ("MacOS", "Contents", "Resources"):
            return
        with suppress(OSError):
            parent.rmdir()


def remove_shortcuts():
    """Delete only shortcuts whose bytes still match the install receipt."""
    if not os.path.lexists(SHORTCUT_RECEIPT):
        return
    try:
        entries = json.loads(regular(SHORTCUT_RECEIPT).read_bytes())
        require(isinstance(entries, list), "invalid shortcut receipt")
        for entry in entries:
            require(isinstance(entry, dict) and set(entry) == {"path", "sha256"}
                    and isinstance(entry["path"], str) and isinstance(entry["sha256"], str),
                    "invalid shortcut receipt")
            path = Path(entry["path"])
            if linked(path) or not path.is_file():
                continue
            if digest(path) == entry["sha256"]:
                path.unlink()
                _prune_app_bundle(path)
            else:
                print(f"Kept changed shortcut for inspection: {path}", file=sys.stderr)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Check your shortcut manually: {error}", file=sys.stderr)
    with suppress(OSError):
        SHORTCUT_RECEIPT.unlink()


def uninstall(folder):
    with modifying(folder):
        if os.path.lexists(RECEIPT):
            receipt = json.loads(regular(RECEIPT).read_bytes())
            try:
                path_tools(folder)["remove_from_path"](BIN, receipt)
            except (OSError, ValueError) as error:
                print(f"Check your user PATH manually: {error}", file=sys.stderr)
            RECEIPT.unlink()
        remove_shortcuts()
        COMMAND.unlink()
        retire(folder)
    with suppress(OSError):
        BIN.rmdir()
        ROOT.rmdir()
    print("Removed Workspace. Your study folders are unchanged. Refresh your terminal.")


def options(parser):
    parser.add_argument("--add-to-path", action=argparse.BooleanOptionalAction, default=None,
                        help="allow or skip user PATH setup (default: ask)")
    parser.add_argument("--create-shortcut", action=argparse.BooleanOptionalAction, default=None,
                        help="allow or skip Start/applications shortcut setup (default: ask)")


def manage(folder, args):
    active(folder)
    if not args or args[0] not in ("setup", "update", "uninstall"):
        return run_study(folder, args)
    action = args[0]
    parser = argparse.ArgumentParser(prog="oee-workspace " + action)
    if action == "uninstall":
        parser.add_argument("--yes", action="store_true", help="confirm removal without prompting")
        choice = parser.parse_args(args[1:])
        if choice.yes or ask("Remove Workspace and its runtime? Your study folders will stay in place."):
            uninstall(folder)
        else:
            print("Removal cancelled.")
        return 0
    if action == "setup":
        options(parser)
        parser.add_argument("--online", action="store_true", help="download a fresh verified cache")
        choice = parser.parse_args(args[1:])
        assets = None if choice.online else folder / "runtime/assets"
        new = install(folder / "setup.pyz", assets, folder)
        register(new, choice.add_to_path)
        register_shortcut(new, choice.create_shortcut)
    else:
        parser.add_argument("installer", nargs="?", type=Path, help="downloaded Workspace installer")
        parser.add_argument("--sha256", help="independently approved release SHA-256")
        parser.add_argument("--offline", type=Path, help="matching offline assets directory")
        choice = parser.parse_args(args[1:])
        if sys.stdin.isatty():
            if not choice.installer:
                choice.installer = Path(input("New installer path: ").strip())
            if not choice.sha256:
                choice.sha256 = input("SHA-256 from the trusted release record: ").strip()
        if not choice.installer or not re.fullmatch("[0-9a-fA-F]{64}", choice.sha256 or ""):
            parser.error("supply an installer path and --sha256 from an independently trusted record")
        install(choice.installer.expanduser(), choice.offline, folder, choice.sha256.lower())
    return 0


def main():
    require(sys.version_info[:2] == (3, 11) and sys.implementation.name == "cpython",
            "Install CPython 3.11 with pip and venv, then run this file with that interpreter.")
    if sys.argv[1:2] == ["--installed"]:
        return manage(ARCHIVE.parent, sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--offline", type=Path, help="use an existing assets directory without downloads")
    modes.add_argument("--acquire", type=Path, help="prepare offline assets in a new directory")
    options(parser)
    parser.add_argument("--no-launch", action="store_true", help="skip the first session offer")
    args = parser.parse_args()
    if args.acquire:
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            unpack(ARCHIVE, app)
            args.acquire.mkdir(mode=0o700)
            run_checked([sys.executable, "-I", str(app / "scripts/setup-workspace.py"),
                         "--runtime", str(args.acquire), "--mode", "acquire"],
                        "Downloading and verifying offline files...")
        print(f"Copy {args.acquire / 'assets'} and the installer to the study computer.")
        return 0
    folder = install(ARCHIVE, args.offline)
    register(folder, args.add_to_path)
    register_shortcut(folder, args.create_shortcut)
    if not args.no_launch and ask("Open Workspace now?", True):
        return run_study(folder, [])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        print(f"Workspace setup stopped: {exc}", file=sys.stderr)
        raise SystemExit(3)
    except KeyboardInterrupt:
        raise SystemExit(130)
