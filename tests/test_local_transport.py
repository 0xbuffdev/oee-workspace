"""Cross-platform smoke for the loopback learner session and its request checks."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import monotonic
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import quote, urlencode

from oee_workspace import browser, launcher, transport
from oee_workspace.evidence import EvidenceIssue
from oee_workspace.local import NOTE_RECOVERY


class LocalClient:
    response_timeout = 3

    def local_folder(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = (Path(temporary.name).resolve() / "study & work")
        self.root.mkdir()

    def start_server(self):
        self.server = transport.LocalServer()
        self.code = self.server.activate(self.selection)
        self.thread = Thread(target=self.server.serve, daemon=True)
        self.thread.start()

    def close_server(self):
        self.server.stop()
        self.thread.join(transport.REQUEST_SECONDS + 1)
        self.server.server_close()
        self.assertFalse(self.thread.is_alive())

    def request(self, method, path, fields=None, *, headers=None, server=None):
        server = self.server if server is None else server
        connection = HTTPConnection(transport.LOOPBACK, server.server_port, timeout=self.response_timeout)
        try:
            if isinstance(fields, dict):
                fields = urlencode(fields)
            connection.request(method, path, body=fields, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read().decode("utf-8")
        finally:
            connection.close()

    def form(self, action, fields, *, signed_in=False, extra_headers=None):
        headers = {"Origin": self.server.origin, "Content-Type": "application/x-www-form-urlencoded"}
        if signed_in:
            headers["Cookie"] = self.cookie
        if extra_headers:
            headers.update(extra_headers)
        return self.request("POST", self.server.scope + action, fields, headers=headers)

    def sign_in(self):
        status, headers, _ = self.form("session", {"code": self.code})
        self.assertEqual(status, 303)
        self.pairing_location = headers.get("Location", "")
        cookie = headers["Set-Cookie"]
        self.assertIn(f"Path={self.server.scope}; HttpOnly; SameSite=Strict", cookie)
        self.cookie = cookie.split(";", 1)[0]
        status, headers, html = self.request("GET", headers["Location"], headers={"Cookie": self.cookie})
        self.assertEqual(status, 200)
        self.csrf = re.search(r'name="csrf" value="([^"]+)"', html)[1]
        return headers, html

    def get(self, route):
        return self.request("GET", self.server.scope + route, headers={"Cookie": self.cookie})

    def submit(self, action, **fields):
        return self.form(action, urlencode({"csrf": self.csrf, **fields}, doseq=True), signed_in=True)

    def follow(self, response):
        status, headers, body = response
        self.assertEqual(status, 303, body)
        self.assertTrue(headers["Location"].startswith(self.server.scope))
        response = self.get(headers["Location"][len(self.server.scope):])
        self.assertEqual(response[0], 200, response[2])
        return response[2]

    def revision(self, html):
        return re.search(r'name="revision" value="([^"]+)"', html)[1]

    def form_revision(self, html, action):
        """Revision hidden field inside one named form (notes pages mix two)."""
        match = re.search(rf'action="{re.escape(self.server.scope + action)}".*?'
                          r'name="revision" value="([^"]+)"', html, re.S)
        self.assertIsNotNone(match, action)
        return match[1]


class LocalTransportTests(LocalClient, unittest.TestCase):
    def setUp(self):
        self.local_folder()
        self.selection = {"root": self.root, "source": {
            "releaseId": "2026.11.1 <release>", "manifestSha256": "a" * 64
        }, "lock": None, "store": None}
        self.start_server()
        self.addCleanup(self.close_server)
        stub_study = self.enterContext(patch("oee_workspace.browser.StudyWorkspace"))
        stub_study.return_value.resume.return_value = {
            "state": {"selection": None}, "startingCourses": []
        }

    def test_pair_create_and_stop_foreground_session(self):
        self.assertEqual(self.server.server_address[0], transport.LOOPBACK)
        status, headers, _ = self.request("GET", "/")
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.server.scope)
        self.assertNotIn(self.code, headers["Location"])
        status, _, screen = self.request("GET", headers["Location"])
        self.assertEqual(status, 200)
        self.assertIn("One-time code", screen)
        self.assertIn('autocomplete="one-time-code"', screen)
        self.assertNotIn(self.code, screen)
        self.assertNotIn(self.root.name, screen)

        headers, screen = self.sign_in()
        self.assertIn("study &amp; work", screen)
        self.assertIn("&lt;release&gt;", screen)
        self.assertNotIn("<release>", screen)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "same-origin")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertNotIn(self.code, screen)
        self.assertNotIn(self.cookie.split("=", 1)[1], screen)

        status, _, _ = self.form("note", {"csrf": self.csrf, "filename": "first.md"}, signed_in=True)
        self.assertEqual(status, 200)
        note = self.root / "notes" / "first.md"
        note.write_text("Learner text", encoding="utf-8")
        status, _, _ = self.form("note", {"csrf": self.csrf, "filename": "first.md"}, signed_in=True)
        self.assertEqual(status, 409)
        self.assertEqual(note.read_text(encoding="utf-8"), "Learner text")

        status, headers, html = self.form("stop", {"csrf": self.csrf}, signed_in=True)
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertIn("Workspace stopped", html)
        self.assertNotRegex(html, r"(?i)\sstyle\s*=|<style\b")
        self.thread.join(2)
        self.assertFalse(self.thread.is_alive())
        self.assertIsNone(self.server.session)
        self.assertIsNone(self.server.csrf)

    def test_favicon_served_at_root_and_scope(self):
        def fetch(path):
            connection = HTTPConnection(transport.LOOPBACK, self.server.server_port, timeout=10)
            try:
                connection.request("GET", path)
                response = connection.getresponse()
                return response.status, dict(response.getheaders()), response.read()
            finally:
                connection.close()

        for path in ("/favicon.ico", self.server.scope + "favicon.ico"):
            status, headers, body = fetch(path)
            self.assertEqual(status, 200, path)
            self.assertEqual(headers["Content-Type"], "image/x-icon")
            self.assertTrue(body.startswith(b"\x00\x00\x01\x00"), path)
            self.assertGreater(len(body), 100)
        # The navigation script is public static content like the stylesheet.
        status, headers, body = fetch(self.server.scope + "workspace.js")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/javascript"))
        self.assertIn(b"X-OEE-Partial", body)
        self.assertIn(b"pushState", body)

    def test_note_preserves_external_save_at_the_move_boundary(self):
        self.sign_in()
        note = self.follow(self.submit("new-note", filename="race.md", text="original"))
        target = self.root / "notes" / "race.md"
        original_rename = os.rename

        def rename(source, destination):
            if source == target:
                target.write_bytes(b"external save")
            return original_rename(source, destination)

        with patch("oee_workspace.local.os.rename", side_effect=rename):
            status, _, screen = self.submit("edit-note", filename=target.name,
                                            revision=self.revision(note), text="browser draft")
        self.assertEqual(status, 409)
        self.assertIn("Copies of your text were saved in", screen)
        self.assertEqual(target.read_bytes(), b"external save")
        recovery, = (self.root / NOTE_RECOVERY / target.name).iterdir()
        self.assertEqual((recovery / "previous.md").read_bytes(), b"external save")
        self.assertEqual((recovery / "draft.md").read_bytes(), b"browser draft")

    def test_note_preserves_external_save_at_the_publication_boundary(self):
        self.sign_in()
        note = self.follow(self.submit("new-note", filename="race.md", text="original"))
        target = self.root / "notes" / "race.md"
        original_link = os.link

        def link(source, destination):
            if destination == target:
                self.assertFalse(target.exists())
                target.write_bytes(b"external save")
            return original_link(source, destination)

        with patch("oee_workspace.local.os.link", side_effect=link):
            status, _, screen = self.submit("edit-note", filename=target.name,
                                            revision=self.revision(note), text="browser draft")
        self.assertEqual(status, 409)
        self.assertIn("Copies of your text were saved in", screen)
        self.assertEqual(target.read_bytes(), b"external save")
        recovery, = (self.root / NOTE_RECOVERY / target.name).iterdir()
        self.assertEqual((recovery / "previous.md").read_bytes(), b"original")
        self.assertEqual((recovery / "draft.md").read_bytes(), b"browser draft")

    def test_note_retains_the_draft_when_an_editor_saves_after_publication(self):
        self.sign_in()
        note = self.follow(self.submit("new-note", filename="race.md", text="original"))
        target = self.root / "notes" / "race.md"
        original_link = os.link

        def link(source, destination):
            original_link(source, destination)
            if destination == target:
                target.write_bytes(b"external save")

        with patch("oee_workspace.local.os.link", side_effect=link):
            status, _, screen = self.submit("edit-note", filename=target.name,
                                            revision=self.revision(note), text="browser draft")
        self.assertEqual(status, 409)
        self.assertIn("Copies of your text were saved in", screen)
        self.assertEqual(target.read_bytes(), b"external save")
        recovery, = (self.root / NOTE_RECOVERY / target.name).iterdir()
        self.assertEqual((recovery / "previous.md").read_bytes(), b"original")
        self.assertEqual((recovery / "draft.md").read_bytes(), b"browser draft")

    def test_note_save_interruption_leaves_recoverable_versions_and_allows_retry(self):
        self.sign_in()
        script = """
import os
from pathlib import Path
import sys
from unittest.mock import patch
from oee_workspace.local import save_note_at_revision

rename = os.rename

def interrupt(source, destination):
    if sys.argv[3] == "after-move":
        rename(source, destination)
    os._exit(23)

with patch("oee_workspace.local.os.rename", side_effect=interrupt):
    save_note_at_revision(Path(sys.argv[1]), Path("notes") / sys.argv[2], b"original", b"interrupted draft")
"""
        for filename, stage in (("before.md", "before-move"), ("after.md", "after-move")):
            with self.subTest(stage=stage):
                self.follow(self.submit("new-note", filename=filename, text="original"))
                result = subprocess.run([sys.executable, "-c", script, str(self.root), filename, stage],
                                        capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 23, result.stderr.decode(errors="replace"))

        self.close_server()
        self.start_server()
        self.sign_in()
        self.assertIn("Recover a note after a save problem", self.get("notes")[2])

        recovery, = (self.root / NOTE_RECOVERY / "before.md").iterdir()
        self.assertEqual((recovery / "draft.md").read_bytes(), b"interrupted draft")
        before = self.get("notes/before.md")[2]
        self.assertIn("original", before)
        self.follow(self.submit("edit-note", filename="before.md",
                                revision=self.revision(before), text="saved after restart"))
        self.assertEqual((self.root / "notes" / "before.md").read_bytes(), b"saved after restart")
        self.assertEqual((recovery / "draft.md").read_bytes(), b"interrupted draft")

        recovery, = (self.root / NOTE_RECOVERY / "after.md").iterdir()
        self.assertFalse((self.root / "notes" / "after.md").exists())
        self.assertEqual((recovery / "draft.md").read_bytes(), b"interrupted draft")
        self.assertEqual((recovery / "previous.md").read_bytes(), b"original")
        # Recover into a separate note as described by the Notes page.
        self.follow(self.submit("new-note", filename="recovered.md",
                                text=(recovery / "previous.md").read_text(encoding="utf-8")))
        self.assertEqual((self.root / "notes" / "recovered.md").read_bytes(), b"original")

    def test_request_identity_and_user_intent_are_required(self):
        self.assertEqual(self.request("GET", "/", headers={"Host": "unexpected.invalid"})[0], 403)
        self.assertEqual(self.request("GET", "/", headers={"Sec-Fetch-Site": "same-site"})[0], 403)
        self.assertEqual(self.request("GET", "/", headers={"X-Large": "a" * transport.MAX_HEADERS})[0], 431)
        self.assertEqual(self.request("OPTIONS", self.server.scope)[0], 405)
        self.assertEqual(self.request("GET", self.server.scope + "stop")[0], 405)
        self.assertEqual(self.form("session", {"code": "incorrect"})[0], 403)
        self.assertEqual(self.form("note", {"csrf": "unknown", "filename": "early.md"})[0], 403)
        self.sign_in()
        self.assertEqual(self.form("session", {"code": self.code})[0], 403)
        fields = {"csrf": self.csrf, "filename": "wrong-origin.md"}
        self.assertEqual(self.form("note", fields, signed_in=True,
                                   extra_headers={"Origin": "http://unrelated.invalid"})[0], 403)
        self.assertEqual(self.request("POST", self.server.scope + "note", fields,
                                      headers={"Cookie": self.cookie})[0], 403)
        self.assertEqual(self.form("note", {**fields, "csrf": "wrong"}, signed_in=True)[0], 403)
        self.assertEqual(self.form("stop", {"csrf": "wrong"}, signed_in=True)[0], 403)
        duplicate_cookie = f"{self.cookie}; {self.cookie}"
        auth = {"Cookie": duplicate_cookie}
        self.assertEqual(self.request("GET", self.server.scope, headers=auth)[0], 403)
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertFalse(self.server.stopping)

    def test_form_limits_and_confined_note_paths(self):
        self.sign_in()
        for filename in ("../outside.md", "SEF/../outside.md", "/absolute.md",
                         "C:/elsewhere.md", "notes%2Fencoded.md", "plain.txt", "CON.md"):
            with self.subTest(filename=filename):
                form = {"csrf": self.csrf, "filename": filename}
                self.assertEqual(self.form("note", form, signed_in=True)[0], 400)
        self.assertEqual(self.request("GET", self.server.scope + "?unexpected=1")[0], 404)
        self.assertEqual(self.form("note", f"csrf={self.csrf}&filename=malformed%.md",
                                   signed_in=True)[0], 400)
        self.assertEqual(self.form("note", f"csrf={self.csrf}&filename=a.md&filename=b.md",
                                   signed_in=True)[0], 400)
        fields = {"csrf": self.csrf, "filename": "a" * transport.MAX_FORM}
        self.assertEqual(self.form("note", fields, signed_in=True)[0], 413)
        self.assertEqual(self.form("note", {"csrf": self.csrf, "filename": "a.md", "root": "."},
                                   signed_in=True)[0], 400)
        self.assertEqual(list(self.root.iterdir()), [])

    def course_plan(self, *, preserved=False, exercises=False):
        return {"root": self.root, "source": {"releaseId": "2026.11.1"},
                "code": "SEF1", "lock": None, "store": None,
                "localLockPresent": True, "labs": False, "exercises": exercises,
                "url": "https://example.invalid/SEF1.md", "notice": "",
                "entries": ((Path("notes/SEF/SEF1/resources.md"), b"# Resources",
                             preserved),)}

    def test_course_file_preview_holds_the_plan_server_side(self):
        self.sign_in()
        plan = self.course_plan(exercises=True)
        with patch("oee_workspace.browser.operations.plan_course", return_value=plan) as planning, \
             patch("oee_workspace.browser.operations.publish_course_plan",
                   return_value=[Path("notes/SEF/SEF1/resources.md")]) as publishing:
            status, headers, _ = self.submit("course-plan", course="SEF1", labs="",
                                             exercises="1")
            self.assertEqual(status, 303, headers)
            self.assertTrue(headers["Location"].endswith("/course/SEF1/setup"), headers)
            self.assertTrue(planning.call_args.kwargs["exercises"])
            self.assertFalse(planning.call_args.kwargs["labs"])

            page = self.follow((status, headers, ""))
            self.assertIn("notes/SEF/SEF1/resources.md", page)
            self.assertIn("Create 1 missing file(s)", page)
            token = re.search(r'name="token" value="([^"]+)"', page)[1]

            rejected = self.submit("course-create", course="SEF1", token="wrong")
            self.assertNotEqual(rejected[0], 303)
            # A non-ASCII token must not reach compare_digest (which raises).
            self.assertEqual(self.submit("course-create", course="SEF1",
                                         token="wröng")[0], 422)
            publishing.assert_not_called()

            status, headers, _ = self.submit("course-create", course="SEF1", token=token)
            self.assertEqual(status, 303, headers)
            publishing.assert_called_once_with(plan)

    def test_course_file_preview_can_be_cancelled(self):
        self.sign_in()
        plan = self.course_plan(preserved=True)
        with patch("oee_workspace.browser.operations.plan_course", return_value=plan):
            self.submit("course-plan", course="SEF1", labs="", exercises="")
            self.assertEqual(self.get("course/SEF1/setup")[0], 200)
            status, headers, _ = self.submit("course-cancel", course="SEF1")
            self.assertEqual(status, 303, headers)
            self.assertEqual(self.get("course/SEF1/setup")[0], 404)

    def test_nested_notes_are_created_listed_and_edited(self):
        self.sign_in()
        page = self.follow(self.submit("new-note", filename="SEF/SEF1/resources.md",
                                       text="# Resources"))
        self.assertIn("SEF/SEF1/resources.md", page)
        self.assertIn("SEF/SEF1/resources.md", self.get("notes")[2])
        quoted = quote("SEF/SEF1/resources.md", safe="")
        _, _, note = self.get("notes/" + quoted)
        self.assertIn("Resources", note)
        revision = self.form_revision(note, "edit-note")
        self.follow(self.submit("edit-note", filename="SEF/SEF1/resources.md",
                                revision=revision, text="# Updated"))
        self.assertEqual((self.root / "notes/SEF/SEF1/resources.md").read_text(encoding="utf-8"),
                         "# Updated")
        self.assertEqual(self.get("notes/SEF%2F%2E%2E%2Foutside.md")[0], 404)
        self.assertIn("SEF/SEF1/resources.md", self.get("notes/filter/resources")[2])
        recovery = self.root / NOTE_RECOVERY / "draft.md"
        recovery.parent.mkdir(parents=True, exist_ok=True)
        recovery.write_text("recovery copy", encoding="utf-8")
        page = self.get("notes")[2]
        self.assertNotIn("notes%2F.oee-note-saves", page)
        self.assertNotIn("recovery copy", page)

    def test_evidence_page_shows_required_decision_coverage(self):
        projection = {
            "courses": [{
                "course": "SEF1", "releaseId": "2026.11.1", "manifestSha256": "a" * 64,
                "assessments": [
                    {"assessmentId": "SEF1-AS1", "reportedStates": ["met"],
                     "decisionRecorded": True, "attempts": 2,
                     "evidencePreparation": {"attemptsWithArtifactReferences": 1,
                                             "attemptsWithObservations": 1}},
                    {"assessmentId": "SEF1-AS2", "reportedStates": ["no-evidence"],
                     "decisionRecorded": False, "attempts": 0,
                     "evidencePreparation": {"attemptsWithArtifactReferences": 0,
                                             "attemptsWithObservations": 0}}],
                "outcomes": [{"outcomeId": "SEF1-O1",
                              "reportedDecisionsByAssessment": {"SEF1-AS1": ["met"]},
                              "outstandingAssessmentIds": ["SEF1-AS2"]}],
                "allRequiredAssessmentDecisionsRecorded": False,
            }],
            "records": [], "counts": {"valid": 0, "invalid": 0, "incomplete": 0},
        }
        with patch("oee_workspace.browser.operations.evidence_status",
                   return_value=projection):
            html = browser.Browser(self.server).evidence()[1]
        self.assertIn("Required decisions recorded", html)
        self.assertIn("1/2 assessments with a reported decision", html)
        self.assertIn("some required decisions are still missing", html)
        self.assertIn("SEF1-O1: SEF1-AS2", html)
        self.assertIn("It is not a grade", html)

    def test_refuses_linked_note_directory(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        try:
            (self.root / "notes").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks are unavailable in this environment")
        self.sign_in()
        self.assertEqual(self.form("note", {"csrf": self.csrf, "filename": "test.md"},
                                   signed_in=True)[0], 400)
        self.assertEqual(list(outside.iterdir()), [])

    def test_localhost_alias_host_and_origin_pair(self):
        # Typing localhost instead of the announced 127.0.0.1 (common in a
        # Windows browser under WSL) must reach the same loopback listener.
        alias = f"localhost:{self.server.server_port}"
        status, headers, _ = self.request("GET", "/", headers={"Host": alias})
        self.assertEqual(status, 303)
        status, _, screen = self.request("GET", headers["Location"], headers={"Host": alias})
        self.assertEqual(status, 200)
        self.assertIn("One-time code", screen)
        self.assertIn('autocomplete="one-time-code"', screen)
        status, headers, _ = self.request(
            "POST", self.server.scope + "session", {"code": self.code},
            headers={"Host": alias, "Origin": f"http://{alias}",
                     "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 303)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        status, _, _ = self.request("GET", self.server.scope,
                                     headers={"Host": alias, "Cookie": cookie})
        self.assertEqual(status, 200)
        for near_miss in (f"localhost:{self.server.server_port + 1}",
                          f"127.0.0.1:{self.server.server_port + 1}",
                          f"[::1]:{self.server.server_port}",
                          "localhost", "127.0.0.1"):
            with self.subTest(host=near_miss):
                self.assertEqual(self.request("GET", "/", headers={"Host": near_miss})[0], 403)

    def test_theme_form_returns_to_the_submitting_page(self):
        self.sign_in()
        status, headers, _ = self.form(
            "theme", {"csrf": self.csrf, "theme": "dark"}, signed_in=True,
            extra_headers={"Referer": self.server.origin + self.server.scope + "notes"})
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.server.scope + "notes")
        status, headers, _ = self.form(
            "theme", {"csrf": self.csrf, "theme": "light"}, signed_in=True)
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.server.scope)

    def test_failed_pairing_explains_how_to_recover(self):
        status, _, screen = self.form("session", {"code": "incorrect"})
        self.assertEqual(status, 403)
        self.assertIn("Session unavailable", screen)
        self.assertIn("invalid, already used, or expired", screen)
        self.assertIn("start it again", screen)
        self.assertNotIn("The local request was refused", screen)
        # A wrong attempt does not consume the one-time code.
        self.sign_in()
        status, _, screen = self.form("session", {"code": self.code})
        self.assertEqual(status, 403)
        self.assertIn("Session unavailable", screen)
        self.assertIn("start it again", screen)

    def test_pairing_expires_and_listener_rejects_port_collisions(self):
        self.server.pairing_deadline = monotonic() - 1
        self.assertEqual(self.form("session", {"code": self.code})[0], 403)
        self.assertEqual(self.request("GET", self.server.scope)[0], 403)
        with self.assertRaises(OSError):
            transport.LocalServer(self.server.server_port)

    def test_new_listener_has_independent_credentials(self):
        self.sign_in()
        with transport.LocalServer() as second:
            second_code = second.activate(self.selection)
            self.assertNotEqual(second.server_port, self.server.server_port)
            self.assertNotEqual(second.scope, self.server.scope)
            self.assertNotEqual(second_code, self.code)
            self.assertIsNone(second.pair(self.code))
            self.assertIsNotNone(second.pair(second_code))
            self.assertNotEqual(second.session, self.server.session)

    def test_incomplete_connection_releases_the_listener(self):
        with patch.object(transport, "REQUEST_SECONDS", 0.25):
            with socket.create_connection(self.server.server_address, timeout=2) as client:
                client.sendall(b"GET / HTTP/1.1\r\n")
                client.settimeout(2)
                try:
                    received = client.recv(1)
                except ConnectionResetError:
                    received = b""
                self.assertEqual(received, b"")
        self.assertEqual(self.request("GET", "/")[0], 303)


class NoteTextSearchTests(unittest.TestCase):
    """Bounded note reads behind content search; missing files read as empty."""

    def test_note_text_reads_and_missing_note_is_empty(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "notes").mkdir()
            (root / "notes" / "a.md").write_text("The quokka stores numbers.",
                                                 encoding="utf-8")
            server = SimpleNamespace(root=root, selection={"lock": None, "store": None},
                                     scope="/w/test/")
            view = browser.Browser(server)
            self.assertEqual(view._note_text("a.md"), "The quokka stores numbers.")
            self.assertEqual(view._note_text("missing.md"), "")


class MarkdownPreviewTests(unittest.TestCase):
    """The shared notes/source renderer: inline spans, blocks, escaping."""

    def render(self, text):
        return browser._md_blocks(text.split("\n"))

    def test_inline_formatting_links_and_escaping(self):
        html = self.render(
            "**Program:** `course` *how* [SEF10](../SEF/SEF10.md) "
            "[Web](https://example.test/x) <script>alert(1)</script> "
            "[x](javascript:alert(1)) snake_case_name")
        self.assertIn("<strong>Program:</strong>", html)
        self.assertIn("<code>course</code>", html)
        self.assertIn("<em>how</em>", html)
        self.assertIn('href="https://example.test/x"', html)
        # Relative source links render as readable text, never dead anchors.
        self.assertIn("SEF10", html)
        self.assertNotIn("../SEF/SEF10.md", html)
        self.assertNotIn("javascript:", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("snake_case_name", html)
        self.assertNotIn("<em>case</em>", html)
        # Emphasis wraps across code spans (real course-file pattern).
        wrapped = self.render("**without changing `PC`, registers** and [**bold**](https://example.test)")
        self.assertIn("<strong>without changing <code>PC</code>, registers</strong>", wrapped)
        self.assertIn("<strong>bold</strong>", wrapped)
        nested = self.render("**a *b* c** and *d **e** f*")
        self.assertIn("<strong>a <em>b</em> c</strong>", nested)
        self.assertIn("<em>d <strong>e</strong> f</em>", nested)

    def test_blocks_lists_tables_quotes_and_fences(self):
        html = self.render(
            "# Title\n\n- one\n- two\n  - nested\n\n- [x] done\n- [ ] todo\n\n"
            "3. third\n4. fourth\n\n> quoted **text**\n\n"
            "| A | B |\n| :--- | ---: |\n| `x` | y |\n\n"
            "```\n<b>code</b>\n```\n\nwrapped\nparagraph line")
        self.assertIn("<h1>Title</h1>", html)
        self.assertIn("<ul><li>one</li><li>two<ul><li>nested</li></ul></li>", html)
        self.assertIn("☑", html)
        self.assertIn("☐", html)
        self.assertIn('<ol start="3"><li>third</li><li>fourth</li></ol>', html)
        self.assertIn("<blockquote><p>quoted <strong>text</strong></p></blockquote>", html)
        self.assertIn('<th class="oee-md-r">B</th>', html)
        self.assertIn("<td><code>x</code></td>", html)
        self.assertIn("<pre><code>&lt;b&gt;code&lt;/b&gt;</code></pre>", html)
        self.assertIn("<p>wrapped paragraph line</p>", html)

    def test_course_header_sample(self):
        html = self.render(
            "**Program:** APP — Application Engineering\n"
            "**Type:** `course`\n"
            "**Prerequisites:** [SEF10](../SEF/SEF10.md) — Software Engineering Foundations\n\n"
            "> [Application Engineering](README.md) · [OEE curriculum](../README.md)")
        self.assertIn("<strong>Program:</strong> APP — Application Engineering", html)
        self.assertIn("<code>course</code>", html)
        self.assertIn("<blockquote><p>", html)
        self.assertIn("Application Engineering", html)
        self.assertNotIn("**", html)
        self.assertNotIn("`course`", html)


class ForegroundLauncherTests(unittest.TestCase):
    def test_failed_default_launch_reports_url_and_interrupt_closes_listener(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            selection = {"root": root, "source": {"releaseId": "2026.11.1"}}
            listener = transport.LocalServer()
            announced = []
            fallback = []
            notified = Event()

            def report(message):
                fallback.append(message)
                notified.set()

            def wait_for_interrupt():
                self.assertTrue(notified.wait(2))
                raise KeyboardInterrupt

            opener = Mock(return_value=False)
            with (patch.object(launcher, "LocalServer", return_value=listener),
                  patch.object(launcher, "prepare_workspace", return_value=selection),
                  patch.object(listener, "serve", side_effect=wait_for_interrupt)):
                launcher.serve_workspace(root, root, create=False,
                                         announce=lambda url, code: announced.append((url, code)),
                                         report=report, open_browser=opener)
            self.assertTrue(listener.stopping)
            self.assertIsNone(listener.bootstrap_code)
            url, code = announced[0]
            self.assertNotIn(code, url)
            opener.assert_called_once_with(url)
            self.assertEqual(fallback, ["Open this local URL manually: " + url])
            with self.assertRaises(OSError):
                connection = socket.create_connection(listener.server_address, timeout=1)
                connection.close()

    def test_bind_failure_does_not_prepare_or_create_learner_folder(self):
        with (patch.object(launcher, "LocalServer", side_effect=OSError),
              patch.object(launcher, "prepare_workspace") as prepare):
            with self.assertRaisesRegex(EvidenceIssue, "could not start"):
                launcher.serve_workspace(Path("new"), Path("runtime"), create=True,
                                         announce=Mock(), report=Mock())
            prepare.assert_not_called()


@unittest.skipUnless(os.environ.get("OEE_BROWSER_TEST_RUNTIME"), "requires the installed official runtime")
class SignedBrowserTests(LocalClient, unittest.TestCase):
    response_timeout = 30

    def setUp(self):
        self.local_folder()
        runtime = Path(os.environ["OEE_BROWSER_TEST_RUNTIME"])
        (self.root / launcher.APP_LOCK.name).write_bytes(launcher.APP_LOCK.read_bytes())
        self.selection = launcher.prepare_workspace(self.root, runtime)
        self.start_server()
        self.addCleanup(self.close_server)
        self.sign_in()

    def test_draft_readings_are_opt_in_and_read_only(self):
        def snapshot():
            return {p.relative_to(self.root): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        course = self.get("course/SEF1")[2]
        self.assertIn("Course resources", course)
        self.assertIn("Preview draft readings for Module 1", course)
        self.assertIn('reading-review/SEF1"', course)
        topic = self.get("topic/SEF1/1/1")[2]
        self.assertIn('reading-review/SEF1/1/1"', topic)
        self.assertNotIn("Computer Science Field Guide", topic)
        for suffix in ("", "/1", "/1/1"):
            status, _, page = self.get("reading-review/SEF1" + suffix)
            self.assertEqual(status, 200)
            self.assertIn("Preview only", page)
            self.assertIn("Computer Science Field Guide", page)
            if suffix:
                self.assertIn("Predict the first four digits", page)
                self.assertIn('topic/SEF1/1/1"', page)
        for route in ("readings/SEF1", "reading-review/SEF1/99", "reading-review/SEF1/1/99"):
            self.assertEqual(self.get(route)[0], 404)
        self.assertNotIn("Computer Science Field Guide", self.get("topic/SEF1/1/1")[2])
        self.assertEqual(snapshot(), before)

    def test_sys1_preview_respects_registration_and_study_boundaries(self):
        def snapshot():
            return {p.relative_to(self.root): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        self.assertIn('reading-review/SYS1"', self.get("course/SYS1")[2])
        topic = self.get("topic/SYS1/1/1")[2]
        self.assertIn('reading-review/SYS1/1/1"', topic)
        self.assertNotIn("The Program Counter", topic)
        for suffix in ("", "/1", "/1/1"):
            status, _, page = self.get("reading-review/SYS1" + suffix)
            self.assertEqual(status, 200)
            self.assertIn("Preview only", page)
            self.assertIn("The Program Counter", page)
            if suffix:
                self.assertIn("Start here", page)
                self.assertIn('topic/SYS1/1/1"', page)
        status, _, lesson = self.get("reading-review/SYS1/7/1")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", lesson)
        self.assertNotIn("Open reading:", lesson)
        for route in ("readings/SYS1", "reading-review/AI1", "reading-review/SYS1/1/5"):
            self.assertEqual(self.get(route)[0], 404)
        self.assertEqual(snapshot(), before)

    def test_sys2_preview_scopes_reused_sources_and_preserves_independent_work(self):
        before = {p.relative_to(self.root): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        self.assertIn('reading-review/SYS2"', self.get("course/SYS2")[2])
        self.assertIn("Hello, World!", self.get("reading-review/SYS2")[2])
        self.assertIn("Listing 1-1", self.get("reading-review/SYS2/1")[2])
        for key, expected, excluded in (
            ("1/1", "Listing 1-1", "Shadowing, first example"),
            ("4/5", "Asynchronous callbacks", "FFI and unwinding"),
            ("4/6", "FFI and unwinding", "Asynchronous callbacks"),
            ("7/4", "return count at EOF", "Cursor example"),
            ("7/6", "proofreading slips", "Interrupted and UnexpectedEof"),
            ("8/3", "label printer", "env_clear"),
        ):
            with self.subTest(lesson=key):
                status, _, page = self.get(f"reading-review/SYS2/{key}")
                self.assertEqual(status, 200)
                self.assertIn("Preview only", page)
                self.assertIn("Start here", page)
                self.assertIn(expected, page)
                self.assertNotIn(excluded, page)
                self.assertIn(f'topic/SYS2/{key}"', page)
        page = self.get("reading-review/SYS2/1/3")[2]
        self.assertEqual(page.count("Open reading:"), 1)
        self.assertEqual(page.count("Open resource:"), 3)
        for text in ("Defining and Instantiating Structs", "Enum Values",
                     "Matches Are Exhaustive", "WebEvent and inspect"):
            self.assertIn(text, page)
            page = page.split(text, 1)[1]
        for key in ("9/1", "9/3", "9/5"):
            status, _, page = self.get(f"reading-review/SYS2/{key}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/SYS2")[0], 404)
        topic = self.get("topic/SYS2/1/1")[2]
        self.assertIn('reading-review/SYS2/1/1"', topic)
        self.assertNotIn("Listing 1-1", topic)
        after = {p.relative_to(self.root): p.read_bytes()
                 for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_app1_preview_keeps_observations_separate_from_study(self):
        self.assertIn('reading-review/APP1"', self.get("course/APP1")[2])
        topic = self.get("topic/APP1/14/2")[2]
        self.assertIn('reading-review/APP1/14/2"', topic)
        self.assertNotIn("both faults remove the line", topic)
        status, _, page = self.get("reading-review/APP1/14/2")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        self.assertIn('topic/APP1/14/2"', page)
        self.assertLess(page.index("Check the sheet row"), page.index("both faults remove"))
        self.assertLess(page.index("both faults remove"), page.index("refused connection"))
        status, _, defense = self.get("reading-review/APP1/14/4")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP1")[0], 404)

    def test_app17_preview_separates_form_practice_from_the_defense(self):
        self.assertIn('reading-review/APP17"', self.get("course/APP17")[2])
        topic = self.get("topic/APP17/3/5")[2]
        self.assertIn('reading-review/APP17/3/5"', topic)
        self.assertNotIn("rider@example.invalid", topic)
        status, _, page = self.get("reading-review/APP17/3/5")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        self.assertIn('topic/APP17/3/5"', page)
        self.assertLess(page.index("on paper only"), page.index("outside any form"))
        self.assertLess(page.index("outside any form"), page.index("no new request"))
        status, _, defense = self.get("reading-review/APP17/10/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP17")[0], 404)

    def test_app18_preview_keeps_promise_practice_out_of_study(self):
        topic = self.get("topic/APP18/10/5")[2]
        self.assertIn('reading-review/APP18/10/5"', topic)
        self.assertNotIn("Promise.withResolvers()", topic)
        status, _, page = self.get("reading-review/APP18/10/5")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Attach both observers", "can finish later", "in input order"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP18/12/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP18")[0], 404)

    def test_app19_preview_keeps_runtime_checks_out_of_study(self):
        topic = self.get("topic/APP19/8/1")[2]
        self.assertIn('reading-review/APP19/8/1"', topic)
        self.assertNotIn("A type assertion can hide", topic)
        status, _, page = self.get("reading-review/APP19/8/1")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("parsed result to unknown", "A type assertion can hide",
                     "Replace it with an executable check"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP19/10/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP19")[0], 404)

    def test_app4_preview_separates_join_practice_from_the_defense(self):
        topic = self.get("topic/APP4/4/1")[2]
        self.assertIn('reading-review/APP4/4/1"', topic)
        self.assertNotIn("The desk collected 10", topic)
        status, _, page = self.get("reading-review/APP4/4/1")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("two loans and three repairs", "The desk collected 10",
                     "Sum fees once per tool"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP4/12/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP4")[0], 404)

    def test_app2_preview_keeps_late_reply_exercise_out_of_study(self):
        topic = self.get("topic/APP2/8/2")[2]
        self.assertIn('reading-review/APP2/8/2"', topic)
        self.assertNotIn("Release saw first", topic)
        status, _, page = self.get("reading-review/APP2/8/2")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("two pending searches", "Release saw first",
                     "Make a test adapter ignore cancellation"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP2/12/7")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP2")[0], 404)

    def test_app21_preview_keeps_decoder_exercise_out_of_study(self):
        topic = self.get("topic/APP21/5/3")[2]
        self.assertIn('reading-review/APP21/5/3"', topic)
        self.assertNotIn("Split A€ after two bytes", topic)
        status, _, page = self.get("reading-review/APP21/5/3")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Trace the euro sign", "Split A€ after two bytes",
                     "Try every split"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP21/11/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP21")[0], 404)

    def test_app20_preview_keeps_late_reply_experiment_out_of_study(self):
        topic = self.get("topic/APP20/8/3")[2]
        self.assertIn('reading-review/APP20/8/3"', topic)
        self.assertNotIn("Choose Oak, finish Oak", topic)
        status, _, page = self.get("reading-review/APP20/8/3")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Trace the two requests", "Choose Oak, finish Oak",
                     "Resolve the same pair"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP20/13/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP20")[0], 404)

    def test_app3_preview_keeps_last_seat_exercise_out_of_study(self):
        topic = self.get("topic/APP3/8/5")[2]
        self.assertIn('reading-review/APP3/8/5"', topic)
        self.assertNotIn("Both requests expect revision zero", topic)
        status, _, page = self.get("reading-review/APP3/8/5")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Read the paragraph about two updates", "Both requests expect revision zero",
                     "Hold two local claims"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP3/14/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP3")[0], 404)

    def test_app5_preview_keeps_lost_reply_exercise_out_of_study(self):
        topic = self.get("topic/APP5/5/5")[2]
        self.assertIn('reading-review/APP5/5/5"', topic)
        self.assertNotIn("The database has revision one", topic)
        status, _, page = self.get("reading-review/APP5/5/5")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Locate the commit boundary", "The database has revision one",
                     "Lose the reply after commit"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP5/13/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP5")[0], 404)

    def test_app6_preview_keeps_budget_exercise_out_of_study(self):
        topic = self.get("topic/APP6/8/3")[2]
        self.assertIn('reading-review/APP6/8/3"', topic)
        self.assertNotIn("The target allows one miss", topic)
        status, _, page = self.get("reading-review/APP6/8/3")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Find the good events", "The target allows one miss",
                     "Run the two practice counters"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP6/12/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP6")[0], 404)

    def test_app7_preview_keeps_rollback_exercise_out_of_study(self):
        topic = self.get("topic/APP7/8/9")[2]
        self.assertIn('reading-review/APP7/8/9"', topic)
        self.assertNotIn("Green saves booking B7", topic)
        status, _, page = self.get("reading-review/APP7/8/9")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Follow the database discussion", "Green saves booking B7",
                     "Run the two local versions"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP7/12/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP7")[0], 404)

    def test_app8_preview_keeps_fairness_exercise_out_of_study(self):
        topic = self.get("topic/APP8/6/4")[2]
        self.assertIn('reading-review/APP8/6/4"', topic)
        self.assertNotIn("Four Fern jobs arrive", topic)
        status, _, page = self.get("reading-review/APP8/6/4")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Follow the shared resource", "Four Fern jobs arrive",
                     "Run the two admission policies"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        status, _, defense = self.get("reading-review/APP8/15/5")
        self.assertEqual(status, 200)
        self.assertIn("Use the course text for this lesson", defense)
        self.assertNotIn("Open reading:", defense)
        self.assertEqual(self.get("readings/APP8")[0], 404)

    def test_app9_preview_keeps_receipt_exercise_out_of_study(self):
        topic = self.get("topic/APP9/3/8")[2]
        self.assertIn('reading-review/APP9/3/8"', topic)
        self.assertNotIn("Booking B7 exists", topic)
        status, _, page = self.get("reading-review/APP9/3/8")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Follow the status check", "Booking B7 exists",
                     "Run the APP9 receipt exercise"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        for number in (1, 3, 4, 6):
            with self.subTest(lesson=number):
                status, _, page = self.get(f"reading-review/APP9/7/{number}")
                self.assertEqual(status, 200)
                self.assertIn("Use the course text for this lesson", page)
                self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/APP9")[0], 404)

    def test_app10_preview_keeps_percentile_exercise_out_of_study(self):
        topic = self.get("topic/APP10/2/5")[2]
        self.assertIn('reading-review/APP10/2/5"', topic)
        self.assertNotIn("Four simulated phone visits", topic)
        status, _, page = self.get("reading-review/APP10/2/5")
        self.assertEqual(status, 200)
        self.assertIn("Preview only", page)
        for step in ("Find the nearest-rank rule", "Four simulated phone visits",
                     "Run the APP10 percentile exercise"):
            self.assertIn(step, page)
            page = page.split(step, 1)[1]
        for number in (1, 4, 6):
            with self.subTest(lesson=number):
                status, _, page = self.get(f"reading-review/APP10/13/{number}")
                self.assertEqual(status, 200)
                self.assertIn("Use the course text for this lesson", page)
                self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/APP10")[0], 404)

    def test_sys9_preview_separates_admission_from_the_independent_defense(self):
        self.assertIn('reading-review/SYS9"', self.get("course/SYS9")[2])
        self.assertIn("Creating and Using Rubrics", self.get("reading-review/SYS9")[2])
        page = self.get("reading-review/SYS9/1/1")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS9/1/1"', page)
        self.assertLess(page.index("Pick one SYS5 outcome"), page.index("A restart demo"))
        self.assertLess(page.index("A restart demo"), page.index("Make nine rows"))
        for suffix in ("7/3", "8/5", "8/6"):
            status, _, page = self.get(f"reading-review/SYS9/{suffix}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        for suffix in ("7/2", "7/4", "8/4"):
            self.assertIn("Open reading:", self.get(f"reading-review/SYS9/{suffix}")[2])
        self.assertEqual(self.get("readings/SYS9")[0], 404)

    def test_sys8_preview_keeps_the_client_denominator_and_reserves_the_defense(self):
        self.assertIn('reading-review/SYS8"', self.get("course/SYS8")[2])
        self.assertIn("Implementing SLOs", self.get("reading-review/SYS8")[2])
        page = self.get("reading-review/SYS8/1/3")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS8/1/3"', page)
        self.assertLess(page.index("Keep all 200 reads"), page.index("197 good reads"))
        self.assertLess(page.index("197 good reads"), page.index("196 known good"))
        self.assertNotIn("196 known good", self.get("reading-review/SYS8/1/4")[2])
        for lesson in (3, 4, 5):
            status, _, page = self.get(f"reading-review/SYS8/9/{lesson}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertIn("Open reading:", self.get("reading-review/SYS8/9/6")[2])
        self.assertEqual(self.get("readings/SYS8")[0], 404)

    def test_sys7_preview_separates_scheduled_work_from_integration(self):
        self.assertIn('reading-review/SYS7"', self.get("course/SYS7")[2])
        self.assertIn("Constant arrival rate", self.get("reading-review/SYS7")[2])
        page = self.get("reading-review/SYS7/2/4")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS7/2/4"', page)
        self.assertLess(page.index("Record due"), page.index("A send timer shows 3 ms"))
        self.assertLess(page.index("A send timer shows 3 ms"), page.index("synthetic values"))
        self.assertNotIn("A send timer shows 3 ms", self.get("reading-review/SYS7/2/5")[2])
        self.assertIn("Open reading:", self.get("reading-review/SYS7/9/1")[2])
        for lesson in (2, 3, 4):
            status, _, page = self.get(f"reading-review/SYS7/9/{lesson}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/SYS7")[0], 404)

    def test_sys6_preview_keeps_retry_example_and_defense_separate(self):
        self.assertIn('reading-review/SYS6"', self.get("course/SYS6")[2])
        self.assertIn("Rust raft 0.7.0", self.get("reading-review/SYS6")[2])
        page = self.get("reading-review/SYS6/2/3")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS6/2/3"', page)
        self.assertLess(page.index("Tag its next increment"), page.index("The counter stays at 6"))
        self.assertLess(page.index("The counter stays at 6"), page.index("different increment amount"))
        self.assertNotIn("Tag its next increment", self.get("reading-review/SYS6/2/4")[2])
        for lesson in (2, 3, 5):
            status, _, page = self.get(f"reading-review/SYS6/10/{lesson}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertIn("Open reading:", self.get("reading-review/SYS6/10/4")[2])
        self.assertEqual(self.get("readings/SYS6")[0], 404)

    def test_sys5_preview_keeps_tombstone_example_and_defense_separate(self):
        self.assertIn('reading-review/SYS5"', self.get("course/SYS5")[2])
        self.assertIn("LevelDB 1.23", self.get("reading-review/SYS5")[2])
        page = self.get("reading-review/SYS5/6/4")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS5/6/4"', page)
        self.assertLess(page.index("A=red at 3"), page.index("a reader at 5"))
        self.assertLess(page.index("a reader at 5"), page.index("deeper-level check"))
        self.assertNotIn("A=red at 3", self.get("reading-review/SYS5/6/5")[2])
        for lesson in (2, 3, 5):
            status, _, page = self.get(f"reading-review/SYS5/10/{lesson}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertIn("Open reading:", self.get("reading-review/SYS5/10/4")[2])
        self.assertEqual(self.get("readings/SYS5")[0], 404)

    def test_sys4_preview_distinguishes_quota_from_would_block(self):
        def snapshot():
            return {p.relative_to(self.root): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        self.assertIn('reading-review/SYS4"', self.get("course/SYS4")[2])
        self.assertIn("Mio 1.2.2", self.get("reading-review/SYS4")[2])
        page = self.get("reading-review/SYS4/4/3")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS4/4/3"', page)
        self.assertLess(page.index("first edge"), page.index("A quota is a voluntary stop"))
        self.assertLess(page.index("A quota is a voluntary stop"), page.index("three chunks"))
        self.assertNotIn("three chunks", self.get("reading-review/SYS4/4/4")[2])
        for lesson in (2, 3, 4):
            status, _, page = self.get(f"reading-review/SYS4/9/{lesson}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/SYS4")[0], 404)
        self.assertEqual(before, snapshot())

    def test_sys3_preview_separates_channel_example_from_capacity_rule(self):
        def snapshot():
            return {p.relative_to(self.root): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        self.assertIn('reading-review/SYS3"', self.get("course/SYS3")[2])
        self.assertIn("Rust Atomics and Locks", self.get("reading-review/SYS3")[2])
        page = self.get("reading-review/SYS3/6/3")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS3/6/3"', page)
        self.assertLess(page.index("The example can grow"), page.index("Reserve space"))
        self.assertLess(page.index("Reserve space"), page.index("two fixed-size jobs"))
        self.assertNotIn("The example can grow", self.get("reading-review/SYS3/6/2")[2])
        for lesson in (1, 2, 3):
            status, _, page = self.get(f"reading-review/SYS3/9/{lesson}")
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/SYS3")[0], 404)
        self.assertEqual(before, snapshot())

    def test_sys10_preview_keeps_kernel_and_extension_in_order(self):
        def snapshot():
            return {p.relative_to(self.root): p.read_bytes()
                    for p in self.root.rglob("*") if p.is_file()}

        before = snapshot()
        self.assertIn('reading-review/SYS10"', self.get("course/SYS10")[2])
        self.assertIn("MIT xv6", self.get("reading-review/SYS10")[2])
        page = self.get("reading-review/SYS10/4/4")[2]
        self.assertIn("Preview only", page)
        self.assertIn('topic/SYS10/4/4"', page)
        self.assertLess(page.index("uvmcopy"), page.index("This lab proposes an extension"))
        self.assertNotIn("SFENCE.VMA", page)
        self.assertNotIn("uvmcopy", self.get("reading-review/SYS1/1/1")[2])
        for key in ("9/2", "9/5", "9/7"):
            status, _, page = self.get("reading-review/SYS10/" + key)
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", page)
            self.assertNotIn("Open reading:", page)
        self.assertEqual(self.get("readings/SYS10")[0], 404)
        self.assertEqual(before, snapshot())

    def test_sef2_preview_matches_lesson_starts_and_course_only_topics(self):
        status, _, index = self.get("reading-review/SEF2")
        self.assertEqual(status, 200)
        self.assertIn('reading-review/SEF2/6"', index)
        status, _, module = self.get("reading-review/SEF2/6")
        self.assertEqual(status, 200)
        self.assertIn("Shallow Copy, example 4", module)
        self.assertIn("Deep Copy, example 6", module)
        for number, lesson, section, other in (
            (6, 2, "Shallow Copy, example 4", "Deep Copy, example 6"),
            (6, 6, "Deep Copy, example 6", "Shallow Copy, example 4"),
            (11, 3, "TypeVar", "Tagged unions"),
        ):
            with self.subTest(module=number, lesson=lesson):
                status, _, body = self.get(f"reading-review/SEF2/{number}/{lesson}")
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn("Start here", body)
                self.assertIn(section, body)
                self.assertNotIn(other, body)
                self.assertIn(f'topic/SEF2/{number}/{lesson}"', body)
        for key in ("9/8", "11/8"):
            status, _, body = self.get("reading-review/SEF2/" + key)
            self.assertEqual(status, 200)
            self.assertIn("Use the course text for this lesson", body)
            self.assertNotIn("Open reading:", body)
        self.assertEqual(self.get("readings/SEF2")[0], 404)

    def test_sef10_preview_keeps_practice_out_of_the_unaided_challenge(self):
        for lesson, expected, absent in (
            ("1/1", "Use the course text for this lesson", "Open reading:"),
            ("2/3", "waiting cards", "batch times"),
            ("4/2", "batch times", "waiting cards"),
            ("5/5", "PRIVATE7", "batch times"),
            ("6/6", "Use the course text for this lesson", "Open reading:"),
            ("6/7", "Use the course text for this lesson", "Open reading:"),
            ("6/8", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF10/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF10")[0], 404)

    def test_sef9_preview_separates_examples_from_independent_decisions(self):
        for lesson, expected, absent in (
            ("1/7", "header line", "0D 0A"),
            ("5/4", "before any file changes", "HIDDEN7"),
            ("5/10", "HIDDEN7", "before any file changes"),
            ("6/8", "0D 0A", "header line"),
            ("6/12", "Use the course text for this lesson", "Open reading:"),
            ("7/2", "evaluation rows", "physical lines"),
            ("7/7", "Use the course text for this lesson", "Open reading:"),
            ("8/2", "Use the course text for this lesson", "Open reading:"),
            ("8/3", "physical lines", "evaluation rows"),
            ("9/6", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF9/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF9")[0], 404)

    def test_sef7_preview_isolates_pipe_and_frame_examples(self):
        for lesson, expected, absent in (
            ("1/10", "POSIX.1-2024", "interrupted before progress"),
            ("1/12", "Use the course text for this lesson", "Open reading:"),
            ("2/5", "silent pipe", "terminating signal"),
            ("4/3", "child writes AB", "bounded poll"),
            ("4/7", "bounded poll", "child writes AB"),
            ("5/8", "all eleven bytes", "SO_ERROR"),
            ("5/12", "Use the course text for this lesson", "Open reading:"),
            ("6/3", "SO_ERROR", "all eleven bytes"),
            ("7/9", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF7/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF7")[0], 404)

    def test_sef6_preview_separates_failure_traces_and_course_only_work(self):
        for lesson, expected, absent in (
            ("4/6", "temporary pointer", "address comparison"),
            ("4/7", "address comparison", "temporary pointer"),
            ("5/6", "fragment 4,B", "payload octets"),
            ("6/1", "payload octets", "fragment 4,B"),
            ("6/3", "Only two remain", "payload octets"),
            ("9/4", "Delete AB", "Use a separate Python dictionary"),
            ("10/1", "Use the course text for this lesson", "Open reading:"),
            ("10/2", "Run clean, build and test", "Use the course text for this lesson"),
            ("10/7", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF6/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF6")[0], 404)

    def test_sef8_preview_scopes_numerical_examples_to_each_lesson(self):
        for lesson, expected, absent in (
            ("4/3", "approximate 95% interval", "zero reds"),
            ("4/4", "zero reds", "0.3775"),
            ("6/3", "3.1525", "3.0025"),
            ("6/4", "3.0025", "3.1525"),
            ("6/9", "exhausted budget", "Recompute the slope"),
            ("7/1", "Use the course text for this lesson", "Open reading:"),
            ("7/5", "without a plot", "Use the course text for this lesson"),
            ("7/6", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF8/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF8")[0], 404)

    def test_sef5_preview_separates_practice_from_independent_review(self):
        for lesson, expected, absent in (
            ("1/1", "edited folder", "stage six"),
            ("1/2", "stage six", "edited folder"),
            ("4/2", "A test command exits", "malformed practice file"),
            ("6/2", "malformed practice file", "A test command exits"),
            ("5/7", "Use the course text for this lesson", "Open reading:"),
            ("6/5", "second file beside it", "Use the course text for this lesson"),
            ("6/6", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF5/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF5")[0], 404)

    def test_sef4_preview_separates_examples_with_shared_readings(self):
        for lesson, expected, absent in (
            ("3/5", "Which empty child link", "a lost subtree"),
            ("3/6", "a lost subtree", "Which empty child link"),
            ("4/2", "first place where 5 can go", "shrinking width"),
            ("4/3", "shrinking width", "first place where 5 can go"),
            ("7/5", "stepping back from 8", "new target of 10"),
            ("7/8", "new target of 10", "stepping back from 8"),
            ("8/2", "Use the course text for this lesson", "Open reading:"),
            ("8/3", "wash the bowl", "Use the course text for this lesson"),
            ("8/6", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF4/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF4")[0], 404)

    def test_sef3_preview_scopes_shell_examples_to_the_lesson(self):
        for lesson, expected, absent in (
            ("4/2", "2&gt;&amp;1 &gt;out", "rightmost nonzero status"),
            ("4/4", "rightmost nonzero status", "2&gt;&amp;1 &gt;out"),
            ("9/2", "red fox", "zero byte called NUL"),
            ("9/3", "zero byte called NUL", "red fox"),
            ("11/2", "missing line", "Use the course text for this lesson"),
            ("11/3", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF3/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
        self.assertEqual(self.get("readings/SEF3")[0], 404)

    def test_sef11_preview_separates_diagnostic_practice_and_assessment(self):
        for lesson, expected, absent in (
            ("1/1", "Self Check, whole numbers", "Identify the Place Value of a Digit"),
            ("1/2", "Identify the Place Value of a Digit", "Self Check, whole numbers"),
            ("8/8", "transition table and final states", "Parse tree for abaabb"),
            ("8/10", "first repeated state", "transition table and final states"),
            ("9/1", "Use the course text for this lesson", "Open reading:"),
            ("9/4", "Combinatoric iterators, product", "Use the course text for this lesson"),
            ("9/5", "Use the course text for this lesson", "Open reading:"),
        ):
            with self.subTest(lesson=lesson):
                status, _, body = self.get("reading-review/SEF11/" + lesson)
                self.assertEqual(status, 200)
                self.assertIn("Preview only", body)
                self.assertIn(expected, body)
                self.assertNotIn(absent, body)
                self.assertIn(f'topic/SEF11/{lesson}"', body)
        self.assertEqual(self.get("readings/SEF11")[0], 404)

    def test_unmapped_topic_note_conflict_and_resume_after_restart(self):
        status, headers, style = self.get("workspace.css")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/css; charset=utf-8")
        self.assertIn("style-src 'self'", headers["Content-Security-Policy"])
        self.assertIn(":focus-visible", style)
        self.assertIn("Demystifying the Computer System", self.get("catalog")[2])
        self.assertIn("SEF1-AS1", self.get("course/SEF1")[2])
        status, _, topic = self.get("topic/SEF1/1/1")
        self.assertEqual(status, 200)
        self.assertIn("This course has no reading plan yet", topic)
        self.assertNotIn("Computer History Museum", topic)
        self.assertIn("Computing developments in historical and societal context",
                      self.get("topic/SEF1/8/5")[2])
        self.assertIn("Next topic", topic)
        self.assertIn("this course has no reading plan yet", self.get("topic/SEF4/1/1")[2].lower())
        self.assertEqual(self.request("GET", self.server.scope + "notes")[0], 403)
        self.assertEqual(self.get("select")[0], 405)

        active = self.follow(self.submit("select", course="SEF1", module="1",
                                        lesson="1", revision=self.revision(topic)))
        self.assertIn("Your current topic is now this lesson.", active)
        note = self.follow(self.submit("new-note", filename="study note.md",
                                       text="\n</textarea><em>learner</em>"))
        self.assertIn("&lt;/textarea&gt;&lt;em&gt;learner&lt;/em&gt;", note)
        self.assertNotIn("<em>learner</em>", note)
        self.assertEqual(self.get("notes/%2e%2e%2foutside.md")[0], 404)
        revision = self.form_revision(note, "edit-note")
        self.follow(self.submit("edit-note", filename="study note.md",
                                revision=revision, text="# Captured locally"))
        status, _, conflict = self.submit("edit-note", filename="study note.md",
                                          revision=revision, text="Unsaved draft")
        self.assertEqual(status, 409)
        self.assertIn("Unsaved draft", conflict)
        self.assertEqual((self.root / "notes" / "study note.md").read_text(), "# Captured locally")
        linked = self.follow(self.submit("link", artifact="notes/study note.md",
                                         revision=self.revision(active)))
        self.assertIn("File linked to this topic.", linked)
        self.assertIn("notes/study note.md", self.get("course/SEF1")[2])
        recorded = self.follow(self.submit("activity", revision=self.revision(linked)))
        self.assertIn("Marked as studied.", recorded)
        self.assertIn('class="oee-toast oee-toast-success"', recorded)
        self.assertIn('data-theme="dark"', self.follow(self.submit("theme", theme="dark")))

        self.close_server()
        self.start_server()
        _, home = self.sign_in()
        self.assertIn("Resume From Bits to Computers", home)
        self.assertIn('data-theme="system"', home)
        _, _, resumed = self.get("topic/SEF1/1/1")
        self.assertIn("Marked as studied</span>", resumed)
        self.assertIn("notes/study note.md", resumed)

        workspace_lock = self.root / "oee-curriculum.lock.json"
        lock = json.loads(self.selection["lock"].read_text(encoding="utf-8"))
        lock["releaseId"] = "2026.10.1"
        workspace_lock.write_text(json.dumps(lock), encoding="utf-8")
        status, _, unavailable = self.get("topic/SEF1/1/1")
        self.assertEqual(status, 422)
        self.assertIn("disagrees with selected workspace lock", unavailable)
        self.assertEqual((self.root / "notes" / "study note.md").read_text(), "# Captured locally")

    def test_theme_form_returns_to_the_submitting_page(self):
        status, headers, _ = self.form(
            "theme", {"csrf": self.csrf, "theme": "dark"}, signed_in=True,
            extra_headers={"Referer": self.server.origin + self.server.scope + "notes"})
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.server.scope + "notes")
        status, headers, _ = self.form(
            "theme", {"csrf": self.csrf, "theme": "light"}, signed_in=True)
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.server.scope)

    def test_progressive_script_and_partial_post(self):
        status, headers, script = self.get("workspace.js")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/javascript"))
        self.assertIn("script-src 'self'", headers["Content-Security-Policy"])
        # fetch() is governed by connect-src, not script-src; without it the
        # policy falls back to default-src 'none' and navigation reloads.
        self.assertIn("connect-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("X-OEE-Partial", script)
        self.assertIn("pushState", script)
        # Slower enhanced requests get the delayed global loading indicator.
        self.assertIn("LOADING_DELAY_MS = 300", script)
        self.assertIn("oee-loading", script)
        # A newer click or Back press supersedes an in-flight request rather
        # than being ignored, and links prefetch into a short-lived cache.
        self.assertIn("AbortController", script)
        self.assertIn("oee-nav-progress", script)
        self.assertIn("PREFETCH_DELAY_MS = 150", script)
        self.assertIn("oee-announcer", script)
        _, _, home = self.get("")
        self.assertIn(f'<script src="{self.server.scope}workspace.js" defer></script>', home)
        self.assertIn('id="oee-loading" class="oee-loading" role="status"', home)
        self.assertIn('class="oee-loading-spinner"', home)
        self.assertIn('id="oee-nav-progress" class="oee-nav-progress"', home)
        self.assertIn('id="oee-announcer" class="oee-sr-only"', home)
        self.assertIn('id="oee-loading-label"', home)
        # A partial POST renders the redirect target directly (no 303), with
        # the target named for history, and consumes the notice exactly once.
        status, headers, page = self.form(
            "theme", {"csrf": self.csrf, "theme": "dark"}, signed_in=True,
            extra_headers={"X-OEE-Partial": "1",
                           "Referer": self.server.origin + self.server.scope + "notes"})
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-OEE-Target"], self.server.scope + "notes")
        self.assertIn("Theme updated.", page)
        self.assertIn('data-theme="dark"', page)
        self.assertNotIn("Theme updated.", self.get("notes")[2])

    def test_browser_views_use_only_the_allowed_local_stylesheet(self):
        # The browser silently drops style attributes under the session policy.
        # Exercise populated rows as well as the shared header and footer.
        self.follow(self.submit("new-note", filename="study.md", text="# Topic"))
        attempt = self.submit("start-attempt", course="SEF1", assessment="SEF1-AS1")
        self.assertEqual(attempt[0], 303)
        attempt_path = attempt[1]["Location"][len(self.server.scope):]
        for path in ("", "catalog/sef", "course/SEF1", "topic/SEF1/1/1", "notes/new",
                     "notes/study.md", "notes/study.md/preview", "evidence/unevaluated",
                     "assessment/SEF1-AS1", attempt_path, "search"):
            with self.subTest(path=path):
                status, headers, html = self.get(path)
                self.assertEqual(status, 200)
                policy = headers["Content-Security-Policy"]
                self.assertIn("style-src 'self'", [rule.strip() for rule in policy.split(";")])
                self.assertIn("img-src 'self'", [rule.strip() for rule in policy.split(";")])
                self.assertNotIn("unsafe-inline", policy)
                self.assertIn(f'rel="stylesheet" href="{self.server.scope}workspace.css"', html)
                self.assertNotRegex(html, r"(?i)\sstyle\s*=|<style\b")
                if path.endswith("/preview"):
                    self.assertNotIn(f'action="{self.server.scope}edit-note"', html)

    def test_figma_design_port_header_sidebar_search_and_css(self):
        _, _, style = self.get("workspace.css")
        # The design's own index.css, compiled with Tailwind v4: its tokens
        # and primitives are present verbatim; no platform tokens remain.
        self.assertIn("--background: light-dark(#f6f0e6, #161310)", style)
        self.assertIn("--surface: light-dark(#ffffff, #24211d)", style)
        self.assertIn("--radius-md: 0.375rem", style)
        self.assertIn("--font-interface: system-ui, -apple-system", style)
        self.assertIn(".oee-panel", style)
        self.assertIn(r".max-w-\[78rem\]", style)
        self.assertIn(":focus-visible", style)
        self.assertNotIn("--brand-orange", style)
        self.assertIn(".oee-nav[aria-current]", style)
        self.assertIn(".oee-menu-pop", style)
        self.assertIn(".oee-drawer::backdrop", style)
        self.assertIn(".oee-progress", style)
        # WCAG 2.2 finetune: sticky-header scroll offset, essential input
        # boundary token, and the transient-status dismissal animation.
        self.assertIn("scroll-padding-top: 4rem", style)
        self.assertIn("--line: light-dark(#94826e, #88796b)", style)
        self.assertIn("border: 1px solid var(--line)", style)
        self.assertIn("@keyframes oee-toast-dismiss", style)
        self.assertIn(".oee-loading", style)
        self.assertIn("@keyframes oee-loading-spin", style)
        # Navigation feedback: immediate progress bar, busy marks, swap
        # transition, and the screen-reader-only live announcer.
        self.assertIn(".oee-nav-progress", style)
        self.assertIn("@keyframes oee-nav-progress-slide", style)
        self.assertIn(".oee-nav-pending", style)
        self.assertIn(".oee-nav-enter", style)
        self.assertIn(".oee-btn-spinner", style)
        self.assertIn(".oee-sr-only", style)
        self.assertIn("prefers-reduced-motion: no-preference", style)
        # Markdown preview semantics + platform-style tiny scrollbars.
        self.assertIn(".oee-md", style)
        self.assertIn("scrollbar-width: thin", style)
        self.assertIn("*::-webkit-scrollbar", style)

        _, _, home = self.get("")
        self.assertIn('aria-current="page"', home)
        self.assertIn('popovertarget="oee-mobile-menu"', home)
        self.assertIn(f'href="{self.server.scope}search"', home)
        self.assertIn(f'href="{self.server.scope}favicon.ico"', home)
        self.assertIn("oee-logo-top", home)
        self.assertNotIn("oee-brand", home)
        self.assertNotIn("<kbd", home)
        self.assertIn("Your offline study space", home)
        # First run (no selection): one click into SEF1 1.1, no course hunt.
        self.assertIn("Where to start", home)
        self.assertIn("<span>Start SEF1 1.1</span>", home)
        self.assertIn(f'href="{self.server.scope}topic/SEF1/1/1"', home)
        self.assertIn("topics studied", home)
        self.assertIn("Programs &amp; starting courses", home)
        self.assertIn("Study notes", home)
        self.assertIn("Recent attempts", home)

        status, _, filtered = self.get("catalog/sef")
        self.assertEqual(status, 200)
        self.assertIn("Demystifying the Computer System", filtered)
        self.assertNotIn(f'{self.server.scope}course/APP1"', filtered)
        self.assertEqual(self.get("catalog/bogus")[0], 404)
        self.assertIn(f'action="{self.server.scope}catalog-filter"',
                      self.get("catalog")[2])
        filtered_catalog = self.follow(self.submit("catalog-filter", q="Demystifying"))
        self.assertIn("Demystifying the Computer System", filtered_catalog)
        self.assertNotIn(f'{self.server.scope}course/APP1"', filtered_catalog)
        empty_catalog = self.follow(self.submit("catalog-filter", q="zzzznope"))
        self.assertIn('No courses match "zzzznope".', empty_catalog)
        self.assertEqual(self.get("catalog/filter/a/b")[0], 404)

        empty_notes = self.get("notes")[2]
        self.assertIn("No notes in this folder yet.", empty_notes)
        self.assertNotIn("No notes match this filter.", empty_notes)
        self.follow(self.submit("new-note", filename="alpha.md", text="# Alpha"))
        self.follow(self.submit("new-note", filename="beta.md", text="# Beta"))
        self.assertIn(f'action="{self.server.scope}notes-filter"', self.get("notes")[2])
        filtered_notes = self.follow(self.submit("notes-filter", q="alpha"))
        self.assertIn("alpha.md", filtered_notes)
        self.assertNotIn("beta.md", filtered_notes)
        status, _, unmatched_notes = self.get("notes/filter/zzzznope")
        self.assertEqual(status, 200)
        self.assertIn('No notes have a name matching "zzzznope".', unmatched_notes)
        self.assertEqual(self.get("notes/filter/a/b")[0], 404)
        creating = self.get("notes/new")[2]
        self.assertIn("At most 4096 bytes", creating)
        self.assertNotIn("0 / 4096", creating)
        preview = self.get("notes/alpha.md/preview")[2]
        self.assertNotIn("Save note", preview)
        self.assertIn(">Save note</button>", self.get("notes/alpha.md")[2])

        _, _, course = self.get("course/SEF1")
        self.assertIn("Course outline", course)
        self.assertIn("topics marked as studied\"", course)
        self.assertIn('<progress class="oee-progress', course)
        self.assertIn('popovertarget="course-outline"', course)
        self.assertIn('id="course-outline" popover', course)
        self.assertIn('popovertargetaction="hide"', course)
        self.assertIn("Module 1 · Bits and Representation", course)
        _, _, topic = self.get("topic/SEF1/1/1")
        self.assertIn("First topic in this course", topic)
        self.assertIn("Next topic", topic)
        self.assertIn("From Bits to Computers", topic)

        palette = self.get("search")[2]
        self.assertIn('aria-label="Search"', palette)
        self.assertIn(f'action="{self.server.scope}search"', palette)
        found = self.follow(self.submit("search", q="From Bits"))
        self.assertIn("From Bits to Computers", found)
        self.assertIn(">Topics<", found)
        empty = self.follow(self.submit("search", q="zzzznope"))
        self.assertIn("Nothing matches that search.", empty)
        self.assertIn("Tab to move · Enter to open", palette)
        self.assertNotIn("Up/Down to select", palette)
        self.assertNotIn("Esc to close", palette)

        first = self.submit("start-attempt", course="SEF1", assessment="SEF1-AS1")
        attempt_id = first[1]["Location"].rsplit("/", 1)[1]
        self.assertIn(attempt_id, self.get("evidence/unevaluated")[2])
        evidence_page = self.get("evidence")[2]
        # One checkbox set only (the rows); no duplicate panel inputs or count.
        self.assertEqual(evidence_page.count(f'value="{attempt_id}"'), 1)
        self.assertNotIn("Selected attempts (", evidence_page)
        self.assertIn("Tick an attempt in the list to include it here.", evidence_page)
        self.assertNotIn(f'{self.server.scope}attempt/{attempt_id}', self.get("evidence/met")[2])
        self.assertEqual(self.get("evidence/bogus")[0], 404)

    def test_home_uses_selected_topic_resources_assessment_work_and_release_identity(self):
        source = self.selection["source"]
        _, _, home = self.get("")
        self.assertIn("Course version", home)
        self.assertIn(f'<code class="oee-code-inline">{source["releaseId"]}</code>', home)
        self.assertIn("Course files check (SHA-256)", home)
        self.assertIn(
            f'<code class="oee-code-inline break-all text-xs">{source["manifestSha256"]}</code>', home)
        status, _, topic = self.get("topic/SEF1/1/6")
        self.assertEqual(status, 200)
        resource_notice = "This course has no reading plan yet"
        self.assertIn(resource_notice, topic)
        self.follow(self.submit("select", course="SEF1", module="1",
                                lesson="6", revision=self.revision(topic)))
        home = self.get("")[2]
        self.assertIn("Resume Addresses and Values", home)
        self.assertIn(resource_notice, home)
        self.assertIn("Read SEF1-AS1 requirements", home)
        self.assertIn("You have not saved an attempt for this course version yet", home)
        self.assertIn("Not marked yet", home)

        self.follow(self.submit("start-attempt", course="SEF1", assessment="SEF1-AS1"))
        home = self.get("")[2]
        self.assertIn("Review SEF1-AS1 attempts", home)
        self.assertIn("Some required outcomes still need a reported evaluation", home)
        self.assertIn("Not marked yet", home)

    def test_launcher_leaves_november_folder_unchanged(self):
        previous = self.root.parent / "November"
        previous.mkdir()
        name = "oee-curriculum.lock.json"
        fixture = Path(__file__).parent / "fixtures/2026.11.1" / name
        (previous / name).write_bytes(fixture.read_bytes())
        runtime = Path(os.environ["OEE_BROWSER_TEST_RUNTIME"])
        with self.assertRaisesRegex(EvidenceIssue, "disagrees with selected workspace lock"):
            launcher.prepare_workspace(previous, runtime)
        self.assertEqual(list(previous.iterdir()), [previous / name])
        self.assertEqual((previous / name).read_bytes(), fixture.read_bytes())

    def test_december_investigation_replaces_as3(self):
        status, _, page = self.get("assessment/SEF1-AS4")
        self.assertEqual(status, 200)
        self.assertIn("Manual review needed", page)
        self.assertIn("SEF1-O8", page)
        self.assertIn("attributable credible source items", page)
        # Source excerpts render formatted (like note Preview), not raw.
        self.assertIn("Open the original source on GitHub (online)", page)
        self.assertIn('<div class="oee-md oee-prose text-sm leading-relaxed">', page)
        self.assertNotIn("oee-source-pre", page)
        self.assertEqual(self.submit("start-attempt", course="SEF1", assessment="SEF1-AS3")[0], 422)
        self.assertFalse((self.root / "evidence").exists())
        attempt = self.follow(self.submit("start-attempt", course="SEF1", assessment="SEF1-AS4"))
        self.assertIn('value="SEF1-O8" checked', attempt)

    def test_assessment_attempts_and_explicit_json_export(self):
        status, _, manual = self.get("assessment/SEF4-AS1")
        self.assertEqual(status, 200)
        self.assertIn("Manual review needed", manual)
        self.assertIn("Review the full original course and linked briefs", manual)
        status, _, requirements = self.get("assessment/SEF1-AS1")
        self.assertEqual(status, 200)
        self.assertIn("Manual review needed", requirements)
        self.assertIn("conversion table", requirements)

        action = {"course": "SEF1", "assessment": "SEF1-AS1"}
        first = self.submit("start-attempt", **action)
        attempt = self.follow(first)
        first_id = first[1]["Location"].rsplit("/", 1)[1]
        second = self.submit("start-attempt", **action)
        second_id = second[1]["Location"].rsplit("/", 1)[1]
        self.assertNotEqual(first_id, second_id)
        self.assertIn("Not evaluated yet", attempt)
        outcomes = re.findall(r'name="outcome" value="([^"]+)" checked', attempt)
        self.assertGreater(len(outcomes), 1)
        attempt = self.follow(self.submit("scope-attempt", attempt=first_id,
                                          revision=self.revision(attempt), outcome=outcomes[:1]))
        self.assertEqual(re.findall(r'name="outcome" value="([^"]+)" checked', attempt), outcomes[:1])
        self.follow(self.submit("new-note", filename="work.md", text="local proof outside export"))
        revision = self.revision(attempt)
        updated = self.follow(self.submit("add-evidence", attempt=first_id, revision=revision,
                                          artifact="notes/work.md", kind="automated-check",
                                          observation="Only the sample case was tried."))
        self.assertIn("notes/work.md", updated)
        self.assertIn("Only the sample case was tried.", updated)
        self.assertIn("Not evaluated yet", updated)
        decision = {"decision": "insufficient", "evaluator": "self", "reviewer": "Learner",
                    "criteria": "One case tried.", "limits": "Other cases outstanding."}
        self.assertEqual(self.submit("evaluate", attempt=first_id, revision=revision, **decision)[0], 409)
        report = self.follow(self.submit("evaluate", attempt=first_id,
                                         revision=self.revision(updated), **decision))
        self.assertIn("Reported insufficient", report)
        self.assertIn("Other cases outstanding.", report)
        self.assertIn("Not evaluated yet", self.get("attempt/" + second_id)[2])

        status, _, export = self.get("evidence")
        self.assertEqual(status, 200)
        self.assertIn("Review user-authored text for private data", export)
        self.assertEqual(self.submit("export", attempt=first_id, filename="../unconfined.json")[0], 422)
        # A duplicated checkbox value is one selection, exported once (the
        # browser deduplicates defensively). Direct callers of
        # operations.export_attempts still reject duplicate IDs.
        deduped = self.follow(self.submit("export", attempt=[first_id, first_id], filename="bad.json"))
        self.assertIn("Exported 1 attempt(s) to exports/bad.json.", deduped)
        self.assertEqual(len(json.loads((self.root / "exports" / "bad.json").read_text())["records"]), 1)
        self.follow(self.submit("export", attempt=[first_id], filename="selected.json"))
        output = self.root / "exports" / "selected.json"
        before = output.read_bytes()
        self.assertIn(first_id.encode(), before)
        self.assertNotIn(second_id.encode(), before)
        self.assertNotIn(b"local proof outside export", before)
        self.assertEqual(self.submit("export", attempt=[second_id], filename="selected.json")[0], 422)
        self.assertEqual(output.read_bytes(), before)
        self.follow(self.submit("export", attempt=[first_id, second_id], filename="both.json"))
        self.assertIn(second_id, (output.parent / "both.json").read_text(encoding="utf-8"))

        archived = next(self.root.rglob(second_id + ".json"))
        data = json.loads(archived.read_text(encoding="utf-8"))
        data["course"]["releaseId"] = "2026.10.1"
        archived.write_text(json.dumps(data), encoding="utf-8")
        status, _, history = self.get("evidence")
        self.assertEqual(status, 200)
        self.assertIn(second_id, history)
        self.assertIn("The original material is not available in this session.", history)
        self.assertNotIn(f'value="{second_id}"', history)
        self.assertEqual(json.loads(archived.read_text())["course"]["releaseId"], "2026.10.1")

    def test_attempt_assistance_declaration(self):
        first = self.submit("start-attempt", course="SEF1", assessment="SEF1-AS1")
        attempt_id = first[1]["Location"].rsplit("/", 1)[1]
        page = self.follow(first)
        # Absence reads as not declared, with the distinction stated (WSD-004).
        self.assertIn("Help you used", page)
        self.assertIn("Not declared yet", page)
        self.assertIn("does not mean no help was used", page.lower())

        # Oversize summary is rejected with the limit named (WSD-003).
        status, _, _ = self.submit("declare-assistance", attempt=attempt_id,
                                   revision=self.revision(page), assistance_class="ai-assistant",
                                   assistance_summary="x" * 281)
        self.assertEqual(status, 422)

        declared = self.follow(self.submit(
            "declare-assistance", attempt=attempt_id, revision=self.revision(page),
            assistance_class="ai-assistant",
            assistance_summary="Used a chat assistant to explain the trace."))
        self.assertIn("You reported:", declared)
        self.assertIn("AI assistant", declared)
        self.assertIn("Used a chat assistant to explain the trace.", declared)
        # The declaration does not change the reported evaluation state (WSD-005).
        self.assertIn("Not evaluated yet", declared)

        cleared = self.follow(self.submit(
            "clear-assistance-declaration", attempt=attempt_id,
            revision=self.revision(declared)))
        self.assertIn("Not declared yet", cleared)
        stored = json.loads(next(self.root.rglob(attempt_id + ".json")).read_text())
        self.assertNotIn("assistanceDeclaration", stored)

    def test_progress_summary_and_note_text_search(self):
        # A word that appears only inside a note finds the note (PR: content search).
        self.follow(self.submit("new-note", filename="searchable.md",
                                text="The quokka stores numbers in binary."))
        status, _, page = self.get("search/quokka")
        self.assertEqual(status, 200)
        self.assertIn("searchable.md", page)

        # Fresh folder: the summary says nothing is recorded yet and states its limits.
        status, _, page = self.get("progress")
        self.assertEqual(status, 200)
        self.assertIn("Progress summary", page)
        self.assertIn("No topics marked and no attempts saved yet.", page)
        self.assertIn("does not grade your work", page)

        # Workspace settings explain updates and link the summary.
        status, _, page = self.get("")
        self.assertEqual(status, 200)
        self.assertIn("does not check for updates on its own", page)
        self.assertIn("Progress summary", page)


@unittest.skipUnless(os.environ.get("OEE_BROWSER_TEST_RUNTIME"), "requires the installed official runtime")
class InstalledCommandTests(unittest.TestCase):
    def test_command_outside_application(self):
        runtime = Path(os.environ["OEE_BROWSER_TEST_RUNTIME"]).resolve()
        commands = runtime / "venv" / "commands"
        with tempfile.TemporaryDirectory() as folder:
            cwd = Path(folder)
            # Both the caller's directory and PYTHONPATH must be excluded from imports.
            (cwd / "oee_workspace.py").write_text("raise RuntimeError('unexpected import')")
            env = dict(os.environ, PYTHONPATH=folder, PATH=str(commands) + os.pathsep + os.environ["PATH"])

            def invoke(*args, success=True):
                argv = ["oee-workspace", *args]
                if os.name == "nt":
                    argv = [os.environ["COMSPEC"], "/d", "/c", *argv]
                result = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
                return result.stdout

            self.assertIn("oee-workspace", invoke("--help"))
            self.assertIn("2026.12.1", invoke("--version"))
            self.assertIn("passed (offline)", invoke("doctor"))
            invoke("note", "add", "--dest", ".", "--path", "test.md", success=False)
            self.assertFalse((cwd / "test.md").exists())
            self.assertIn("2026.12.1", invoke("create", "study folder", "--no-browser"))
            study = cwd / "study folder"
            invoke("note", "add", "--dest", "study folder", "--path", "saved.md")
            note = study / "saved.md"
            self.assertTrue(note.is_file())
            note.write_bytes(b"keep")
            invoke("create", "study folder", "--no-browser", success=False)
            self.assertIn("2026.12.1", invoke("open", "study folder", "--no-browser"))
            self.assertEqual(note.read_bytes(), b"keep")
