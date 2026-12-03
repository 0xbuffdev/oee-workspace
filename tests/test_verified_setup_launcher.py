"""WS-I17 offline setup and launcher seam tests; no real network/browser."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

from oee_workspace import evidence as ev, launcher
from test_evidence_operations import FakeReader
from test_toolkit_consumer import PIN, valid_export

ROOT = Path(__file__).resolve().parents[1]
setup = runpy.run_path(str(ROOT / "scripts/setup-workspace.py"))
# run_path functions retain the actual globals dictionary; patch that dictionary.
setup_globals = setup["acquire"].__globals__


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.runtime = Path(temp.name) / "runtime"
        self.runtime.mkdir()

    def test_bounded_download_refuses_partial_and_tampered_bytes(self):
        url = "https://github.com/0xbuffdev/open-engineering-education/releases/download/example/a"
        expected = b"verified"
        dest = self.runtime / "asset"
        for value in (b"short", b"badbytes", expected + b"x"):
            with self.subTest(value=value):
                response = io.BytesIO(value)
                response.geturl = lambda: url
                opener = Mock()
                opener.open.return_value = response
                with patch.dict(setup_globals, {"build_opener": Mock(return_value=opener)}):
                    with self.assertRaises(ValueError):
                        setup["download_asset"](url, dest, len(expected),
                                                hashlib.sha256(expected).hexdigest())
                self.assertFalse(dest.exists())

    def test_complete_download_is_written_only_after_digest_matches(self):
        url = "https://github.com/0xbuffdev/open-engineering-education/releases/download/example/a"
        value = b"verified"
        dest = self.runtime / "asset"
        response = io.BytesIO(value)
        response.geturl = lambda: url
        opener = Mock()
        opener.open.return_value = response
        with patch.dict(setup_globals, {"build_opener": Mock(return_value=opener)}):
            setup["download_asset"](url, dest, len(value), hashlib.sha256(value).hexdigest())
        self.assertEqual(dest.read_bytes(), value)

    def test_runtime_refuses_existing_learner_directory(self):
        sentinel = self.runtime / "progress.md"
        sentinel.write_bytes(b"learner work")
        with self.assertRaisesRegex(ValueError, "dedicated directory"):
            setup["runtime_directory"](self.runtime)
        self.assertEqual(list(self.runtime.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_bytes(), b"learner work")

    def test_download_refuses_nonofficial_redirect(self):
        with self.assertRaises(ValueError):
            setup["trusted_url"]("https://example.invalid/asset")
        with self.assertRaises(ValueError):
            setup["trusted_url"]("http://github.com/asset")

    def test_interrupted_acquisition_does_not_publish_cache(self):
        store = self.runtime / "store"
        store.mkdir()
        sentinel = store / "old"
        sentinel.write_bytes(b"verified prior bytes")
        with patch.dict(setup_globals, {"download_asset": Mock(side_effect=OSError("interrupted"))}):
            with self.assertRaises(OSError):
                setup["acquire"](self.runtime)
        self.assertFalse((self.runtime / "assets").exists())
        self.assertEqual(sentinel.read_bytes(), b"verified prior bytes")
        self.assertEqual(list(self.runtime.iterdir()), [store])

    def test_invalid_existing_cache_not_replaced_or_fetched(self):
        cache = self.runtime / "assets"
        cache.mkdir()
        sentinel = cache / "prior"
        sentinel.write_bytes(b"prior")
        fetch = Mock()
        with patch.dict(setup_globals, {"download_asset": fetch}):
            with self.assertRaises(setup_globals["PublicationError"]):
                setup["acquire"](self.runtime)
        fetch.assert_not_called()
        self.assertEqual(sentinel.read_bytes(), b"prior")

    def test_offline_install_flags_and_existing_environment_protection(self):
        assets = self.runtime / "assets"
        assets.mkdir()
        calls = Mock()
        verify = Mock()
        with patch.dict(setup_globals, {"verify_assets": verify, "pip": calls,
                                        "run_python": Mock()}), patch.object(
                setup_globals["venv"], "EnvBuilder") as builder:
            python = setup["install_runtime"](self.runtime)
            builder.return_value.create.assert_called_once()
            self.assertEqual(python, setup["environment_python"](self.runtime / "venv"))
            install_calls = [entry.args[1:] for entry in calls.call_args_list
                             if entry.args[1] == "install"]
            self.assertEqual(len(install_calls), 2)
            self.assertTrue(all("--no-index" in args for args in install_calls))
            self.assertIn("--require-hashes", install_calls[0])
            self.assertIn("--no-deps", install_calls[1])
            with self.assertRaises(ValueError):
                setup["install_runtime"](self.runtime)

    def test_failed_offline_install_preserves_assets_and_prior_store(self):
        assets = self.runtime / "assets"
        assets.mkdir()
        store = self.runtime / "store"
        store.mkdir()
        sentinel = store / "prior"
        sentinel.write_bytes(b"keep")
        with patch.dict(setup_globals, {"verify_assets": Mock(),
                                        "pip": Mock(side_effect=OSError("wheel rejected"))}), patch.object(
                setup_globals["venv"], "EnvBuilder"):
            with self.assertRaises(OSError):
                setup["install_runtime"](self.runtime)
        self.assertFalse((self.runtime / "venv").exists())
        self.assertEqual(sentinel.read_bytes(), b"keep")
        self.assertTrue(assets.is_dir())


    def test_signature_rejection_cleans_only_new_environment(self):
        (self.runtime / "assets").mkdir()
        store = self.runtime / "store"
        store.mkdir()
        sentinel = store / "verified"
        sentinel.write_bytes(b"prior verified source")
        with patch.dict(setup_globals, {"verify_assets": Mock(), "pip": Mock(),
                                        "run_python": Mock(side_effect=ValueError("bad signature"))}), patch.object(
                setup_globals["venv"], "EnvBuilder"):
            with self.assertRaisesRegex(ValueError, "bad signature"):
                setup["install_runtime"](self.runtime)
        self.assertFalse((self.runtime / "venv").exists())
        self.assertEqual(sentinel.read_bytes(), b"prior verified source")
        self.assertTrue((self.runtime / "assets").is_dir())


class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name).resolve()
        self.runtime = self.parent / "runtime"
        (self.runtime / "store").mkdir(parents=True)
        app = self.parent / "application"
        app.mkdir()
        self.lock = app / "oee-curriculum.lock.json"
        self.lock.write_text(json.dumps(PIN), encoding="utf-8")
        root_patch = patch.object(launcher, "ROOT", app)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        patcher = patch.object(launcher, "APP_LOCK", self.lock)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(ev, "load_reader", return_value=FakeReader)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_existing_folder_read_only_and_new_minimum_folder(self):
        existing = self.parent / "existing"
        existing.mkdir()
        note = existing / "note.md"
        note.write_bytes(b"mine")
        result = launcher.prepare_workspace(existing, self.runtime)
        self.assertEqual(result["root"], existing)
        self.assertEqual(list(existing.iterdir()), [note])
        self.assertEqual(note.read_bytes(), b"mine")
        new = self.parent / "new"
        launcher.prepare_workspace(new, self.runtime, create=True)
        self.assertEqual((new / "oee-curriculum.lock.json").read_bytes(), self.lock.read_bytes())
        self.assertEqual(len(list(new.iterdir())), 1)

    def test_missing_source_and_wrong_selection_do_not_create_folder(self):
        target = self.parent / "new"
        with patch.object(launcher.operations, "read_course",
                          side_effect=ev.EvidenceIssue("WSE003", "incomplete", "missing")):
            with self.assertRaises(ev.EvidenceIssue):
                launcher.prepare_workspace(target, self.runtime, create=True)
        self.assertFalse(target.exists())
        with self.assertRaises(ev.EvidenceIssue):
            launcher.prepare_workspace(self.runtime / "learner", self.runtime, create=True)

    def test_incompatible_existing_lock_rejected_without_writes(self):
        existing = self.parent / "existing"
        existing.mkdir()
        lock = existing / "oee-curriculum.lock.json"
        lock.write_text(json.dumps(dict(PIN, releaseId="2026.11.2",
                                        manifestSha256="d" * 64)), encoding="utf-8")
        before = lock.read_bytes()
        with self.assertRaises(ev.EvidenceIssue):
            launcher.prepare_workspace(existing, self.runtime)
        self.assertEqual(lock.read_bytes(), before)
        self.assertEqual(list(existing.iterdir()), [lock])

    def test_browser_failure_fallback_and_startup_failure(self):
        selection = {"root": self.parent}
        start = Mock(return_value="http://127.0.0.1:41329/")
        opener = Mock(return_value=False)
        result = launcher.launch_local(selection, start, open_browser=opener)
        self.assertFalse(result["browserOpened"])
        self.assertIn(result["url"], result["instruction"])
        start.assert_called_once_with(selection)
        opener.assert_called_once_with(result["url"])
        with self.assertRaises(ev.EvidenceIssue):
            launcher.launch_local(selection, Mock(side_effect=OSError("not listening")),
                                  open_browser=opener)
        self.assertEqual(opener.call_count, 1)
        opened = launcher.launch_local(selection, start, open_browser=Mock(return_value=True))
        self.assertTrue(opened["browserOpened"])
        self.assertIsNone(opened["instruction"])

    def test_browser_is_not_opened_for_nonlocal_or_secret_url(self):
        for url in ("http://localhost:1234/", "http://192.0.2.1:1234/",
                    "http://127.0.0.1:1234/?secret=1",
                    "http://user@127.0.0.1:1234/", "http://127.0.0.1/"):
            opener = Mock()
            with self.subTest(url=url), self.assertRaises(ev.EvidenceIssue):
                launcher.launch_local({}, Mock(return_value=url), open_browser=opener)
            opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
