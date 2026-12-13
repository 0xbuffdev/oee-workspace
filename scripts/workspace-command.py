"""Install an isolated, runtime-bound shortcut and optionally expose it on PATH."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import sys


def install_command(environment: Path, python: Path, app: Path) -> Path:
    # Expose only this command, never the venv's python, pip or activation scripts.
    commands = environment / "commands"
    commands.mkdir()
    entry = environment / "workspace.py"
    entry.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        f"app = Path({ascii(str(app))})\n"
        "if not (app / 'oee_workspace' / 'cli.py').is_file():\n"
        "    sys.exit('Workspace application missing. Restore the original application folder.')\n"
        "sys.path.insert(0, str(app))\n"
        "from oee_workspace.cli import main\n"
        "raise SystemExit(main(runtime=Path(sys.prefix).parent))\n",
        encoding="ascii",
    )
    if os.name == "nt":
        command = commands / "oee-workspace.cmd"
        command.write_bytes(
            b'@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
            b'"%~dp0..\\Scripts\\python.exe" -I "%~dp0..\\workspace.py" %*\r\n'
            b'exit /b %errorlevel%\r\n'
        )
    else:
        command = commands / "oee-workspace"
        args = shlex.join([str(python), "-I", str(entry)])
        command.write_text(f'#!/bin/sh\nexec {args} "$@"\n', encoding="utf-8")
        command.chmod(0o755)
    return command


def add_to_path(directory: Path) -> None:
    """Explicit user opt-in only. Never replace an existing PATH entry."""
    value = str(directory)
    if any(c in value for c in (os.pathsep, "\r", "\n")):
        raise ValueError("this directory contains a PATH separator or newline")
    if os.name == "nt":
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0,
                                winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
            try:
                current, kind = winreg.QueryValueEx(key, "Path")
            except FileNotFoundError:
                current, kind = "", winreg.REG_EXPAND_SZ
            if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) or "%" in value:
                raise ValueError("cannot safely append to this user Path")
            if os.path.normcase(value) not in map(os.path.normcase, current.split(";")):
                separator = "" if not current or current.endswith(";") else ";"
                winreg.SetValueEx(key, "Path", 0, kind, current + separator + value)
        print("User Path includes the command directory. Sign out and back in to refresh it.")
        return

    shell = Path(os.environ.get("SHELL", "")).name
    if shell == "zsh":
        profile = Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"
    elif shell == "bash":
        profile = Path.home() / (".bash_profile" if sys.platform == "darwin" else ".bashrc")
    else:
        raise ValueError("add the command directory to your shell's PATH manually")
    if not profile.is_absolute() or profile.is_symlink() or (profile.exists() and not profile.is_file()):
        raise ValueError(f"cannot safely update {profile}")
    line = 'export PATH="${PATH:+$PATH:}"' + shlex.quote(value) + "  # OEE Workspace"
    encoded = line.encode("utf-8")
    if not profile.exists() or encoded not in profile.read_bytes().splitlines():
        with profile.open("ab") as stream:
            stream.write(b"\n" + encoded + b"\n")
    print(f"Command directory on PATH in {profile}. Open a new terminal.")


if __name__ == "__main__":
    # Run source checks against disposable test stores before installation.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from oee_workspace.cli import main

    raise SystemExit(main())
