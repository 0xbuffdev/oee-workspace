"""Exercise the actual Python archive in a disposable home, outside the checkout."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(ROOT / "scripts/build-installer.py"))["build"]
installer = runpy.run_path(str(ROOT / "scripts/installer.py"))
command = runpy.run_path(str(ROOT / "scripts/workspace-command.py"))


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="oee trial ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / ".oee-workspace"
        self.package = self.home / "installer.pyz"
        self.digest = build(self.package)
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        XDG_DATA_HOME=str(self.home / ".local" / "share"),
                        APPDATA=str(self.home / "AppData" / "Roaming"),
                        SHELL="/bin/bash", PYTHONPATH=str(self.home),
                        PATH=str(self.root / "bin") + os.pathsep + os.environ["PATH"])
        self.entry = self.root / "bin" / ("oee-workspace.cmd" if os.name == "nt" else "oee-workspace")

    def invoke(self, *args, installed=True, success=True):
        argv = ["oee-workspace"] if installed else [sys.executable, "-I", self.package]
        if installed and os.name == "nt":
            argv = [os.environ["COMSPEC"], "/d", "/c", *argv]
        proc = subprocess.run([*argv, *args], env=self.env, cwd=self.home, text=True,
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=300)
        self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)
        return proc.stdout + proc.stderr

    def test_reproducible_application_only(self):
        other = self.home / "second.pyz"
        self.assertEqual(self.digest, build(other))
        self.assertEqual(other.read_bytes(), self.package.read_bytes())
        with self.assertRaises(FileExistsError):
            build(other)
        with zipfile.ZipFile(other) as archive:
            names = set(archive.namelist())
            self.assertTrue({"app/LICENSE", "app/LICENSE-MIT", "app/NOTICE",
                             "app/oee_workspace/workspace.css", "app/oee_workspace/workspace.js",
                             "app/oee_workspace/favicon.ico",
                             "app/oee_workspace/cli.py",
                             "app/templates/course-workspace/resources.md"} <= names)
            for name in names:
                self.assertFalse(any(part in name for part in (
                    "tests/", "editorial/", "__pycache__", ".git/", "notes/", ".pem", ".whl")))
            # Binary assets round-trip byte-exact (no CRLF folding in build).
            self.assertEqual(archive.read("app/oee_workspace/favicon.ico"),
                             (ROOT / "oee_workspace" / "favicon.ico").read_bytes())
        installer["unpack"](other, self.home / "app")

    def test_corruption_and_unsafe_members_rejected(self):
        for member in ("app/../escape", "app/data", "app/C:/elsewhere"):
            with self.subTest(member=member), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)
                with zipfile.ZipFile(self.package) as source, zipfile.ZipFile(path / "bad", "w") as out:
                    for entry in source.namelist():
                        if entry != "files.json":
                            out.writestr(entry, source.read(entry))
                    files = json.loads(source.read("files.json"))
                    files[member] = sha256(b"wrong" if member == "app/data" else b"test").hexdigest()
                    out.writestr(member, b"test")
                    out.writestr("files.json", json.dumps(files))
                with self.assertRaises(ValueError):
                    installer["unpack"](path / "bad", path / "app")
                self.assertFalse((path / "escape").exists())

    def test_interruption_does_not_activate_a_partial_build(self):
        install = installer["install"]
        with patch.dict(install.__globals__, ROOT=self.root, BIN=self.entry.parent,
                        COMMAND=self.entry, run_checked=Mock(side_effect=KeyboardInterrupt)):
            with self.assertRaises(KeyboardInterrupt):
                install(self.package, None)
        self.assertFalse(self.entry.exists())
        self.assertFalse(list(self.root.glob("build-*")))
        self.assertFalse((self.root / ".installing").exists())

    def test_linked_or_occupied_installation_is_refused(self):
        self.root.mkdir()
        sentinel = self.root / "private"
        sentinel.write_bytes(b"keep")
        self.invoke("--offline", self.home, installed=False, success=False)
        self.assertEqual(sentinel.read_bytes(), b"keep")
        target = self.home / "target"
        target.mkdir()
        self.root.rename(self.home / "saved")
        try:
            self.root.symlink_to(target, target_is_directory=True)
        except OSError:
            self.skipTest("no symlink permission")
        self.invoke("--offline", self.home, installed=False, success=False)
        self.assertFalse(list(target.iterdir()))

    @unittest.skipIf(os.name == "nt", "POSIX profiles")
    def test_shell_unregistration_preserves_other_changes(self):
        profile = self.home / ".bashrc"
        profile.write_bytes(b"original")
        with patch.dict(os.environ, HOME=str(self.home), SHELL="/bin/bash"), redirect_stdout(StringIO()):
            receipt = command["add_to_path"](self.entry.parent)
            self.assertIsNone(command["add_to_path"](self.entry.parent))
            with profile.open("ab") as stream:
                stream.write(b"\n# later\n")
            command["remove_from_path"](self.entry.parent, receipt)
        self.assertEqual(profile.read_bytes(), b"original\n# later\n")

    def test_windows_unregistration_leaves_other_entries(self):
        directory = self.entry.parent
        registry = MagicMock()
        registry.QueryValueEx.return_value = (f"%SystemRoot%;{directory};Other", 2)
        with patch.dict(sys.modules, winreg=registry), patch.object(os, "name", "nt"):
            command["remove_from_path"](directory, "windows")
        self.assertEqual(registry.SetValueEx.call_args.args[1:], ("Path", 0, 2, "%SystemRoot%;Other"))

    def test_windows_shortcut_script_quotes_paths(self):
        target = Path("C:/Users/O'Brien/.oee-workspace/bin/oee-workspace.cmd")
        link = Path("C:/Users/O'Brien/AppData/Roaming/Microsoft/Windows/Start Menu/Programs/OEE Workspace.lnk")
        script = command["_windows_shortcut_script"](target, link, Path("C:/Users/O'Brien"))
        self.assertIn("O''Brien", script)
        self.assertIn("oee-workspace.cmd", script)
        self.assertIn("OEE Workspace.lnk", script)
        self.assertTrue(script.endswith("$shortcut.Save()"))

    def test_shortcut_on_unsupported_platform_creates_nothing(self):
        self.entry.parent.mkdir(parents=True, exist_ok=True)
        self.entry.write_text("launcher")
        with patch.object(os, "name", "posix"), patch.object(sys, "platform", "darwin"):
            self.assertEqual(command["create_shortcut"](self.entry), [])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux shortcut layout")
    def test_linux_shortcut_creation_and_owned_removal(self):
        self.entry.parent.mkdir(parents=True, exist_ok=True)
        self.entry.write_text("launcher")
        desktop_dir = self.home / "Desktop"
        desktop_dir.mkdir()
        env = {"HOME": str(self.home), "XDG_DATA_HOME": str(self.home / ".local" / "share")}
        with patch.dict(os.environ, env):
            created = command["create_shortcut"](self.entry)
        menu_entry = self.home / ".local/share/applications/oee-workspace.desktop"
        desktop_entry = desktop_dir / "oee-workspace.desktop"
        self.assertEqual(sorted(created), sorted([menu_entry, desktop_entry]))
        content = menu_entry.read_text()
        self.assertIn(f'Exec="{self.entry}"', content)
        self.assertIn("Terminal=true", content)
        self.assertEqual(desktop_entry.read_text(), content)
        receipt = self.home / "shortcut.json"
        receipt.write_text(json.dumps(
            [{"path": str(p), "sha256": sha256(p.read_bytes()).hexdigest()} for p in created]))
        desktop_entry.write_text(content + "changed by the user\n")
        with patch.dict(installer["remove_shortcuts"].__globals__, SHORTCUT_RECEIPT=receipt):
            installer["remove_shortcuts"]()
        self.assertFalse(menu_entry.exists())
        self.assertTrue(desktop_entry.exists())
        self.assertFalse(receipt.exists())

    @unittest.skipUnless(os.environ.get("OEE_INSTALLER_ASSETS"), "needs signed release cache")
    def test_install_repair_update_and_remove(self):
        assets = Path(os.environ["OEE_INSTALLER_ASSETS"]).resolve()
        (self.home / "oee_workspace.py").write_text("raise RuntimeError('untrusted import')")
        self.invoke("--offline", assets, "--no-add-to-path", "--no-create-shortcut",
                    "--no-launch", installed=False)
        self.assertFalse((self.root / "shortcut.json").exists())
        moved = self.package.rename(self.home / "new installer.pyz")
        self.assertIn("passed (offline)", self.invoke("doctor"))
        self.invoke("create", "study folder", "--no-browser")
        self.invoke("create", str(self.root / "unsafe"), "--no-browser", success=False)
        study = self.home / "study folder"
        (study / "personal.md").write_bytes(b"keep")
        self.invoke("evidence", "init", "--course", "SEF1", "--assessment", "SEF1-AS1",
                    "--dest", "study folder")
        def snapshot():
            return {p: p.read_bytes() for p in study.rglob("*") if p.is_file()}
        before = snapshot()
        active = next(self.root.glob("build-*"))
        (active / "runtime/last-workspace.json").write_text(json.dumps({"folder": str(study)}))
        original = self.entry.read_bytes()
        session = active / ".session-test"
        session.touch()
        self.invoke("uninstall", "--yes", success=False)
        session.unlink()
        self.assertIn("mismatch", self.invoke("update", moved, "--sha256", "f" * 64, success=False))
        damaged = self.home / "invalid cache"
        shutil.copytree(assets, damaged)
        next(damaged.glob("*.sig")).write_bytes(b"wrong")
        self.invoke("update", moved, "--sha256", self.digest, "--offline", damaged, success=False)
        self.assertEqual(original, self.entry.read_bytes())
        self.assertIn("passed (offline)", self.invoke("doctor"))
        (active / "runtime/venv/workspace.py").unlink()
        self.invoke("setup", "--no-add-to-path", "--create-shortcut")
        self.assertIn("2026.12.1", self.invoke("open", "--no-browser"))
        shortcut = None
        if sys.platform.startswith("linux"):
            shortcut = self.home / ".local/share/applications/oee-workspace.desktop"
        elif os.name == "nt":
            shortcut = (self.home / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs"
                        / "OEE Workspace.lnk")
        if shortcut is not None:
            self.assertTrue(shortcut.is_file(), shortcut)
            self.assertTrue((self.root / "shortcut.json").is_file())
        self.invoke("update", moved, "--sha256", self.digest, "--offline", assets)
        self.assertIn("passed (offline)", self.invoke("doctor"))
        self.assertIn("2026.12.1", self.invoke("open", "--no-browser"))
        extra = next(self.root.glob("build-*")) / "personal"
        extra.write_bytes(b"unrelated")
        self.assertIn("cancelled", self.invoke("uninstall"))
        self.assertTrue(self.entry.exists())
        self.invoke("uninstall", "--yes")
        self.assertFalse(self.entry.exists())
        if shortcut is not None:
            self.assertFalse(shortcut.exists())
            self.assertFalse((self.root / "shortcut.json").exists())
        self.assertEqual(extra.read_bytes(), b"unrelated")
        self.assertEqual(snapshot(), before)
