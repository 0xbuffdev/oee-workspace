"""Independent minimal relay for WS-I26 protocol tests.

Implements the Specification 0007 room behavior with the standard library
only, written against the spec text alone. It shares no code with the host
adapter or the reference (Cloudflare) relay, which is the point: interop
with this relay proves the protocol is vendor-neutral (WSC-007, WS-I26).
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import socketserver
import threading
import time
from urllib.parse import unquote, urlsplit

MAX_MESSAGE_BYTES = 64 * 1024
MAX_SNAPSHOT_BYTES = 256 * 1024
MAX_FRAME_BYTES = 1 << 20
MAX_LESSONS = 32
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _lesson_identity(payload):
    """Validated lesson.focus identity (WSC-009), reconstructed field by field."""
    if not isinstance(payload, dict):
        return None
    release_id = payload.get("releaseId")
    digest = payload.get("manifestSha256")
    course = payload.get("course")
    module = payload.get("module")
    lesson = payload.get("lesson")
    if not isinstance(release_id, str) or not release_id or len(release_id) > 64:
        return None
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest, re.IGNORECASE):
        return None
    if not isinstance(course, str) or not course or len(course) > 32:
        return None
    if type(module) is not int or not 1 <= module <= 10000:
        return None
    if type(lesson) is not int or not 1 <= lesson <= 10000:
        return None
    return {"releaseId": release_id, "manifestSha256": digest.lower(),
            "course": course, "module": module, "lesson": lesson}


def _clean_block(block):
    if not isinstance(block, dict):
        return None
    kind = block.get("kind")
    if kind == "heading":
        level = block.get("level")
        text = block.get("text")
        if type(level) is not int or not 1 <= level <= 6:
            return None
        if not isinstance(text, str) or len(text) > 1000:
            return None
        return {"kind": "heading", "level": level, "text": text}
    if kind in ("paragraph", "code"):
        text = block.get("text")
        if not isinstance(text, str) or len(text) > 32000:
            return None
        return {"kind": kind, "text": text}
    if kind == "list":
        items = block.get("items")
        if not isinstance(items, list) or len(items) > 128:
            return None
        if not all(isinstance(item, str) and len(item) <= 2000 for item in items):
            return None
        return {"kind": "list", "items": list(items)}
    return None


def _clean_resources(resources):
    """Reviewed resource metadata (WSC-002/WSC-009), rebuilt field by field."""
    if resources is None:
        return []
    if not isinstance(resources, list) or len(resources) > 16:
        return None
    cleaned = []
    for entry in resources:
        if not isinstance(entry, dict):
            return None
        title = entry.get("title")
        locator = entry.get("locator")
        url = entry.get("url")
        access = entry.get("access")
        if not isinstance(title, str) or not title or len(title) > 500:
            return None
        if not isinstance(locator, str) or len(locator) > 500:
            return None
        if not isinstance(url, str) or len(url) > 1000:
            return None
        if url and not url.lower().startswith("https://"):
            return None
        if access not in ("free", "paid", "mixed"):
            return None
        cleaned.append({"title": title, "locator": locator,
                        "url": url, "access": access})
    return cleaned


def _lesson_snapshot(payload):
    identity = _lesson_identity(payload)
    if identity is None:
        return None
    title = payload.get("title")
    blocks = payload.get("blocks")
    if not isinstance(title, str) or len(title) > 1000:
        return None
    if not isinstance(blocks, list) or len(blocks) > 512:
        return None
    cleaned = [_clean_block(block) for block in blocks]
    if any(block is None for block in cleaned):
        return None
    resources = _clean_resources(payload.get("resources"))
    if resources is None:
        return None
    return {**identity, "title": title, "blocks": cleaned,
            "resources": resources}


def _lesson_key(identity) -> str:
    return "|".join(str(identity[field]) for field in
                    ("releaseId", "manifestSha256", "course", "module", "lesson"))

HOST_ONLY = {
    "room.create", "invite.register", "join.decided", "lesson.focus",
    "lesson.snapshot", "note.data", "file.offer", "file.chunk", "role.set",
    "participant.remove", "invite.revoke", "room.end",
}


def _size_limit(message_type):
    return MAX_SNAPSHOT_BYTES if message_type == "lesson.snapshot" else MAX_MESSAGE_BYTES


class _Connection:
    def __init__(self, sock, rfile, handler):
        self.sock = sock
        self.rfile = rfile
        self.handler = handler
        self.lock = threading.Lock()
        self.participant_id = None
        self.role = None  # "host" | "viewer" | "collaborator"
        self.room_id = None
        self.invite_digest = None  # invite this connection was admitted under
        self.chat_tokens = 5.0
        self.chat_at_ms = time.time() * 1000
        self.presence_at_ms = 0
        self.join_count = 0
        self.ip = "unknown"
        self.closed = False

    def send_frame(self, opcode, payload: bytes) -> None:
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(length)
        elif length < 65536:
            header.append(126)
            header.extend(length.to_bytes(2, "big"))
        else:
            header.append(127)
            header.extend(length.to_bytes(8, "big"))
        with self.lock:
            try:
                self.sock.sendall(bytes(header) + payload)
            except OSError:
                self.closed = True

    def send_message(self, message: dict) -> None:
        self.send_frame(0x1, json.dumps(message).encode("utf-8"))

    def reply_error(self, room_id, text):
        self.send_message({
            "v": 1, "type": "error", "room": room_id or "",
            "from": "relay", "ts": int(time.time() * 1000),
            "payload": {"message": text},
        })

    def read_frame(self):
        """Return (fin, opcode, payload) or None on close."""
        head = self.rfile.read(2)
        if len(head) < 2:
            return None
        fin = bool(head[0] & 0x80)
        opcode = head[0] & 0x0F
        masked = bool(head[1] & 0x80)
        length = head[1] & 0x7F
        if length == 126:
            length = int.from_bytes(self.rfile.read(2), "big")
        elif length == 127:
            length = int.from_bytes(self.rfile.read(8), "big")
        if length > MAX_FRAME_BYTES:
            return None
        mask = self.rfile.read(4) if masked else None
        payload = self.rfile.read(length) if length else b""
        if len(payload) < length:
            return None
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return fin, opcode, payload

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.send_frame(0x8, b"")
        except OSError:
            pass
        try:
            self.sock.shutdown(socketserver.socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


class _Room:
    def __init__(self, room_id):
        self.room_id = room_id
        self.seq = 0
        self.host = None
        self.credential_digest = None
        self.participant_limit = 12
        self.invites = {}       # digest -> expiresAt (ms)
        self.pending = {}       # participant_id -> _Connection
        self.participants = {}  # participant_id -> _Connection
        self.join_attempts = []  # timestamps (ms) of join.request attempts (room cap)
        self.join_by_ip = {}    # client IP -> join.request timestamps (per-IP cap)
        self.presence_state = {}  # participant_id -> last constructed presence payload
        self.lesson_focus = None  # last validated lesson.focus payload
        self.lesson_snapshots = {}  # lesson key -> last validated lesson.snapshot payload

    def stamped(self, message_type, room_id, sender_id, payload):
        """Fresh relay-stamped envelope; sender-supplied fields never pass."""
        self.seq += 1
        return {
            "v": 1, "type": message_type, "room": room_id, "from": sender_id,
            "ts": int(time.time() * 1000), "seq": self.seq, "payload": payload,
        }

    def broadcast(self, message_type, payload, sender_id, exclude=None):
        stamped = self.stamped(message_type, self.room_id, sender_id, payload)
        targets = [peer for peer in self.participants.values() if peer is not exclude]
        if self.host is not None and self.host is not exclude:
            targets.append(self.host)
        for conn in targets:
            conn.send_message(stamped)


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        relay = self.server.relay
        rfile = self.request.makefile("rb")
        conn = None
        try:
            path = self._handshake(rfile)
            if path is None:
                return
            room_id = unquote(path.rsplit("/", 1)[-1])
            conn = _Connection(self.request, rfile, self)
            conn.ip = self.client_address[0] if self.client_address else "unknown"
            with relay.lock:
                room = relay.rooms.get(room_id)
            fragments = bytearray()
            while True:
                frame = conn.read_frame()
                if frame is None:
                    break
                fin, opcode, payload = frame
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    conn.send_frame(0xA, payload)
                    continue
                if opcode == 0xA:
                    continue
                if opcode in (0x1, 0x2):
                    fragments = bytearray(payload)
                elif opcode == 0x0:
                    fragments.extend(payload)
                else:
                    conn.reply_error(room_id, "unsupported frame")
                    continue
                if fin:
                    self._dispatch(relay, conn, room_id, bytes(fragments))
                    fragments = bytearray()
                    if conn.closed:
                        break
            with relay.lock:
                room = relay.rooms.get(room_id)
                if room is not None:
                    if room.host is conn:
                        room.host = None
                    departed = conn.participant_id if conn.role != "host" else None
                    was_known = departed is not None and (
                        departed in room.participants or departed in room.pending)
                    for store in (room.pending, room.participants):
                        for pid, peer in list(store.items()):
                            if peer is conn:
                                del store[pid]
                    if departed:
                        room.presence_state.pop(departed, None)
                    if was_known:
                        room.broadcast("participant.remove",
                                       {"participantId": departed}, "relay",
                                       exclude=conn)
        finally:
            if conn is not None:
                conn.close()
            try:
                rfile.close()
            except OSError:
                pass

    def _handshake(self, rfile):
        request_line = rfile.readline(8192).decode("iso-8859-1", "ignore")
        headers = {}
        while True:
            line = rfile.readline(8192).decode("iso-8859-1", "ignore")
            if line in ("\r\n", "\n", ""):
                break
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        if "websocket" not in headers.get("upgrade", "").lower():
            return None
        key = headers.get("sec-websocket-key", "")
        accept = base64.b64encode(
            hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
        parts = request_line.split()
        path = parts[1] if len(parts) > 1 else "/"
        response = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n"
            "\r\n"
        )
        self.request.sendall(response.encode("ascii"))
        return urlsplit(path).path

    def _dispatch(self, relay, conn, room_id, raw: bytes):
        try:
            message = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            conn.reply_error(room_id, "malformed JSON")
            return
        if not isinstance(message, dict) or message.get("v") != 1:
            conn.reply_error(room_id, "unsupported message")
            return
        message_type = message.get("type", "")
        if len(raw) > _size_limit(message_type):
            conn.reply_error(room_id, "message exceeds size cap")
            return
        if message.get("room") != room_id:
            conn.reply_error(room_id, "room mismatch")
            return
        payload = message.get("payload") or {}
        with relay.lock:
            self._route(relay, conn, room_id, message_type, payload, message)

    def _route(self, relay, conn, room_id, message_type, payload, message):
        if message_type == "room.create":
            room = relay.rooms.get(room_id)
            if room is not None and room.host is not None:
                conn.reply_error(room_id, "room already has a host")
                return
            presented = str(payload.get("credential", ""))
            if room is not None and room.credential_digest:
                # Rebind after a host disconnect: prove possession of the
                # credential that registered the room (WSC-006/WSC-008).
                digest = hashlib.sha256(presented.encode()).hexdigest() if presented else ""
                if digest != room.credential_digest:
                    conn.reply_error(
                        room_id, "valid host credential required to reclaim this room")
                    return
            else:
                if room is None:
                    room = _Room(room_id)
                    relay.rooms[room_id] = room
                room.credential_digest = (
                    hashlib.sha256(presented.encode()).hexdigest() if presented
                    else str(payload.get("credentialDigest", "")))
            room.host = conn
            try:
                limit = int(payload.get("participantLimit", 12))
            except (TypeError, ValueError):
                limit = 12
            room.participant_limit = min(50, max(2, limit))
            conn.room_id = room_id
            conn.participant_id = "host"
            conn.role = "host"
            conn.send_message(room.stamped("room.created", room_id, "relay", {}))
            return

        room = relay.rooms.get(room_id)
        if room is None:
            conn.reply_error(room_id, "unknown room")
            return

        if message_type == "invite.register":
            if conn.role != "host":
                conn.reply_error(room_id, "host only")
                return
            digest = str(payload.get("digest", ""))
            try:
                expires = int(payload.get("expiresAt", 0))
            except (TypeError, ValueError):
                expires = 0
            now_ms = int(time.time() * 1000)
            if (not re.fullmatch(r"[0-9a-f]{64}", digest, re.IGNORECASE)
                    or expires <= now_ms or expires > now_ms + 7 * 86_400_000 + 60_000):
                conn.reply_error(room_id, "invalid invitation registration")
                return
            room.invites[digest.lower()] = expires
            return

        if message_type == "join.request":
            # Same join-attempt limits as the reference relay (WS-I27):
            # per-connection, per-IP (reconnect-proof), coarse room cap.
            now_ms = int(time.time() * 1000)
            room.join_attempts = [ts for ts in room.join_attempts if now_ms - ts < 60_000]
            ip_key = conn.ip or "unknown"
            ip_attempts = [ts for ts in room.join_by_ip.get(ip_key, [])
                           if now_ms - ts < 60_000]
            conn.join_count += 1
            if len(ip_attempts) >= 10 or len(room.join_attempts) >= 600 or conn.join_count > 5:
                room.join_attempts.append(now_ms)
                ip_attempts.append(now_ms)
                room.join_by_ip[ip_key] = ip_attempts
                conn.reply_error(room_id, "too many join attempts")
                conn.close()
                return
            room.join_attempts.append(now_ms)
            ip_attempts.append(now_ms)
            room.join_by_ip[ip_key] = ip_attempts
            if conn.participant_id is not None or conn.role is not None:
                conn.reply_error(room_id, "already requested or joined")
                return
            display_name = str(payload.get("displayName", "")).strip()
            if not display_name or len(display_name) > 40:
                conn.reply_error(room_id, "display name must be 1-40 characters")
                return
            fingerprint = str(payload.get("publicKeyFingerprint", ""))
            if not re.fullmatch(r"[0-9a-f]{64}", fingerprint, re.IGNORECASE):
                conn.reply_error(room_id, "valid key fingerprint required")
                return
            secret = payload.get("inviteSecret", "")
            digest = hashlib.sha256(str(secret).encode("utf-8")).hexdigest()
            expires = room.invites.get(digest)
            if expires is None or expires < now_ms:
                conn.reply_error(room_id, "invitation invalid or expired")
                return
            if room.host is None:
                conn.reply_error(room_id, "host is offline")
                return
            if len(room.participants) + len(room.pending) >= room.participant_limit:
                conn.reply_error(room_id, "room is full")
                return
            participant_id = "p-" + secrets.token_hex(4)
            conn.room_id = room_id
            conn.participant_id = participant_id
            conn.invite_digest = digest
            room.pending[participant_id] = conn
            room.host.send_message(room.stamped("join.request", room_id, participant_id, {
                "displayName": display_name,
                "publicKeyFingerprint": fingerprint,
                "inviteDigest": digest,
            }))
            return

        if message_type == "join.decided":
            if conn.role != "host":
                conn.reply_error(room_id, "host only")
                return
            target_id = payload.get("participantId", "")
            target = room.pending.get(target_id)
            if target is None:
                conn.reply_error(room_id, "unknown pending participant")
                return
            if payload.get("decision") == "approved":
                expires = room.invites.get(target.invite_digest or "")
                if expires is None or expires < int(time.time() * 1000):
                    room.pending.pop(target_id, None)
                    target.send_message(room.stamped(
                        "join.decided", room_id, "host", {"decision": "rejected"}))
                    conn.reply_error(room_id, "invitation revoked or expired")
                    target.participant_id = None
                    target.invite_digest = None
                    target.close()
                    return
            target = room.pending.pop(target_id, None)
            if payload.get("decision") != "approved":
                target.send_message(room.stamped(
                    "join.decided", room_id, "host", {"decision": "rejected"}))
                target.close()
                return
            role = payload.get("role", "viewer")
            if role not in ("viewer", "collaborator"):
                role = "viewer"
            target.role = role
            room.participants[target_id] = target
            target.send_message(room.stamped("join.decided", room_id, "host", {
                "decision": "approved", "role": role, "participantId": target_id}))
            # Late-joiner presence replay (WSC-010), session memory only.
            for stored in room.presence_state.values():
                if stored["participantId"] != target_id:
                    target.send_message(room.stamped(
                        "presence", room_id, stored["participantId"], dict(stored)))
            # Late-joiner lesson replay (WSC-009): focus, then snapshots.
            if room.lesson_focus is not None:
                target.send_message(room.stamped(
                    "lesson.focus", room_id, "host", dict(room.lesson_focus)))
            for stored_snapshot in room.lesson_snapshots.values():
                target.send_message(room.stamped(
                    "lesson.snapshot", room_id, "host", dict(stored_snapshot)))
            return

        # Revocation is re-checked on every message from a bound guest
        # (WSC-004) — pending guests included, before the role gate below.
        if conn.participant_id is not None and conn.role != "host":
            expires = room.invites.get(conn.invite_digest or "")
            if expires is None or expires < int(time.time() * 1000):
                conn.reply_error(room_id, "invitation revoked or expired")
                room.pending.pop(conn.participant_id, None)
                room.participants.pop(conn.participant_id, None)
                conn.participant_id = None
                conn.invite_digest = None
                conn.close()
                return

        # Everything below needs a bound participant or the host.
        if conn.role is None:
            conn.reply_error(room_id, "not joined")
            return

        if message_type in HOST_ONLY:
            if conn.role != "host":
                conn.reply_error(room_id, "host only")
                return
            if message_type == "participant.remove":
                target_id = payload.get("participantId", "")
                target = room.participants.pop(target_id, None)
                if target is not None:
                    room.presence_state.pop(target_id, None)
                    target.role = None
                    target.participant_id = None
                    target.invite_digest = None
                    room.broadcast("participant.remove",
                                   {"participantId": target_id}, "relay",
                                   exclude=conn)
                    target.close()
                return
            if message_type == "role.set":
                target_id = payload.get("participantId", "")
                target = room.participants.get(target_id)
                if target is not None and payload.get("role") in ("viewer", "collaborator"):
                    target.role = payload["role"]
                    target.send_message(room.stamped("role.set", room_id, "host", {
                        "participantId": target_id, "role": payload["role"]}))
                return
            if message_type == "invite.revoke":
                room.invites.pop(payload.get("digest", ""), None)
                return
            if message_type == "room.end":
                notice = room.stamped("room.end", room_id, "host", {})
                for peer in list(room.participants.values()):
                    peer.send_message(notice)
                    peer.close()
                for peer in list(room.pending.values()):
                    peer.close()
                relay.rooms.pop(room_id, None)
                conn.role = None
                return
            if message_type == "lesson.focus":
                identity = _lesson_identity(payload)
                if identity is None:
                    conn.reply_error(room_id, "invalid lesson focus")
                    return
                room.lesson_focus = identity
                room.broadcast(message_type, identity, "host", exclude=conn)
                return
            if message_type == "lesson.snapshot":
                snapshot = _lesson_snapshot(payload)
                if snapshot is None:
                    conn.reply_error(room_id, "invalid lesson snapshot")
                    return
                key = _lesson_key(snapshot)
                room.lesson_snapshots.pop(key, None)
                room.lesson_snapshots[key] = snapshot
                while len(room.lesson_snapshots) > MAX_LESSONS:
                    oldest = next(iter(room.lesson_snapshots))
                    evict = oldest
                    if (room.lesson_focus is not None
                            and oldest == _lesson_key(room.lesson_focus)):
                        for candidate in room.lesson_snapshots:
                            if candidate != oldest:
                                evict = candidate
                                break
                    room.lesson_snapshots.pop(evict, None)
                room.broadcast(message_type, snapshot, "host", exclude=conn)
                return
            room.broadcast(message_type, payload, "host", exclude=conn)
            return

        if message_type == "chat.post":
            text = payload.get("text", "")
            if not isinstance(text, str) or len(text) > 4000:
                conn.reply_error(room_id, "chat text is limited to 4000 characters")
                return
            now_ms = time.time() * 1000
            conn.chat_tokens = min(5.0, conn.chat_tokens + (now_ms - conn.chat_at_ms) / 2000)
            conn.chat_at_ms = now_ms
            if conn.chat_tokens < 1:
                conn.reply_error(room_id, "chat rate limit exceeded")
                return
            conn.chat_tokens -= 1
            room.broadcast("chat.post", {"text": text}, conn.participant_id, exclude=conn)
            return

        if message_type == "presence":
            now_ms = time.time() * 1000
            if now_ms - conn.presence_at_ms < 1000:
                return
            conn.presence_at_ms = now_ms
            # Constructed from bound state; guests cannot claim a role (WSC-007).
            presence_payload = {
                "participantId": conn.participant_id,
                "role": conn.role,
                "displayName": str(payload.get("displayName", ""))[:40],
                "following": payload.get("following") is not False,
            }
            room.presence_state[conn.participant_id] = presence_payload
            room.broadcast("presence", presence_payload,
                           conn.participant_id, exclude=conn)
            return

        if message_type == "ping":
            conn.send_message(room.stamped("pong", room_id, "relay", {}))
            return

        conn.reply_error(room_id, f"unknown type {message_type!r}")


class MinimalRelay:
    """Threaded test relay on an ephemeral loopback port."""

    def __init__(self):
        self.rooms = {}
        self.lock = threading.Lock()
        self._server = socketserver.ThreadingTCPServer(
            ("127.0.0.1", 0), _Handler, bind_and_activate=True)
        self._server.daemon_threads = True
        self._server.handle_error = lambda *args: None  # teardown races are expected
        self._server.relay = self
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"ws://127.0.0.1:{self.port}"

    def start(self) -> "MinimalRelay":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
