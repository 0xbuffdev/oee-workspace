"""The installed shortcut shares the verified launcher and keeps state outside study folders."""
from contextlib import chdir, redirect_stderr, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import runpy
import shlex
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, patch

from oee_workspace import command, launcher
from oee_workspace.cli import main
from oee_workspace.evidence import EvidenceIssue

ROOT = Path(__file__).resolve().parents[1]
setup = runpy.run_path(str(ROOT / "scripts/setup-workspace.py"))
install = setup["COMMAND"]


class ShortcutTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.runtime = self.home / "runtime"
        self.runtime.mkdir()
        self.study = self.home / "my study"
        self.study.mkdir()

    def test_relative_sibling_from_locked_application(self):
        app = self.home / "app"
        app.mkdir()
        (app / "oee-curriculum.lock.json").touch()
        with chdir(app), patch.dict(setup["runtime_directory"].__globals__, ROOT=app):
            self.assertEqual(setup["runtime_directory"](Path("../oee-runtime")), self.home / "oee-runtime")
            (self.study / "oee-curriculum.lock.json").touch()
            with self.assertRaisesRegex(ValueError, "learner workspace"):
                setup["runtime_directory"](Path("../my study/runtime"))
            self.assertFalse((self.study / "runtime").exists())
            with self.assertRaisesRegex(ValueError, "application tree"):
                setup["runtime_directory"](Path("../app/runtime"))

    def test_session_remembers_verified_root_only_when_ready(self):
        preference = self.runtime / command.LAST
        with patch.object(sys.stderr, "isatty", return_value=True), patch.object(
                launcher, "serve_workspace") as serve:
            self.assertEqual(main(["open", str(self.study)], runtime=self.runtime), 0)
            self.assertFalse(preference.exists())
            serve.call_args.kwargs["on_ready"](self.study)
            before = preference.read_bytes()
            for argv in ([], ["open"]):
                self.assertEqual(main(argv, runtime=self.runtime), 0)
                self.assertEqual(serve.call_args.args, (self.study, self.runtime))
                self.assertFalse(serve.call_args.kwargs["create"])
            serve.side_effect = EvidenceIssue("WSC004", "invalid", "wrong source")
            with patch.object(sys.stderr, "write"):
                self.assertEqual(main(["create", "elsewhere"], runtime=self.runtime), 1)
            self.assertTrue(serve.call_args.kwargs["create"])
            self.assertEqual(preference.read_bytes(), before)
        self.assertEqual(setup["runtime_directory"](self.runtime), self.runtime)
        self.assertEqual(list(self.study.iterdir()), [])

    def test_removed_launch_flags_and_release_overrides_are_rejected(self):
        for args in (["open", "--prototype"], ["open", "--create"],
                     ["open", "--runtime", "here"], ["open", "--dest", "folder"],
                     ["doctor", "--lock", "other"], ["doctor", "--store", "other"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(args, runtime=self.runtime)
            self.assertEqual(error.exception.code, 2)
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_first_run_choice_and_cancellation(self):
        with patch.object(sys.stderr, "isatty", return_value=True), patch.object(
                sys.stdin, "isatty", return_value=True), redirect_stdout(StringIO()):
            for answer, create in (("1", True), ("2", False)):
                with patch("builtins.input", side_effect=[answer, "a folder"]):
                    self.assertEqual(command.choose(self.runtime, no_browser=False), (Path("a folder"), create))
            with patch("builtins.input", return_value="new folder") as prompt:
                self.assertEqual(command.choose(self.runtime, no_browser=False, create=True),
                                 (Path("new folder"), True))
                prompt.assert_called_once()
            with patch("builtins.input", return_value=""), self.assertRaises(EvidenceIssue):
                command.choose(self.runtime, no_browser=False)
        self.assertFalse(list(self.runtime.iterdir()))

    def test_blank_folder_path_uses_default_study_folder(self):
        default = self.home / "OEE Study"
        with patch.object(sys.stderr, "isatty", return_value=True), patch.object(
                sys.stdin, "isatty", return_value=True), patch.object(
                command, "default_folder", return_value=default), redirect_stdout(StringIO()):
            with patch("builtins.input", side_effect=["1", ""]):
                self.assertEqual(command.choose(self.runtime, no_browser=False), (default, True))
            with patch("builtins.input", return_value=""):
                self.assertEqual(command.choose(self.runtime, no_browser=False, create=True),
                                 (default, True))
            # "Open existing" must not invent a folder that is not there yet.
            with patch("builtins.input", side_effect=["2", ""]), self.assertRaises(EvidenceIssue):
                command.choose(self.runtime, no_browser=False)
            default.mkdir()
            with patch("builtins.input", side_effect=["2", ""]):
                self.assertEqual(command.choose(self.runtime, no_browser=False), (default, False))
            # An existing default reopens instead of failing as a new folder.
            with patch("builtins.input", side_effect=["1", ""]):
                self.assertEqual(command.choose(self.runtime, no_browser=False), (default, False))

    def test_missing_or_invalid_last_folder_never_creates_a_replacement(self):
        missing = self.home / "gone"
        command.remember(self.runtime, missing)
        with redirect_stderr(StringIO()):
            self.assertIsNone(command.previous(self.runtime))
            (self.runtime / command.LAST).write_bytes(b"bad")
            self.assertEqual(main(["open", "--no-browser"], runtime=self.runtime), 3)
        self.assertFalse(missing.exists())

    def test_linked_preference_is_never_followed(self):
        target = self.study / "note"
        target.write_bytes(b"keep")
        try:
            (self.runtime / command.LAST).symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable")
        with redirect_stderr(StringIO()):
            self.assertIsNone(command.previous(self.runtime))
            command.remember(self.runtime, self.study)
        self.assertEqual(target.read_bytes(), b"keep")
        with self.assertRaisesRegex(ValueError, "preference"):
            setup["runtime_directory"](self.runtime)

    @unittest.skipIf(os.name == "nt", "POSIX profiles")
    def test_path_opt_in_quotes_directory_and_preserves_existing_profile(self):
        folder = self.home / "OEE's $study" / "commands"
        for shell, name in (("bash", ".bash_profile" if sys.platform == "darwin" else ".bashrc"),
                            ("zsh", ".zshrc")):
            profile = self.home / name
            profile.write_bytes(b"# keep")
            with patch.dict(os.environ, HOME=str(self.home), ZDOTDIR=str(self.home),
                            SHELL="/bin/" + shell), redirect_stdout(StringIO()):
                install["add_to_path"](folder)
                first = profile.read_bytes()
                install["add_to_path"](folder)
                self.assertEqual(profile.read_bytes(), first)
                self.assertTrue(first.startswith(b"# keep\n"))
                self.assertEqual(first.count(b"# OEE Workspace"), 1)
                assignment = shlex.split(first.decode().splitlines()[-1], comments=True)
                self.assertEqual(assignment, ["export", "PATH=${PATH:+$PATH:}" + str(folder)])
                with self.assertRaises(ValueError):
                    install["add_to_path"](self.home / "bad:name")

    def test_windows_user_path_append_is_idempotent(self):
        registry = Mock()
        registry.KEY_SET_VALUE, registry.KEY_QUERY_VALUE = 2, 1
        registry.REG_EXPAND_SZ, registry.REG_SZ = 2, 1
        registry.CreateKeyEx.return_value = MagicMock()
        registry.QueryValueEx.return_value = ("%SystemRoot%", 2)
        with patch.dict(sys.modules, winreg=registry), patch.object(os, "name", "nt"), \
                patch.object(os, "pathsep", ";"), redirect_stdout(StringIO()):
            install["add_to_path"](self.runtime)
            expected = "%SystemRoot%;" + str(self.runtime)
            self.assertEqual(registry.SetValueEx.call_args.args[1:], ("Path", 0, 2, expected))
            registry.QueryValueEx.return_value = (expected, 2)
            install["add_to_path"](self.runtime)
            registry.SetValueEx.assert_called_once()
