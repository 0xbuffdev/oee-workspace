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
import secrets
import socketserver
import threading
import time
from urllib.parse import unquote, urlsplit

MAX_MESSAGE_BYTES = 64 * 1024
MAX_SNAPSHOT_BYTES = 256 * 1024
MAX_FRAME_BYTES = 1 << 20
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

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

    def stamp(self, message, sender_id):
        self.seq += 1
        message["from"] = sender_id
        message["seq"] = self.seq
        return message

    def broadcast(self, message, sender_id, exclude=None):
        stamped = self.stamp(message, sender_id)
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
                    for store in (room.pending, room.participants):
                        for pid, peer in list(store.items()):
                            if peer is conn:
                                del store[pid]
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
        payload = message.get("payload") or {}
        with relay.lock:
            self._route(relay, conn, room_id, message_type, payload, message)

    def _route(self, relay, conn, room_id, message_type, payload, message):
        if message_type == "room.create":
            room = relay.rooms.get(room_id)
            if room is not None and room.host is not None:
                conn.reply_error(room_id, "room already has a host")
                return
            if room is None:
                room = _Room(room_id)
                relay.rooms[room_id] = room
            room.host = conn
            room.credential_digest = payload.get("credentialDigest", "")
            room.participant_limit = int(payload.get("participantLimit", 12))
            conn.room_id = room_id
            conn.participant_id = "host"
            conn.role = "host"
            conn.send_message(self._stamped(room, {
                "v": 1, "type": "room.created", "room": room_id,
                "from": "relay", "ts": int(time.time() * 1000), "payload": {},
            }, "relay"))
            return

        room = relay.rooms.get(room_id)
        if room is None:
            conn.reply_error(room_id, "unknown room")
            return

        if message_type == "invite.register":
            if conn.role != "host":
                conn.reply_error(room_id, "host only")
                return
            room.invites[payload.get("digest", "")] = int(payload.get("expiresAt", 0))
            return

        if message_type == "join.request":
            secret = payload.get("inviteSecret", "")
            digest = hashlib.sha256(secret.encode("utf-8")).hexdigest()
            expires = room.invites.get(digest)
            if expires is None or expires < int(time.time() * 1000):
                conn.reply_error(room_id, "invitation invalid or expired")
                return
            if len(room.participants) + len(room.pending) >= room.participant_limit:
                conn.reply_error(room_id, "room is full")
                return
            participant_id = "p-" + secrets.token_hex(4)
            conn.room_id = room_id
            conn.participant_id = participant_id
            room.pending[participant_id] = conn
            if room.host is None:
                conn.reply_error(room_id, "host is offline")
                return
            forwarded = dict(message)
            forwarded["payload"] = {
                "displayName": str(payload.get("displayName", ""))[:40],
                "publicKeyFingerprint": str(payload.get("publicKeyFingerprint", ""))[:128],
            }
            room.host.send_message(self._stamped(room, forwarded, participant_id))
            return

        if message_type == "join.decided":
            if conn.role != "host":
                conn.reply_error(room_id, "host only")
                return
            target_id = payload.get("participantId", "")
            target = room.pending.pop(target_id, None)
            if target is None:
                conn.reply_error(room_id, "unknown pending participant")
                return
            if payload.get("decision") != "approved":
                target.send_message(self._stamped(room, {
                    "v": 1, "type": "join.decided", "room": room_id,
                    "from": "host", "ts": int(time.time() * 1000),
                    "payload": {"decision": "rejected"},
                }, "host"))
                target.close()
                return
            role = payload.get("role", "viewer")
            if role not in ("viewer", "collaborator"):
                role = "viewer"
            target.role = role
            room.participants[target_id] = target
            target.send_message(self._stamped(room, {
                "v": 1, "type": "join.decided", "room": room_id,
                "from": "host", "ts": int(time.time() * 1000),
                "payload": {"decision": "approved", "role": role,
                            "participantId": target_id},
            }, "host"))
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
                target = room.participants.pop(payload.get("participantId", ""), None)
                if target is not None:
                    target.role = None
                    target.close()
                return
            if message_type == "role.set":
                target = room.participants.get(payload.get("participantId", ""))
                if target is not None and payload.get("role") in ("viewer", "collaborator"):
                    target.role = payload["role"]
                return
            if message_type == "invite.revoke":
                room.invites.pop(payload.get("digest", ""), None)
                return
            if message_type == "room.end":
                notice = self._stamped(room, {
                    "v": 1, "type": "room.end", "room": room_id,
                    "from": "host", "ts": int(time.time() * 1000), "payload": {},
                }, "host")
                for peer in list(room.participants.values()):
                    peer.send_message(notice)
                    peer.close()
                for peer in list(room.pending.values()):
                    peer.close()
                relay.rooms.pop(room_id, None)
                conn.role = None
                return
            room.broadcast(dict(message), "host", exclude=conn)
            return

        if message_type in ("chat.post", "presence"):
            room.broadcast(dict(message), conn.participant_id, exclude=conn)
            return

        conn.reply_error(room_id, f"unknown type {message_type!r}")

    @staticmethod
    def _stamped(room, message, sender_id):
        room.seq += 1
        message["from"] = sender_id
        message["seq"] = room.seq
        return message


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
