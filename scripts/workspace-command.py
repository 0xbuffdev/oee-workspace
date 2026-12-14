"""Install an isolated, runtime-bound shortcut and optionally expose it on PATH."""
from __future__ import annotations

import os
from pathlib import Path
import plistlib
import shlex
import struct
import subprocess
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


def _desktop_entry(command: Path) -> str:
    # Desktop Entry Exec quoting: double-quote the program path and
    # backslash-escape the characters that stay special inside quotes.
    quoted = "".join("\\" + char if char in '\\"$`' else char for char in str(command))
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            "Name=OEE Workspace\n"
            f'Exec="{quoted}"\n'
            "Terminal=true\n"
            "Categories=Education;\n")


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _windows_shortcut_script(target: Path, link: Path, working: Path) -> str:
    return ("$shell = New-Object -ComObject WScript.Shell; "
            f"$shortcut = $shell.CreateShortcut({_ps_quote(str(link))}); "
            f"$shortcut.TargetPath = {_ps_quote(str(target))}; "
            f"$shortcut.WorkingDirectory = {_ps_quote(str(working))}; "
            "$shortcut.Description = 'OEE Workspace'; "
            "$shortcut.Save()")


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\\''") + "'"


_ICNS_TYPES = {16: b"icp4", 32: b"icp5", 48: b"icp6", 128: b"ic07",
               256: b"ic08", 512: b"ic09", 1024: b"ic10"}


def _ico_to_icns(data: bytes) -> bytes | None:
    """Wrap the PNG entries of an .ico file as a macOS .icns icon."""
    try:
        reserved, kind, count = struct.unpack_from("<HHH", data, 0)
        if reserved or kind != 1 or not 0 < count <= 64:
            return None
        chunks = []
        for index in range(count):
            width, height, _c, _r, _p, _b, size, offset = struct.unpack_from(
                "<BBBBHHII", data, 6 + index * 16)
            entry_type = _ICNS_TYPES.get(width or 256)
            payload = data[offset:offset + size]
            if entry_type is None or width != height or not payload.startswith(b"\x89PNG"):
                continue
            chunks.append(entry_type + struct.pack(">I", size + 8) + payload)
    except (struct.error, OverflowError):
        return None
    if not chunks:
        return None
    body = b"".join(chunks)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def _macos_launcher(command: Path) -> str:
    # Finder launches have no terminal, and the session needs one for its
    # Workspace URL, one-time code and Ctrl+C stop. Reopen the command in
    # Terminal in that case; run it directly when already in a terminal.
    quoted = _shell_quote(str(command))
    in_terminal = "exec " + quoted
    # The command passes through three parsers: this shell script, the
    # AppleScript string, and the login shell in Terminal. Escape for
    # AppleScript first, then for the double-quoted shell argument.
    applescript = in_terminal.replace("\\", "\\\\").replace('"', '\\"')
    argument = (applescript.replace("\\", "\\\\").replace('"', '\\"')
                .replace("$", "\\$").replace("`", "\\`"))
    return ("#!/bin/sh\n"
            "if [ -t 0 ] && [ -t 1 ]; then\n"
            f"  {in_terminal}\n"
            "fi\n"
            "/usr/bin/osascript -e \"tell application \\\"Terminal\\\" to do script \\\"" + argument + "\\\"\"\n")


def _macos_app(command: Path, icon: Path | None) -> list[Path]:
    bundle = Path.home() / "Applications" / "OEE Workspace.app"
    contents = bundle / "Contents"
    executable = contents / "MacOS" / "OEE Workspace"
    plist_path = contents / "Info.plist"
    executable.parent.mkdir(parents=True, exist_ok=True)
    created = []
    plist = {
        "CFBundleExecutable": "OEE Workspace",
        "CFBundleIdentifier": "dev.buffdev.oee-workspace",
        "CFBundleName": "OEE Workspace",
        "CFBundleDisplayName": "OEE Workspace",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleVersion": "1",
    }
    if icon is not None and icon.is_file():
        icns = _ico_to_icns(icon.read_bytes())
        if icns:
            icon_path = contents / "Resources" / "icon.icns"
            icon_path.parent.mkdir(parents=True, exist_ok=True)
            icon_path.write_bytes(icns)
            plist["CFBundleIconFile"] = "icon.icns"
            created.append(icon_path)
    with plist_path.open("wb") as stream:
        plistlib.dump(plist, stream)
    created.append(plist_path)
    executable.write_text(_macos_launcher(command), encoding="utf-8")
    executable.chmod(0o755)
    created.append(executable)
    lsregister = (Path("/System/Library/Frameworks/CoreServices.framework/Frameworks/"
                       "LaunchServices.framework/Support/lsregister"))
    if lsregister.is_file():
        try:
            subprocess.run([str(lsregister), "-f", str(bundle)],
                           capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    return created


def create_shortcut(command: Path, icon: Path | None = None) -> list[Path]:
    """Create the opt-in Start/applications-menu shortcut (plus Desktop).

    The shortcut points at the stable bin launcher, so updates that replace
    the launcher keep it working. Unsupported platforms create nothing.
    """
    if not command.is_file():
        raise ValueError(f"command not found at {command}")
    created = []
    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        if not appdata:
            raise ValueError("APPDATA is not set; cannot locate the Start menu")
        links = [Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                 / "OEE Workspace.lnk"]
        desktop = Path.home() / "Desktop"
        if desktop.is_dir():
            links.append(desktop / "OEE Workspace.lnk")
        for link in links:
            link.parent.mkdir(parents=True, exist_ok=True)
            script = _windows_shortcut_script(command, link, Path.home())
            result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                    capture_output=True, timeout=120)
            if result.returncode or not link.is_file():
                detail = (result.stderr or result.stdout).decode(errors="replace").strip()
                raise ValueError(detail[-500:] or f"could not create {link}")
            created.append(link)
        return created
    if sys.platform.startswith("linux"):
        data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        if not data_home.is_absolute():
            data_home = Path.home() / ".local" / "share"
        targets = [data_home / "applications" / "oee-workspace.desktop"]
        desktop = Path.home() / "Desktop"
        if desktop.is_dir():
            targets.append(desktop / "oee-workspace.desktop")
        entry = _desktop_entry(command)
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(entry, encoding="utf-8")
            target.chmod(0o755)
            created.append(target)
    elif sys.platform == "darwin":
        created.extend(_macos_app(command, icon))
    return created


def add_to_path(directory: Path) -> str | None:
    """Explicit user opt-in only. Never replace an existing PATH entry."""
    value = str(directory)
    if any(c in value for c in (os.pathsep, "\r", "\n")):
        raise ValueError("this directory contains a PATH separator or newline")
    added = None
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
                added = "windows"
                winreg.SetValueEx(key, "Path", 0, kind, current + separator + value)
        print("User Path includes the command directory. Sign out and back in to refresh it.")
        return added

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
        added = str(profile)
        with profile.open("ab") as stream:
            stream.write(b"\n" + encoded + b"\n")
    print(f"Command directory on PATH in {profile}. Open a new terminal.")
    return added


def remove_from_path(directory: Path, receipt: str) -> None:
    """Remove one exact entry the installer appended, preserving other edits."""
    if os.name == "nt":
        import winreg
        if receipt != "windows":
            raise ValueError("unknown PATH receipt")
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
            value, kind = winreg.QueryValueEx(key, "Path")
            parts = value.split(";")
            if str(directory) in parts:
                parts.remove(str(directory))
                winreg.SetValueEx(key, "Path", 0, kind, ";".join(parts))
        return
    profile = Path(receipt)
    if (not profile.is_absolute() or profile.name not in (".bash_profile", ".bashrc", ".zshrc")
            or profile.is_symlink() or not profile.is_file() or profile.stat().st_nlink != 1):
        raise ValueError("inspect the shell profile manually")
    line = ('export PATH="${PATH:+$PATH:}"' + shlex.quote(str(directory)) + "  # OEE Workspace").encode()
    before = profile.read_bytes()
    block = b"\n" + line + b"\n"
    if before.count(block) != 1:
        raise ValueError("the shell profile changed. Check it manually")
    import tempfile
    with tempfile.TemporaryDirectory(dir=profile.parent) as folder:
        new = Path(folder) / profile.name
        new.write_bytes(before.replace(block, b"", 1))
        new.chmod(profile.stat().st_mode & 0o777)
        if profile.is_symlink() or profile.read_bytes() != before:
            raise ValueError("profile changed while removing PATH entry")
        os.replace(new, profile)


if __name__ == "__main__":
    # Run source checks against disposable test stores before installation.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from oee_workspace.cli import main

    raise SystemExit(main())
