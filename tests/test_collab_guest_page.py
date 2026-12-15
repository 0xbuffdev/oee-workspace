"""WS-I27: the relay-served guest page contract (WSC-005/WSC-008).

Drives the reference Worker's default export with Node (no Cloudflare
runtime needed for the /join route) and checks the page the relay serves:
WebCrypto key generation, fragment handling, no persisted secrets.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

SCRIPT = """
const mod = await import("./relay/src/index.js");
const res = await mod.default.fetch(
  new Request("http://127.0.0.1:8787/join/room-xyz#i=do-not-embed-me"));
const body = await res.text();
console.log(JSON.stringify({
  status: res.status,
  contentType: res.headers.get("content-type"),
  csp: res.headers.get("content-security-policy"),
  cache: res.headers.get("cache-control"),
  body: body
}));
"""


@unittest.skipUnless(NODE, "node is required to exercise the guest page")
class GuestPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.run(
            [NODE, "--input-type=module", "-e", SCRIPT],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        cls.stdout = result.stdout
        cls.result = json.loads(result.stdout.strip().splitlines()[-1]) \
            if result.returncode == 0 else None
        cls.stderr = result.stderr

    def test_page_served_with_locked_down_headers(self):
        self.assertIsNotNone(self.result, self.stderr)
        self.assertEqual(self.result["status"], 200)
        self.assertIn("text/html", self.result["contentType"])
        self.assertIn("connect-src ws://127.0.0.1:8787", self.result["csp"])
        self.assertIn("default-src 'none'", self.result["csp"])
        self.assertEqual(self.result["cache"], "no-store")

    def test_guest_client_generates_key_and_requests_join(self):
        self.assertIsNotNone(self.result, self.stderr)
        body = self.result["body"]
        self.assertIn("crypto.subtle.generateKey", body)
        self.assertIn("P-256", body)
        self.assertIn("join.request", body)
        self.assertIn("publicKeyFingerprint", body)
        self.assertIn("history.replaceState", body)
        self.assertIn('params.get("i")', body)
        # Key pair retained in page memory for the session, never persisted.
        self.assertIn("sessionKeyPair = await crypto.subtle.generateKey", body)

    def test_guest_client_shows_presence_and_chat(self):
        self.assertIsNotNone(self.result, self.stderr)
        body = self.result["body"]
        # Presence and ephemeral chat are the WS-I28 phase 1 surface.
        self.assertIn('send("presence"', body)
        self.assertIn('send("chat.post"', body)
        self.assertIn('id="presence-list"', body)
        self.assertIn('id="chat-messages"', body)
        self.assertIn('id="chat-pause"', body)
        self.assertIn('id="following-toggle"', body)
        self.assertIn("schedulePresence", body)
        self.assertIn("participant.remove", body)
        self.assertIn('aria-live="polite"', body)
        # No var declarations anywhere in the guest client.
        self.assertNotRegex(body, r"(?m)^\s*var\s")
        # Presence identity comes from the envelope sender, not the payload.
        self.assertIn("String(message.from", body)
        # Peer text is rendered as text, never injected as HTML.
        self.assertIn("textContent", body)
        self.assertNotIn("innerHTML = ", body)

    def test_guest_client_renders_shared_lessons(self):
        self.assertIsNotNone(self.result, self.stderr)
        body = self.result["body"]
        # Lesson following is the WS-I29 phase 1 surface.
        self.assertIn('id="lesson-body"', body)
        self.assertIn('id="lesson-list"', body)
        self.assertIn('id="lesson-status"', body)
        self.assertIn('"lesson.focus"', body)
        self.assertIn('"lesson.snapshot"', body)
        self.assertIn("showLesson", body)
        self.assertIn("renderLessonList", body)
        # Only host-stamped lesson messages are followed, and blocks
        # render as text, never as page HTML (WSC-007/WSC-009).
        self.assertIn('message.from === "host"', body)
        self.assertIn("createElement", body)
        self.assertNotIn("innerHTML", body)
        # Retention limit disclosed before joining (WSC-014), reviewed
        # resources render as click-only links, cap is the shared bound.
        self.assertIn("most recent", body)
        self.assertIn("Further reading (reviewed resources)", body)
        self.assertIn("Open resource", body)
        self.assertIn("trimStoredLessons", body)
        self.assertIn("MAX_GUEST_LESSONS", body)

    def test_nothing_persisted_and_secret_not_embedded(self):
        self.assertIsNotNone(self.result, self.stderr)
        body = self.result["body"]
        self.assertNotIn("localStorage", body)
        self.assertNotIn("sessionStorage", body)
        self.assertNotIn("document.cookie", body)
        self.assertNotIn("do-not-embed-me", body)


if __name__ == "__main__":
    unittest.main()
