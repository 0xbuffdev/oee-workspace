"""Cross-platform smoke for the loopback learner session and its request checks."""
from http.client import HTTPConnection
from pathlib import Path
import re
import socket
import tempfile
from threading import Event, Thread
from time import monotonic
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlencode

from oee_workspace import launcher, transport
from oee_workspace.evidence import EvidenceIssue


class LocalTransportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = (Path(temporary.name).resolve() / "study & work")
        self.root.mkdir()
        self.selection = {"root": self.root, "source": {"releaseId": "2026.11.1 <release>"}}
        self.server = transport.LocalServer()
        self.code = self.server.activate(self.selection)
        self.thread = Thread(target=self.server.serve, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.stop()
        self.thread.join(transport.REQUEST_SECONDS + 1)
        self.server.server_close()
        self.assertFalse(self.thread.is_alive())

    def request(self, method, path, fields=None, *, headers=None, server=None):
        server = self.server if server is None else server
        connection = HTTPConnection(transport.LOOPBACK, server.server_port, timeout=3)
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
        cookie = headers["Set-Cookie"]
        self.assertIn(f"Path={self.server.scope}; HttpOnly; SameSite=Strict", cookie)
        self.cookie = cookie.split(";", 1)[0]
        status, headers, html = self.request("GET", headers["Location"], headers={"Cookie": self.cookie})
        self.assertEqual(status, 200)
        self.csrf = re.search(r'name="csrf" value="([^"]+)"', html)[1]
        return headers, html

    def test_pair_create_and_stop_foreground_session(self):
        self.assertEqual(self.server.server_address[0], transport.LOOPBACK)
        status, headers, _ = self.request("GET", "/")
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], self.server.scope)
        self.assertNotIn(self.code, headers["Location"])
        status, _, screen = self.request("GET", headers["Location"])
        self.assertEqual(status, 200)
        self.assertIn("One-time code", screen)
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
        self.thread.join(2)
        self.assertFalse(self.thread.is_alive())
        self.assertIsNone(self.server.session)
        self.assertIsNone(self.server.csrf)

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
        for filename in ("../outside.md", "nested/example.md", "C:/elsewhere.md",
                         "notes%2Fencoded.md", "plain.txt", "CON.md"):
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
