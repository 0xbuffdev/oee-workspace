"""WS-I26: relay URL policy, WSC-007 envelopes, and host adapter interop.

Live cases run the host adapter against the independent minimal relay in
collab_test_relay.py (standard library only, written from Specification
0007 alone), proving the protocol does not depend on one vendor.
"""
import hashlib
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from collab_test_relay import MinimalRelay
FP = "ab" * 32  # a valid 64-hex guest fingerprint


from oee_workspace.collab import (
    MAX_CHAT_CHARS, CollabError, ConnectionClosed, HostSession, RelayConnection,
    invite_url, make_message, new_host_credential, new_room_id, new_secret,
    resolve_relay_url, room_endpoint, sha256_digest, validate_message,
)
from test_collab_host import _lesson_focus, _lesson_snapshot


class RelayUrlTests(unittest.TestCase):
    def test_remote_wss_accepted(self):
        self.assertEqual(resolve_relay_url("wss://relay.example.com/"),
                         "wss://relay.example.com")

    def test_remote_ws_rejected(self):
        with self.assertRaises(CollabError):
            resolve_relay_url("ws://relay.example.com")

    def test_loopback_ws_accepted_for_development(self):
        self.assertEqual(resolve_relay_url("ws://127.0.0.1:8787"),
                         "ws://127.0.0.1:8787")
        self.assertEqual(resolve_relay_url("ws://localhost:8787/"),
                         "ws://localhost:8787")

    def test_env_var_precedence(self):
        with patch.dict(os.environ, {"OEE_COLLAB_RELAY_URL": "wss://env.example.com"}):
            self.assertEqual(resolve_relay_url(), "wss://env.example.com")
            self.assertEqual(resolve_relay_url("wss://arg.example.com"),
                             "wss://arg.example.com")

    def test_credentials_and_fragments_rejected(self):
        for url in ("wss://user:pass@relay.example.com",
                    "wss://relay.example.com/#i=secret",
                    "https://relay.example.com",
                    "relay.example.com"):
            with self.assertRaises(CollabError, msg=url):
                resolve_relay_url(url)


class EnvelopeTests(unittest.TestCase):
    def test_make_and_validate_round_trip(self):
        message = make_message("chat.post", "room1", "host", {"text": "hello"})
        self.assertEqual(message["v"], 1)
        self.assertEqual(validate_message(message), message)

    def test_chat_length_cap(self):
        make_message("chat.post", "r", "host", {"text": "x" * MAX_CHAT_CHARS})
        with self.assertRaises(CollabError):
            make_message("chat.post", "r", "host", {"text": "x" * (MAX_CHAT_CHARS + 1)})

    def test_unknown_type_rejected_locally(self):
        with self.assertRaises(CollabError):
            make_message("bogus.type", "r", "host", {})

    def test_snapshot_cap_larger_than_general_cap(self):
        big = "x" * (70 * 1024)  # over the 64 KiB general cap, under snapshot cap
        make_message("lesson.snapshot", "r", "host", {"text": big})
        with self.assertRaises(CollabError):
            make_message("chat.post", "r", "host", {"text": big})
        with self.assertRaises(CollabError):
            make_message("lesson.snapshot", "r", "host", {"text": "x" * (300 * 1024)})

    def test_validate_rejects_bad_envelopes(self):
        good = make_message("presence", "r", "host", {})
        for broken in (None, [], {**good, "v": 2}, {**good, "type": "nope"},
                       {**good, "room": ""}, {**good, "payload": []}):
            with self.assertRaises(CollabError, msg=repr(broken)):
                validate_message(broken)


class CredentialTests(unittest.TestCase):
    def test_room_and_secret_entropy_lengths(self):
        # token_urlsafe(16) encodes 128 bits; token_urlsafe(32) 256 bits.
        self.assertGreaterEqual(len(new_room_id()), 22)
        self.assertGreaterEqual(len(new_secret()), 22)
        self.assertGreaterEqual(len(new_host_credential()), 43)

    def test_digest_is_sha256_of_secret(self):
        secret = new_secret()
        self.assertEqual(sha256_digest(secret),
                         hashlib.sha256(secret.encode()).hexdigest())
        self.assertNotIn(secret, sha256_digest(secret))

    def test_invite_secret_travels_in_fragment_only(self):
        url = invite_url("wss://relay.example.com", "room1", "s3cr3t")
        self.assertEqual(url, "https://relay.example.com/join/room1#i=s3cr3t")
        self.assertNotIn("?i=", url)

    def test_participant_limit_bounds_checked_before_connect(self):
        for bad in (1, 51):
            with self.assertRaises(CollabError):
                HostSession.create("wss://127.0.0.1:9", participant_limit=bad)


class LiveInteropTests(unittest.TestCase):
    def setUp(self):
        self.relay = MinimalRelay().start()
        self.addCleanup(self.relay.stop)
        self.host = HostSession.create(self.relay.url)
        self.addCleanup(self.host.close)

    def _guest(self):
        connection = RelayConnection.connect(
            room_endpoint(self.relay.url, self.host.room_id))
        self.addCleanup(connection.close)
        return connection

    def _wait_for(self, predicate, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail("relay state did not reach the expected condition in time")

    def _room(self):
        return self.relay.rooms[self.host.room_id]

    def _join(self, guest, secret, name="Ada"):
        self._wait_for(lambda: bool(self._room().invites))
        return self._send_join(guest, secret, name)

    def _send_join(self, guest, secret, name="Ada"):
        guest.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": name, "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        request = self.host.recv(timeout=5)
        self.assertIsNotNone(request)
        self.assertEqual(request["type"], "join.request")
        participant_id = request["from"]
        self.host.send("join.decided", {
            "participantId": participant_id, "decision": "approved",
            "role": "viewer"})
        return participant_id

    def test_full_guest_flow_enforcement_and_room_end(self):
        secret = new_secret()
        url = self.host.register_invite(secret)
        self.assertTrue(url.endswith(f"#i={secret}"))
        self.assertTrue(url.startswith("http://127.0.0.1:"))

        # A wrong invite secret is refused by the relay before the host sees it.
        intruder = self._guest()
        intruder.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Mallory", "publicKeyFingerprint": FP,
             "inviteSecret": "wrong"}))
        refusal = intruder.recv_message(timeout=5)
        self.assertEqual(refusal["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))

        # Approval binds the guest as Viewer.
        guest = self._guest()
        participant_id = self._join(guest, secret)
        decided = guest.recv_message(timeout=5)
        self.assertEqual(decided["type"], "join.decided")
        self.assertEqual(decided["payload"]["role"], "viewer")

        # Viewer chat reaches the host, stamped with the relay sequence.
        guest.send_message(make_message(
            "chat.post", self.host.room_id, participant_id, {"text": "hello room"}))
        chat = self.host.recv(timeout=5)
        self.assertEqual(chat["type"], "chat.post")
        self.assertEqual(chat["payload"]["text"], "hello room")
        self.assertEqual(chat["from"], participant_id)
        self.assertIsInstance(chat["seq"], int)

        # A viewer cannot publish lessons: relay errors and forwards nothing.
        guest.send_message(make_message(
            "lesson.snapshot", self.host.room_id, participant_id,
            {"text": "forged lesson"}))
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))

        # Oversize traffic is dropped with an error, connection stays up.
        oversize = {"v": 1, "type": "chat.post", "room": self.host.room_id,
                    "from": participant_id, "ts": 1,
                    "payload": {"text": "x" * (70 * 1024)}}
        guest.send_message(oversize)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")

        # Host-published lesson focus reaches the viewer.
        self.host.send("lesson.focus", {
            "releaseId": "2026.12.1", "manifestSha256": "ab" * 32,
            "course": "SEF1", "module": 1, "lesson": 1})
        focus = guest.recv_message(timeout=5)
        self.assertEqual(focus["type"], "lesson.focus")
        self.assertEqual(focus["payload"]["lesson"], 1)

        # Removal closes the guest connection; later host messages stop there.
        self.host.send("participant.remove", {"participantId": participant_id})
        with self.assertRaises(ConnectionClosed):
            guest.recv_message(timeout=5)
        guest.close()

        # Ending the room removes relay state entirely.
        self.host.end()
        deadline = time.time() + 5
        while self.relay.rooms and time.time() < deadline:
            time.sleep(0.05)
        self.assertEqual(self.relay.rooms, {})

    def test_revoked_invite_admits_no_one(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        self.host.send("invite.revoke", {"digest": sha256_digest(secret)})
        self._wait_for(lambda: not self._room().invites)
        guest = self._guest()
        guest.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Late", "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_revocation_cuts_admitted_guest(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        participant_id = self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")

        self.host.send("invite.revoke", {"digest": sha256_digest(secret)})
        self._wait_for(lambda: not self._room().invites)
        guest.send_message(make_message(
            "chat.post", self.host.room_id, participant_id,
            {"text": "after revoke"}))

        seen = []
        try:
            for _ in range(3):
                message = guest.recv_message(timeout=5)
                if message is not None:
                    seen.append(message["type"])
        except ConnectionClosed:
            pass
        self.assertIn("error", seen)
        self._wait_for(lambda: participant_id not in self._room().participants)
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_host_takeover_rejected_and_legit_rebind_accepted(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")
        real_credential = self.host._credential

        # Host disconnects without ending the room (reconnect-grace case).
        self.host.close()
        self._wait_for(lambda: self._room().host is None)

        attacker = self._guest()
        attacker.send_message(make_message(
            "room.create", self.host.room_id, "mallory",
            {"credential": "wrong-credential", "participantLimit": 12}))
        refusal = attacker.recv_message(timeout=5)
        self.assertEqual(refusal["type"], "error")
        self.assertIsNone(self._room().host)

        # The real credential rebinds the room; publishing works again.
        legit = RelayConnection.connect(
            room_endpoint(self.relay.url, self.host.room_id))
        self.addCleanup(legit.close)
        legit.send_message(make_message(
            "room.create", self.host.room_id, "host",
            {"credential": real_credential, "participantLimit": 12}))
        created = legit.recv_message(timeout=5)
        self.assertEqual(created["type"], "room.created")
        legit.send_message(make_message(
            "lesson.focus", self.host.room_id, "host",
            {"releaseId": "2026.12.1", "manifestSha256": "ab" * 32,
             "course": "SEF1", "module": 1, "lesson": 2}))
        focus = guest.recv_message(timeout=5)
        self.assertEqual(focus["type"], "lesson.focus")
        legit.close()

    def test_guest_cannot_claim_role_or_wrong_room(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        participant_id = self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")

        guest.send_message(make_message(
            "presence", self.host.room_id, participant_id,
            {"displayName": "Ada", "role": "host", "participantId": "host",
             "following": True}))
        presence = self.host.recv(timeout=5)
        self.assertEqual(presence["type"], "presence")
        self.assertEqual(presence["payload"]["role"], "viewer")
        self.assertEqual(presence["payload"]["participantId"], participant_id)
        self.assertEqual(presence["from"], participant_id)

        guest.send_message(make_message(
            "chat.post", "some-other-room", participant_id, {"text": "x"}))
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_expired_invite_admits_no_one(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        self._room().invites[sha256_digest(secret)] = 1  # expired in 1970
        guest = self._guest()
        guest.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Late", "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_join_request_validation(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        bad_payloads = (
            {"displayName": "", "publicKeyFingerprint": FP},
            {"displayName": "x" * 41, "publicKeyFingerprint": FP},
            {"displayName": "Ada", "publicKeyFingerprint": ""},
            {"displayName": "Ada", "publicKeyFingerprint": "has space"},
            {"displayName": "Ada", "publicKeyFingerprint": "g" * 64},
            {"displayName": "Ada", "publicKeyFingerprint": "ab" * 31},
        )
        for payload in bad_payloads:
            guest = self._guest()
            guest.send_message(make_message(
                "join.request", self.host.room_id, "pending",
                {**payload, "inviteSecret": secret}))
            refusal = guest.recv_message(timeout=5)
            self.assertEqual(refusal["type"], "error", payload)
            self.assertIsNone(self.host.recv(timeout=0.2))

    def test_duplicate_join_request_on_one_connection_refused(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")
        guest.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Ada Again", "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        refusal = guest.recv_message(timeout=5)
        self.assertEqual(refusal["type"], "error")
        self.assertIn("already", refusal["payload"]["message"])
        self.assertIsNone(self.host.recv(timeout=0.5))
        self.assertEqual(len(self._room().pending), 0)

    def test_join_attempt_rate_limit_closes_connection(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        messages = []
        for _ in range(6):
            guest.send_message(make_message(
                "join.request", self.host.room_id, "pending",
                {"displayName": "Mallory", "publicKeyFingerprint": FP,
                 "inviteSecret": "wrong"}))
            messages.append(guest.recv_message(timeout=5)["payload"]["message"])
        self.assertEqual(messages[:5], ["invitation invalid or expired"] * 5)
        self.assertEqual(messages[5], "too many join attempts")
        with self.assertRaises(ConnectionClosed):
            guest.recv_message(timeout=5)

    def test_role_set_notifies_and_binds_next_messages(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        participant_id = self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")

        self.host.set_role(participant_id, "collaborator")
        notice = guest.recv_message(timeout=5)
        self.assertEqual(notice["type"], "role.set")
        self.assertEqual(notice["payload"]["role"], "collaborator")

        guest.send_message(make_message(
            "presence", self.host.room_id, participant_id,
            {"displayName": "Ada", "following": True}))
        presence = self.host.recv(timeout=5)
        self.assertEqual(presence["payload"]["role"], "collaborator")

        # Downgrade binds immediately: presence (constructed from bound
        # state) and host-only rejection both reflect Viewer again.
        self.host.set_role(participant_id, "viewer")
        self.assertEqual(guest.recv_message(timeout=5)["payload"]["role"], "viewer")
        time.sleep(1.1)  # relay presence rate limit: one per second
        guest.send_message(make_message(
            "presence", self.host.room_id, participant_id,
            {"displayName": "Ada", "following": True}))
        presence = self.host.recv(timeout=5)
        self.assertEqual(presence["payload"]["role"], "viewer")
        guest.send_message(make_message(
            "lesson.snapshot", self.host.room_id, participant_id,
            {"text": "forged"}))
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")

    def test_revoked_while_pending_cannot_be_approved(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        guest.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Pending", "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        request = self.host.recv(timeout=5)
        self.assertEqual(request["type"], "join.request")
        participant_id = request["from"]
        self.assertEqual(request["payload"]["inviteDigest"],
                         sha256_digest(secret))

        # Revoke, then host tries to approve anyway: relay rechecks and
        # rejects; the guest is closed, never admitted (WSC-004).
        self.host.send("invite.revoke", {"digest": sha256_digest(secret)})
        self._wait_for(lambda: not self._room().invites)
        self.host.send("join.decided", {
            "participantId": participant_id, "decision": "approved",
            "role": "viewer"})
        decided = guest.recv_message(timeout=5)
        self.assertEqual(decided["type"], "join.decided")
        self.assertEqual(decided["payload"]["decision"], "rejected")
        self._wait_for(lambda: participant_id not in self._room().pending)
        self.assertNotIn(participant_id, self._room().participants)
        with self.assertRaises(ConnectionClosed):
            guest.recv_message(timeout=5)

    def test_pending_guest_cut_when_invite_revoked(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        guest.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Pending", "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        request = self.host.recv(timeout=5)
        participant_id = request["from"]
        self.host.send("invite.revoke", {"digest": sha256_digest(secret)})
        self._wait_for(lambda: not self._room().invites)
        guest.send_message(make_message(
            "chat.post", self.host.room_id, participant_id, {"text": "hi"}))
        refusal = guest.recv_message(timeout=5)
        self.assertEqual(refusal["type"], "error")
        self.assertIn("revoked", refusal["payload"]["message"])
        self._wait_for(lambda: participant_id not in self._room().pending)

    def test_join_rate_limit_survives_reconnect_from_same_ip(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        messages = []
        for _ in range(11):
            guest = self._guest()
            guest.send_message(make_message(
                "join.request", self.host.room_id, "pending",
                {"displayName": "Mallory", "publicKeyFingerprint": FP,
                 "inviteSecret": "wrong"}))
            messages.append(guest.recv_message(timeout=5)["payload"]["message"])
            guest.close()
        self.assertEqual(messages[:10], ["invitation invalid or expired"] * 10)
        self.assertEqual(messages[10], "too many join attempts")
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_two_guests_exchange_presence_and_chat_with_host(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        ada = self._guest()
        ada_id = self._join(ada, secret, name="Ada")
        self.assertEqual(ada.recv_message(timeout=5)["type"], "join.decided")
        bo = self._guest()
        bo_id = self._join(bo, secret, name="Bo")
        self.assertEqual(bo.recv_message(timeout=5)["type"], "join.decided")

        # Presence is constructed from bound state at the relay: Bo sees
        # Ada's real role (viewer) and following flag, not her claims.
        ada.send_message(make_message(
            "presence", self.host.room_id, ada_id,
            {"displayName": "Ada", "role": "host", "participantId": "host",
             "following": False}))
        for peer in (self.host, bo):
            seen = peer.recv(timeout=5) if peer is self.host else peer.recv_message(timeout=5)
            self.assertEqual(seen["type"], "presence")
            self.assertEqual(seen["payload"]["participantId"], ada_id)
            self.assertEqual(seen["payload"]["role"], "viewer")
            self.assertIs(seen["payload"]["following"], False)
            self.assertEqual(seen["payload"]["displayName"], "Ada")

        # Guest chat reaches the host and the other guest, stamped in order.
        ada.send_message(make_message(
            "chat.post", self.host.room_id, ada_id, {"text": "hi Bo"}))
        for peer in (self.host, bo):
            seen = peer.recv(timeout=5) if peer is self.host else peer.recv_message(timeout=5)
            self.assertEqual(seen["type"], "chat.post")
            self.assertEqual(seen["payload"]["text"], "hi Bo")
            self.assertEqual(seen["from"], ada_id)

        # Host chat reaches both guests (relay excludes the host sender).
        self.host.send("chat.post", {"text": "welcome both"})
        for peer in (ada, bo):
            seen = peer.recv_message(timeout=5)
            self.assertEqual(seen["type"], "chat.post")
            self.assertEqual(seen["from"], "host")
            self.assertEqual(seen["payload"]["text"], "welcome both")
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_pending_guest_cannot_chat(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        pending = self._guest()
        pending.send_message(make_message(
            "join.request", self.host.room_id, "pending",
            {"displayName": "Waiting", "publicKeyFingerprint": FP,
             "inviteSecret": secret}))
        request = self.host.recv(timeout=5)
        self.assertEqual(request["type"], "join.request")
        pending.send_message(make_message(
            "chat.post", self.host.room_id, request["from"], {"text": "let me in"}))
        refusal = pending.recv_message(timeout=5)
        self.assertEqual(refusal["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))

    def test_late_joiner_receives_presence_replay(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        ada = self._guest()
        ada_id = self._join(ada, secret, name="Ada")
        self.assertEqual(ada.recv_message(timeout=5)["type"], "join.decided")
        ada.send_message(make_message(
            "presence", self.host.room_id, ada_id,
            {"displayName": "Ada", "following": False}))
        self.assertEqual(self.host.recv(timeout=5)["type"], "presence")
        # Host presence is stored too, so Bo learns both without re-sends.
        self.host.send("presence", {"displayName": "Host", "following": True})
        bo = self._guest()
        bo_id = self._join(bo, secret, name="Bo")
        self.assertEqual(bo.recv_message(timeout=5)["type"], "join.decided")
        replayed = {}
        for _ in range(2):
            seen = bo.recv_message(timeout=5)
            self.assertEqual(seen["type"], "presence")
            replayed[seen["from"]] = seen["payload"]
        self.assertEqual(set(replayed), {ada_id, "host"})
        self.assertIs(replayed[ada_id]["following"], False)
        self.assertEqual(replayed[ada_id]["displayName"], "Ada")
        self.assertNotIn(bo_id, replayed)

    def _recv_types(self, conn, count, timeout=5):
        seen = []
        deadline = time.time() + timeout
        while len(seen) < count and time.time() < deadline:
            message = conn.recv_message(
                timeout=max(0.05, deadline - time.time()))
            if message is not None:
                seen.append(message)
        return seen

    def test_lesson_following_and_late_joiner_replay(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest1 = self._guest()
        self._join(guest1, secret)
        self.assertEqual(guest1.recv_message(timeout=5)["type"], "join.decided")
        focus_a = _lesson_focus()
        snap_a = _lesson_snapshot(focus_a, "Alpha")
        focus_b = _lesson_focus(course="AI1", module=2, lesson=3)
        snap_b = _lesson_snapshot(focus_b, "Beta", resources=[{
            "title": "Ref", "locator": "Ch 1",
            "url": "https://example.invalid/r", "access": "free"}])
        self.host.send("lesson.focus", focus_a)
        self.host.send("lesson.snapshot", snap_a)
        self.host.send("lesson.focus", focus_b)
        self.host.send("lesson.snapshot", snap_b)
        got = self._recv_types(guest1, 4)
        self.assertEqual([m["type"] for m in got],
                         ["lesson.focus", "lesson.snapshot",
                          "lesson.focus", "lesson.snapshot"])
        self.assertEqual(got[1]["payload"]["title"], "Alpha")
        self.assertEqual(got[3]["payload"]["course"], "AI1")
        # A late joiner receives the current focus plus every stored
        # snapshot without the host re-sending (WSC-009).
        guest2 = self._guest()
        self._join(guest2, secret)
        self.assertEqual(guest2.recv_message(timeout=5)["type"], "join.decided")
        replay = self._recv_types(guest2, 3)
        self.assertEqual([m["type"] for m in replay],
                         ["lesson.focus", "lesson.snapshot", "lesson.snapshot"])
        self.assertEqual(replay[0]["payload"]["course"], "AI1")
        self.assertEqual(replay[0]["payload"]["lesson"], 3)
        self.assertEqual({m["payload"]["title"] for m in replay[1:]},
                         {"Alpha", "Beta"})
        beta = [m for m in replay[1:] if m["payload"]["title"] == "Beta"][0]
        self.assertEqual(beta["payload"]["resources"], [{
            "title": "Ref", "locator": "Ch 1",
            "url": "https://example.invalid/r", "access": "free"}])

    def test_guest_cannot_publish_lessons(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        participant_id = self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")
        guest.send_message(make_message(
            "lesson.focus", self.host.room_id, participant_id,
            _lesson_focus()))
        self.assertEqual(guest.recv_message(timeout=5)["type"], "error")
        self.assertIsNone(self.host.recv(timeout=0.5))
        # Nothing was stored for late joiners either.
        guest2 = self._guest()
        self._join(guest2, secret)
        self.assertEqual(guest2.recv_message(timeout=5)["type"], "join.decided")
        self.assertIsNone(guest2.recv_message(timeout=0.5))

    def test_invalid_lesson_payloads_rejected_and_reconstructed(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")
        # Focus without the manifest binding is refused, not forwarded.
        self.host.send("lesson.focus", {
            "releaseId": "2026.12.1", "course": "SEF1", "module": 1, "lesson": 1})
        self.assertEqual(self.host.recv(timeout=5)["type"], "error")
        self.assertIsNone(guest.recv_message(timeout=0.5))
        # A snapshot whose blocks are not structured blocks is refused.
        bad = _lesson_snapshot(_lesson_focus(), "Alpha")
        bad["blocks"] = "not-blocks"
        self.host.send("lesson.snapshot", bad)
        self.assertEqual(self.host.recv(timeout=5)["type"], "error")
        self.assertIsNone(guest.recv_message(timeout=0.5))
        # A snapshot carrying a non-https resource URL is refused.
        bad = _lesson_snapshot(_lesson_focus(), "Alpha", resources=[{
            "title": "X", "locator": "L",
            "url": "http://insecure.invalid/", "access": "free"}])
        self.host.send("lesson.snapshot", bad)
        self.assertEqual(self.host.recv(timeout=5)["type"], "error")
        self.assertIsNone(guest.recv_message(timeout=0.5))
        # Valid messages are reconstructed field by field: extras drop.
        focus = _lesson_focus()
        self.host.send("lesson.focus", {**focus, "role": "claimed-host"})
        seen_focus = guest.recv_message(timeout=5)
        self.assertEqual(seen_focus["payload"], focus)
        snapshot = _lesson_snapshot(focus, "Alpha")
        snapshot["blocks"] = [
            {"kind": "paragraph", "text": "hi", "html": "<b>x</b>"}]
        snapshot["courseSha256"] = "cd" * 32  # not a wire field: dropped
        self.host.send("lesson.snapshot", snapshot)
        seen_snapshot = guest.recv_message(timeout=5)
        self.assertEqual(seen_snapshot["payload"]["blocks"],
                         [{"kind": "paragraph", "text": "hi"}])
        self.assertNotIn("html", seen_snapshot["payload"]["blocks"][0])
        self.assertNotIn("courseSha256", seen_snapshot["payload"])

    def test_removal_and_disconnect_broadcast_to_peers(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        ada = self._guest()
        ada_id = self._join(ada, secret, name="Ada")
        self.assertEqual(ada.recv_message(timeout=5)["type"], "join.decided")
        bo = self._guest()
        bo_id = self._join(bo, secret, name="Bo")
        self.assertEqual(bo.recv_message(timeout=5)["type"], "join.decided")

        # Host removal notifies the remaining guests so presence evicts Bo.
        self.host.send("participant.remove", {"participantId": bo_id})
        seen = ada.recv_message(timeout=5)
        self.assertEqual(seen["type"], "participant.remove")
        self.assertEqual(seen["payload"]["participantId"], bo_id)
        bo.close()

        # A plain disconnect broadcasts the same leave signal.
        cy = self._guest()
        cy_id = self._join(cy, secret, name="Cy")
        self.assertEqual(cy.recv_message(timeout=5)["type"], "join.decided")
        cy.close()
        seen = ada.recv_message(timeout=5)
        self.assertEqual(seen["type"], "participant.remove")
        self.assertEqual(seen["payload"]["participantId"], cy_id)
        self._wait_for(lambda: cy_id not in self._room().presence_state)

    def test_astral_chat_counts_code_points(self):
        secret = new_secret()
        self.host.register_invite(secret)
        self._wait_for(lambda: bool(self._room().invites))
        guest = self._guest()
        participant_id = self._join(guest, secret)
        self.assertEqual(guest.recv_message(timeout=5)["type"], "join.decided")
        # 4000 astral characters: 4000 code points (at the cap) but 8000
        # UTF-16 units — counted the same on host, relay and guest.
        guest.send_message(make_message(
            "chat.post", self.host.room_id, participant_id,
            {"text": "\U0001f600" * 4000}))
        chat = self.host.recv(timeout=5)
        self.assertEqual(chat["type"], "chat.post")
        self.assertEqual(len(chat["payload"]["text"]), 4000)

    def test_unjoined_and_unknown_messages_error_without_disconnect(self):
        guest = self._guest()
        guest.send_message({"v": 1, "type": "bogus.type", "room": self.host.room_id,
                            "from": "x", "ts": 1, "payload": {}})
        reply = guest.recv_message(timeout=5)
        self.assertEqual(reply["type"], "error")


if __name__ == "__main__":
    unittest.main()
