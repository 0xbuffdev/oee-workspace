"""WS-I27: host-side CollaborationManager state and CLI share wiring.

The manager runs against a fake session here (no relay process): the fake
records every send and feeds queued relay messages to the reader thread,
which is exactly the surface the browser panel depends on.
"""
import argparse
import io
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from collections import deque
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from oee_workspace import cli
from oee_workspace.browser import Browser
from oee_workspace.collab import (
    CollabError, CollaborationManager, _FairLock, invite_url, make_message,
    sha256_digest,
)
from oee_workspace.evidence import EvidenceIssue


class FakeSession:
    def __init__(self, relay_url, participant_limit=12):
        self.relay_url = relay_url
        self.room_id = "room-test-1"
        self.participant_limit = participant_limit
        self.sent = []
        self.incoming = deque()
        self.invite_secrets = []
        self.closed = False
        self.ended = False
        self.fail_decide = False
        self.hang_decide = False

    def register_invite(self, secret, *, expires_in_hours=24):
        self.invite_secrets.append(secret)
        return invite_url(self.relay_url, self.room_id, secret)

    def send(self, message_type, payload):
        if message_type == "join.decided" and self.fail_decide:
            raise CollabError("relay refused the decision")
        self.sent.append((message_type, payload))

    def decide_join(self, participant_id, approved, *, role="viewer"):
        if self.hang_decide:
            time.sleep(1.0)
        if approved:
            self.send("join.decided", {
                "participantId": participant_id, "decision": "approved", "role": role})
        else:
            self.send("join.decided", {
                "participantId": participant_id, "decision": "rejected"})

    def set_role(self, participant_id, role):
        self.send("role.set", {"participantId": participant_id, "role": role})

    def remove_participant(self, participant_id):
        self.send("participant.remove", {"participantId": participant_id})

    def revoke_invite(self, secret=None, *, digest=None):
        self.send("invite.revoke", {"digest": digest})

    def recv(self, timeout=None):
        if self.incoming:
            return self.incoming.popleft()
        time.sleep(min(timeout or 0, 0.05))
        return None

    def end(self):
        self.ended = True
        self.closed = True

    def close(self):
        self.closed = True


def make_manager(**kwargs):
    sessions = []

    def factory(relay_url, participant_limit=12):
        session = FakeSession(relay_url, participant_limit)
        sessions.append(session)
        return session

    manager = CollaborationManager(
        "ws://127.0.0.1:8787", session_factory=factory, **kwargs)
    return manager, sessions


def wait_status(manager, status, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if manager.status == status:
            return
        time.sleep(0.02)
    raise AssertionError(f"manager status is {manager.status!r}, expected {status!r}")


FP = "cd" * 32


def join_message(participant_id="p-1234abcd", name="Ada", fingerprint=FP,
                 invite_digest=""):
    payload = {"displayName": name, "publicKeyFingerprint": fingerprint}
    if invite_digest:
        payload["inviteDigest"] = invite_digest
    return make_message("join.request", "room-test-1", participant_id, payload)


class FairLockTests(unittest.TestCase):
    def test_queued_sender_runs_before_readers_next_poll(self):
        # Regression: the reader thread used to barge ahead of a queued
        # sender on every poll cycle, starving panel sends past 2s.
        lock = _FairLock()
        order = []

        def reader():
            for index in range(20):
                with lock:
                    order.append(("reader", index))
                    time.sleep(0.02)  # holds the lock like a blocking recv

        def sender():
            time.sleep(0.03)
            with lock:
                order.append(("sender", -1))

        threads = [threading.Thread(target=reader),
                   threading.Thread(target=sender)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
        sender_at = [i for i, row in enumerate(order) if row[0] == "sender"][0]
        self.assertLess(sender_at, 20)
        with lock:  # re-entrant for the owning thread (pong/close paths)
            with lock:
                pass


class ManagerLifecycleTests(unittest.TestCase):
    def test_start_pending_approve_role_remove_end(self):
        invites = []
        manager, sessions = make_manager(
            on_invite=lambda url, room, relay: invites.append((url, room, relay)))
        self.addCleanup(manager.shutdown)
        self.assertTrue(manager.start())
        self.assertFalse(manager.start())  # already starting/ready
        wait_status(manager, "ready")
        session = sessions[0]
        snapshot = manager.snapshot()
        self.assertEqual(snapshot["roomId"], "room-test-1")
        self.assertEqual(len(snapshot["invites"]), 1)
        self.assertEqual(invites[0][1], "room-test-1")
        self.assertIn(session.invite_secrets[0], invites[0][0])

        session.incoming.append(join_message(
            name="<script>x</script>",
            invite_digest=sha256_digest(session.invite_secrets[0])))
        deadline = time.time() + 5
        while not manager.snapshot()["pending"] and time.time() < deadline:
            time.sleep(0.02)
        pending = manager.snapshot()["pending"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["participantId"], "p-1234abcd")

        manager.approve("p-1234abcd", "viewer")
        self.assertIn(("join.decided", {
            "participantId": "p-1234abcd", "decision": "approved", "role": "viewer"}),
            session.sent)
        snapshot = manager.snapshot()
        self.assertEqual(snapshot["pending"], [])
        self.assertEqual(snapshot["participants"][0]["role"], "viewer")

        # Following is unknown until the guest's own presence reports it.
        self.assertIsNone(manager.snapshot()["participants"][0]["following"])

        # Presence/chat are live panel state now (WS-I28, WSC-010): only the
        # sender-keyed following self-report is adopted — claimed renames
        # and roles never stick — and chat bodies live only in the bounded
        # in-memory chat list.
        session.incoming.append(make_message(
            "presence", "room-test-1", "p-1234abcd",
            {"displayName": "Ada", "role": "host", "following": False}))
        session.incoming.append(make_message(
            "chat.post", "room-test-1", "p-1234abcd", {"text": "secret body"}))
        time.sleep(0.3)
        row = manager.snapshot()["participants"][0]
        self.assertEqual(row["displayName"], "<script>x</script>")
        self.assertEqual(row["role"], "viewer")
        self.assertIs(row["following"], False)
        self.assertNotIn("lastPresenceAt", row)
        self.assertNotIn("secret body", repr(row))
        chat = manager.snapshot()["chat"]
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0]["participantId"], "p-1234abcd")
        self.assertEqual(chat[0]["displayName"], "<script>x</script>")
        self.assertEqual(chat[0]["text"], "secret body")
        self.assertNotIn("seq", chat[0])
        # Approval re-announced the host (on its spacing thread) so the new
        # guest can list it.
        deadline = time.time() + 5
        while ("presence", {"displayName": "Host", "following": True}) \
                not in session.sent and time.time() < deadline:
            time.sleep(0.02)
        self.assertIn(("presence", {"displayName": "Host", "following": True}),
                      session.sent)

        manager.set_role("p-1234abcd", "collaborator")
        self.assertEqual(manager.snapshot()["participants"][0]["role"], "collaborator")

        manager.remove("p-1234abcd")
        self.assertEqual(manager.snapshot()["participants"], [])
        self.assertIn(("participant.remove", {"participantId": "p-1234abcd"}), session.sent)

        manager.end()
        self.assertTrue(session.ended)
        snapshot = manager.snapshot()
        self.assertEqual(snapshot["status"], "ended")
        self.assertEqual(snapshot["invites"], [])
        self.assertEqual(snapshot["chat"], [])  # room end discards the thread

    def test_reject_and_failed_decision_restores_pending(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        session.incoming.append(join_message())
        deadline = time.time() + 5
        while not manager.snapshot()["pending"] and time.time() < deadline:
            time.sleep(0.02)

        session.fail_decide = True
        with self.assertRaises(CollabError):
            manager.approve("p-1234abcd", "viewer")
        self.assertEqual(len(manager.snapshot()["pending"]), 1)

        session.fail_decide = False
        manager.reject("p-1234abcd")
        self.assertEqual(manager.snapshot()["pending"], [])

    def test_bounded_send_times_out_and_restores_pending(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager._send_timeout = 0.05
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        session.incoming.append(join_message())
        deadline = time.time() + 5
        while not manager.snapshot()["pending"] and time.time() < deadline:
            time.sleep(0.02)
        session.hang_decide = True
        started = time.monotonic()
        with self.assertRaises(CollabError):
            manager.approve("p-1234abcd", "viewer")
        self.assertLess(time.monotonic() - started, 0.9)
        self.assertEqual(len(manager.snapshot()["pending"]), 1)

    def test_send_chat_records_host_message_and_rejects_bad_text(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        manager.send_chat("hello room")
        self.assertIn(("chat.post", {"text": "hello room"}), session.sent)
        chat = manager.snapshot()["chat"]
        self.assertEqual(len(chat), 1)
        self.assertEqual(chat[0]["participantId"], "host")
        self.assertEqual(chat[0]["text"], "hello room")
        for bad in ("", "   ", "x" * 4001, None):
            with self.assertRaises(CollabError, msg=repr(bad)[:30]):
                manager.send_chat(bad)
        self.assertEqual(len(manager.snapshot()["chat"]), 1)

    def test_chat_and_presence_from_unapproved_senders_ignored(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        session.incoming.append(make_message(
            "chat.post", "room-test-1", "p-stranger", {"text": "not approved"}))
        session.incoming.append(make_message(
            "presence", "room-test-1", "p-stranger",
            {"displayName": "Mallory", "role": "collaborator", "following": True}))
        session.incoming.append(make_message(
            "chat.post", "room-test-1", "host", {"text": "spoofed host"}))
        time.sleep(0.3)
        snapshot = manager.snapshot()
        self.assertEqual(snapshot["chat"], [])
        self.assertEqual(snapshot["participants"], [])

    def test_relay_room_end_discards_chat_and_membership(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        session.incoming.append(join_message())
        deadline = time.time() + 5
        while not manager.snapshot()["pending"] and time.time() < deadline:
            time.sleep(0.02)
        manager.approve("p-1234abcd", "viewer")
        session.incoming.append(make_message(
            "chat.post", "room-test-1", "p-1234abcd", {"text": "last words"}))
        deadline = time.time() + 5
        while not manager.snapshot()["chat"] and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(len(manager.snapshot()["chat"]), 1)
        # Relay-initiated room end discards the thread, not just host end().
        session.incoming.append(make_message("room.end", "room-test-1", "host", {}))
        deadline = time.time() + 5
        while manager.status != "ended" and time.time() < deadline:
            time.sleep(0.02)
        snapshot = manager.snapshot()
        self.assertEqual(snapshot["chat"], [])
        self.assertEqual(snapshot["participants"], [])
        self.assertEqual(snapshot["invites"], [])

    def test_participant_remove_broadcast_evicts_row(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        session.incoming.append(join_message())
        deadline = time.time() + 5
        while not manager.snapshot()["pending"] and time.time() < deadline:
            time.sleep(0.02)
        manager.approve("p-1234abcd", "viewer")
        self.assertEqual(len(manager.snapshot()["participants"]), 1)
        session.incoming.append(make_message(
            "participant.remove", "room-test-1", "relay",
            {"participantId": "p-1234abcd"}))
        deadline = time.time() + 5
        while manager.snapshot()["participants"] and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(manager.snapshot()["participants"], [])

    def test_send_chat_rate_limit_rejects_before_echo(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        for index in range(5):  # relay burst allowance
            manager.send_chat(f"burst {index}")
        with self.assertRaises(CollabError):
            manager.send_chat("one too many")
        self.assertEqual(len(manager.snapshot()["chat"]), 5)

    def test_expired_invites_purged_from_snapshot(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        digest = sha256_digest(sessions[0].invite_secrets[0])
        manager._invites[digest]["expiresAt"] = 1
        self.assertEqual(manager.snapshot()["invites"], [])

    def test_add_and_revoke_invite(self):
        manager, sessions = make_manager()
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        url = manager.add_invite(2)
        digest = sha256_digest(session.invite_secrets[-1])
        self.assertEqual(url, invite_url(manager.snapshot()["relayUrl"],
                                         "room-test-1", session.invite_secrets[-1]))
        self.assertIn(digest, {row["digest"] for row in manager.snapshot()["invites"]})
        # A pending row bound to this invite is dropped by the revoke.
        session.incoming.append(join_message(invite_digest=digest))
        deadline = time.time() + 5
        while not manager.snapshot()["pending"] and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(len(manager.snapshot()["pending"]), 1)
        manager.revoke_invite(digest)
        self.assertEqual(manager.snapshot()["pending"], [])
        self.assertNotIn(digest,
                         {row["digest"] for row in manager.snapshot()["invites"]})
        self.assertIn(("invite.revoke", {"digest": digest}), session.sent)

    def test_unreachable_relay_marks_unavailable_not_crash(self):
        def factory(relay_url, participant_limit=12):
            raise CollabError("could not reach the relay")

        manager = CollaborationManager("ws://127.0.0.1:9", session_factory=factory)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "unavailable")
        self.assertIn("could not reach", manager.snapshot()["error"])
        manager.end()
        self.assertEqual(manager.status, "ended")

    def test_duplicate_display_names_disambiguated_in_order(self):
        pending = [{"participantId": "p-1", "displayName": "Ada"},
                   {"participantId": "p-2", "displayName": "ada"},
                   {"participantId": "p-3", "displayName": "Bob"}]
        participants = [{"participantId": "p-4", "displayName": "Ada"}]
        labels = Browser._collab_labels(pending, participants)
        self.assertEqual(labels["p-1"], "Ada")
        self.assertEqual(labels["p-2"], "ada (2)")
        self.assertEqual(labels["p-3"], "Bob")
        self.assertEqual(labels["p-4"], "Ada (3)")


def _lesson_focus(course="SEF1", module=1, lesson=1):
    return {"releaseId": "2026.12.1", "manifestSha256": "ab" * 32,
            "course": course, "module": module, "lesson": lesson}


def _lesson_snapshot(focus, title="Title", text="Objective text.", resources=None):
    return {**focus, "title": title,
            "blocks": [{"kind": "heading", "level": 3, "text": title},
                       {"kind": "paragraph", "text": text}],
            "resources": resources or []}


def _lesson_result(focus, title="Title", text="Objective text."):
    """Study-owned builder result: focus + snapshot from one identity."""
    return {"focus": focus, "title": title,
            "snapshot": _lesson_snapshot(focus, title, text)}


def _wait_sent(session, message_type, timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if any(kind == message_type for kind, _ in session.sent):
            return
        time.sleep(0.02)
    raise AssertionError(f"{message_type} was not sent; sent={session.sent!r}")


def _sent_of(session, message_type):
    return [payload for kind, payload in session.sent if kind == message_type]


class LessonPublishingTests(unittest.TestCase):
    """WS-I29: settled focus/snapshot publishing behind the panel."""

    def test_focus_then_snapshot_and_refocus_resends(self):
        manager, sessions = make_manager(lesson_delay=0.05)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        focus_a = _lesson_focus()
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus_a, "Alpha"))
        _wait_sent(session, "lesson.snapshot")
        self.assertEqual(_sent_of(session, "lesson.focus"), [focus_a])
        snapshots = _sent_of(session, "lesson.snapshot")
        self.assertEqual(len(snapshots), 1)
        self.assertNotIn("courseSha256", snapshots[0])
        self.assertEqual(snapshots[0]["resources"], [])
        # Same lesson viewed again: nothing is resent.
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus_a, "Alpha"))
        time.sleep(0.3)
        self.assertEqual(len(_sent_of(session, "lesson.focus")), 1)
        self.assertEqual(len(_sent_of(session, "lesson.snapshot")), 1)
        # A different course: focus and its snapshot.
        focus_b = _lesson_focus(course="AI1", module=2, lesson=3)
        manager.note_lesson_view("AI1", 2, 3, lambda: _lesson_result(focus_b, "Beta"))
        time.sleep(0.3)
        self.assertEqual(_sent_of(session, "lesson.focus"), [focus_a, focus_b])
        self.assertEqual(len(_sent_of(session, "lesson.snapshot")), 2)
        # Back to the first lesson: focus again, and its snapshot is
        # re-sent so a bounded relay regains it after eviction (WSC-014).
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus_a, "Alpha"))
        time.sleep(0.3)
        self.assertEqual(_sent_of(session, "lesson.focus"), [focus_a, focus_b, focus_a])
        self.assertEqual(len(_sent_of(session, "lesson.snapshot")), 3)
        shared = manager.snapshot()["lesson"]
        self.assertEqual(
            (shared["course"], shared["module"], shared["lesson"], shared["title"]),
            ("SEF1", 1, 1, "Alpha"))
        self.assertFalse(manager.snapshot()["lessonPending"])

    def test_settle_supersedes_rapid_views(self):
        manager, sessions = make_manager(lesson_delay=0.3)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        session = sessions[0]
        focus_a = _lesson_focus()
        focus_b = _lesson_focus(lesson=2)
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus_a, "Alpha"))
        manager.note_lesson_view("SEF1", 1, 2, lambda: _lesson_result(focus_b, "Beta"))
        time.sleep(0.8)
        self.assertEqual(_sent_of(session, "lesson.focus"), [focus_b])
        snapshots = _sent_of(session, "lesson.snapshot")
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0]["lesson"], 2)

    def test_view_before_start_flushes_when_ready(self):
        manager, sessions = make_manager(lesson_delay=0.05)
        self.addCleanup(manager.shutdown)
        focus = _lesson_focus()
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus, "Alpha"))
        manager.start()
        wait_status(manager, "ready")
        _wait_sent(sessions[0], "lesson.snapshot")
        self.assertEqual(_sent_of(sessions[0], "lesson.focus"), [focus])

    def test_room_end_clears_published_marks(self):
        manager, sessions = make_manager(lesson_delay=0.05)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        focus = _lesson_focus()
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus, "Alpha"))
        _wait_sent(sessions[0], "lesson.snapshot")
        sessions[0].incoming.append(make_message("room.end", "room-test-1", "host", {}))
        wait_status(manager, "ended")
        self.assertIsNone(manager.snapshot()["lesson"])
        manager.start()
        wait_status(manager, "ready")
        fresh = sessions[-1]
        self.assertIsNot(fresh, sessions[0])
        manager.note_lesson_view("SEF1", 1, 1, lambda: _lesson_result(focus, "Alpha"))
        _wait_sent(fresh, "lesson.snapshot")
        self.assertEqual(_sent_of(fresh, "lesson.focus"), [focus])

    def test_failed_snapshot_build_sends_nothing(self):
        manager, sessions = make_manager(lesson_delay=0.05)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        manager.note_lesson_view("SEF1", 1, 1, lambda: None)
        time.sleep(0.3)
        self.assertEqual(_sent_of(sessions[0], "lesson.focus"), [])
        self.assertEqual(_sent_of(sessions[0], "lesson.snapshot"), [])
        snapshot = manager.snapshot()
        self.assertIsNone(snapshot["lesson"])
        self.assertTrue(snapshot["lessonPending"])

    def test_identity_mismatch_sends_nothing(self):
        manager, sessions = make_manager(lesson_delay=0.05)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        other = _lesson_focus(lesson=2)
        manager.note_lesson_view(
            "SEF1", 1, 1, lambda: _lesson_result(other, "Other"))
        time.sleep(0.3)
        self.assertEqual(_sent_of(sessions[0], "lesson.focus"), [])
        self.assertEqual(_sent_of(sessions[0], "lesson.snapshot"), [])
        self.assertIsNone(manager.snapshot()["lesson"])

    def test_oversize_snapshot_dropped_whole(self):
        manager, sessions = make_manager(lesson_delay=0.05)
        self.addCleanup(manager.shutdown)
        manager.start()
        wait_status(manager, "ready")
        focus = _lesson_focus()
        manager.note_lesson_view(
            "SEF1", 1, 1,
            lambda: _lesson_result(focus, "Alpha", "x" * 300_000))
        time.sleep(0.4)
        self.assertEqual(_sent_of(sessions[0], "lesson.focus"), [])
        self.assertEqual(_sent_of(sessions[0], "lesson.snapshot"), [])
        self.assertIsNone(manager.snapshot()["lesson"])
        self.assertTrue(manager.snapshot()["lessonPending"])


class BrowserLessonHookTests(unittest.TestCase):
    """The topic-view hook records committed locators only."""

    def _browser(self, manager, prefetch=False):
        result = {"focus": _lesson_focus(), "title": "First",
                  "snapshot": {"blocks": []}}
        study = SimpleNamespace(
            lesson_snapshot=lambda code, m, l: result)
        browser = SimpleNamespace(
            server=SimpleNamespace(collaboration=manager), study=lambda: study)
        browser.lesson_prefetch = prefetch
        browser.expected_result = result
        return browser

    def test_no_manager_is_a_silent_noop(self):
        browser = self._browser(None)
        Browser._note_lesson_view(browser, "SEF1", 1, 1)

    def test_prefetch_records_nothing(self):
        calls = []
        manager = SimpleNamespace(note_lesson_view=lambda *args: calls.append(args))
        browser = self._browser(manager, prefetch=True)
        Browser._note_lesson_view(browser, "SEF1", 1, 1)
        self.assertEqual(calls, [])

    def test_locator_and_builder_recorded(self):
        calls = []
        manager = SimpleNamespace(note_lesson_view=lambda *args: calls.append(args))
        browser = self._browser(manager)
        Browser._note_lesson_view(browser, "SEF1", 1, 1)
        self.assertEqual(len(calls), 1)
        course, module, lesson, build = calls[0]
        self.assertEqual((course, module, lesson), ("SEF1", 1, 1))
        self.assertEqual(build(), browser.expected_result)
class ShareCommandTests(unittest.TestCase):
    def _args(self):
        return argparse.Namespace(
            relay="ws://127.0.0.1:8787", participants=12, expiry_hours=24,
            runtime=Path("/runtime"), dest=Path("/folder"), create=False)

    def test_share_starts_local_session_with_collaboration(self):
        captured = {}

        def fake_serve(destination, runtime, *, create, announce, report,
                       on_ready=None, collaboration=None, launch_browser=True):
            captured.update(destination=destination, runtime=runtime,
                            create=create, collaboration=collaboration,
                            launch_browser=launch_browser)
            announce("http://127.0.0.1:1234/", "code-1")
            collaboration["on_invite"](
                "http://127.0.0.1:8787/join/room#i=secret", "room", "ws://127.0.0.1:8787")
            collaboration["on_event"]("join.request", {
                "displayName": "\x1b[31mAda\x1b[0m", "publicKeyFingerprint": FP})

        out = io.StringIO()
        with patch("oee_workspace.launcher.serve_workspace", fake_serve), \
                patch.object(sys.stderr, "isatty", return_value=True), \
                redirect_stdout(out):
            cli.share_room(self._args())
        printed = out.getvalue()
        self.assertEqual(captured["destination"], Path("/folder"))
        self.assertEqual(captured["runtime"], Path("/runtime"))
        self.assertTrue(captured["launch_browser"])
        self.assertTrue(captured["collaboration"]["start"])
        self.assertEqual(captured["collaboration"]["relay"], "ws://127.0.0.1:8787")
        self.assertIn("Invitation (share privately", printed)
        self.assertIn("Collaboration panel", printed)
        self.assertNotIn("\x1b", printed)  # terminal-safe rendering

    def test_share_rejects_bad_relay_before_serving(self):
        args = self._args()
        args.relay = "ws://relay.example.com"
        with self.assertRaises(EvidenceIssue):
            cli.share_room(args)

    def test_parser_accepts_folder_and_no_browser(self):
        parsed = cli.parser(Path("/runtime")).parse_args(
            ["share", "some-folder", "--no-browser", "--relay", "ws://127.0.0.1:8787"])
        self.assertEqual(parsed.folder, Path("some-folder"))
        self.assertTrue(parsed.no_browser)
        self.assertIs(parsed.run, cli.share_room)


if __name__ == "__main__":
    unittest.main()
