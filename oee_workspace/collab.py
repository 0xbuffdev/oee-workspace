"""Host-side collaboration adapter (WS-I26, Specification 0007).

Outbound-only WebSocket client for an invite-only study room. Guests never
reach the local loopback server: this module talks only to the configured
relay, and the local session credential is never reused here (WSC-008).

Standard library only. The installed runtime pins cryptography wheels but no
WebSocket library, so the RFC 6455 client below is implemented directly over
a socket (TLS via ssl for wss:// endpoints). Two setup message types
concretize registration steps that Specification 0007 describes without
naming wire types: ``room.create`` (WSC-003 host credential registration)
and ``invite.register`` (WSC-004 digest registration).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
from urllib.parse import quote, urlsplit, urlunsplit

PROTOCOL_VERSION = 1
RELAY_ENV_VAR = "OEE_COLLAB_RELAY_URL"

# Intended reference relay (existing 0xbuff.com Cloudflare account). Not yet
# deployed: see relay/README.md. Learners must not be directed to it until
# the WS-I26 deployment record is complete.
DEFAULT_RELAY_URL = "wss://workspace.0xbuff.com"

MAX_MESSAGE_BYTES = 64 * 1024
MAX_SNAPSHOT_BYTES = 256 * 1024
MAX_CHAT_CHARS = 4_000
MAX_FRAME_BYTES = 1024 * 1024

DEFAULT_PARTICIPANTS = 12
MIN_PARTICIPANTS = 2
MAX_PARTICIPANTS = 50
DEFAULT_INVITE_HOURS = 24
MIN_INVITE_HOURS = 1
MAX_INVITE_HOURS = 7 * 24

MAX_DISPLAY_NAME_CHARS = 40
MAX_FINGERPRINT_CHARS = 128
# In-memory chat retained only for the live panel (WSC-010): bounded, never
# written to disk or logs, and discarded when the room ends.
MAX_CHAT_MESSAGES = 200
# Lesson following (WS-I29): committed topic views settle briefly before
# the room is told, coalescing rapid glances into the settled current
# lesson. Prefetch renders are never recorded (see transport), so this
# delay only governs committed views.
LESSON_PUBLISH_DELAY_SECONDS = 0.8
HOST_DISPLAY_NAME = "Host"
GUEST_ROLE_ORDER = ("viewer", "collaborator")
GUEST_ROLES = frozenset(GUEST_ROLE_ORDER)
_PARTICIPANT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_DIGEST_RE = re.compile(r"[0-9a-fA-F]{64}\Z")

# Message types required by Specification 0007 (WSC-007), plus the two setup
# types named in this module's docstring.
MESSAGE_TYPES = frozenset({
    "room.create", "room.created", "invite.register",
    "join.request", "join.decided", "presence", "chat.post",
    "lesson.focus", "lesson.snapshot", "note.data",
    "file.offer", "file.chunk", "role.set", "participant.remove",
    "invite.revoke", "room.end", "ping", "pong", "error",
})

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class CollabError(Exception):
    """A collaboration configuration, protocol or transport failure."""


class ConnectionClosed(CollabError):
    """The relay closed the connection (room ended or transport drop)."""


def _now_ms() -> int:
    return int(time.time() * 1000)


def resolve_relay_url(explicit: str | None = None) -> str:
    """Return the relay base URL per WSC-001.

    Precedence: explicit argument, then OEE_COLLAB_RELAY_URL, then the
    reference relay default. Remote URLs must use wss://; ws:// is accepted
    only for loopback development relays.
    """
    raw = explicit or os.environ.get(RELAY_ENV_VAR) or DEFAULT_RELAY_URL
    parts = urlsplit(raw)
    if parts.scheme not in ("wss", "ws"):
        raise CollabError(f"relay URL must use wss:// (got {parts.scheme or 'no scheme'}://)")
    if not parts.hostname:
        raise CollabError("relay URL must name a host")
    if parts.username or parts.password:
        raise CollabError("relay URL must not embed credentials")
    if parts.fragment or parts.query:
        raise CollabError("relay URL must not carry a query or fragment")
    if parts.scheme == "ws" and parts.hostname.lower() not in _LOCAL_HOSTS:
        raise CollabError(
            "remote relay URLs must use wss://; ws:// is only allowed for "
            "127.0.0.1/localhost development relays")
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def room_endpoint(base: str, room_id: str) -> str:
    """WebSocket URL a participant connects to for one room."""
    return f"{base}/rooms/{quote(room_id, safe='')}"


def invite_url(base: str, room_id: str, secret: str) -> str:
    """Guest invitation URL (WSC-004): the secret travels in the fragment."""
    parts = urlsplit(base)
    scheme = "https" if parts.scheme == "wss" else "http"
    origin = urlunsplit((scheme, parts.netloc, parts.path.rstrip("/"), "", ""))
    return f"{origin}/join/{quote(room_id, safe='')}#i={quote(secret, safe='')}"


def new_room_id() -> str:
    """Fresh room identifier with 128 bits of entropy (WSC-003)."""
    return secrets.token_urlsafe(16)


def new_secret() -> str:
    """Invite secret with 128 bits of entropy (WSC-004)."""
    return secrets.token_urlsafe(16)


def new_host_credential() -> str:
    """Room credential with 256 bits of entropy (WSC-008)."""
    return secrets.token_urlsafe(32)


def sha256_digest(value: str) -> str:
    """Only digests of secrets are registered at the relay (WSC-004/008)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def clean_display_name(value) -> str:
    """Untrusted guest display name, bounded for host-side state (WSC-005)."""
    text = "".join(char if char.isprintable() else " " for char in str(value or ""))
    return " ".join(text.split())[:MAX_DISPLAY_NAME_CHARS]


def clean_fingerprint(value) -> str:
    """Guest key fingerprint: only the 64-hex SHA-256 form is kept."""
    text = "".join(char for char in str(value or "")
                   if char.isprintable() and not char.isspace())
    if re.fullmatch(r"[0-9a-f]{64}", text, re.IGNORECASE):
        return text.lower()
    return ""


def clean_chat_text(value) -> str:
    """Untrusted chat text, bounded and control-cleaned for in-memory display.

    Newlines and tabs survive (multi-line messages render as typed); other
    unprintable characters become spaces so relay-supplied bytes stay inert
    text in the panel.
    """
    if not isinstance(value, str):
        return ""
    return "".join(char if (char.isprintable() or char in "\n\t") else " "
                   for char in value)


@dataclass(frozen=True)
class LessonFocus:
    """One lesson identity on the wire (WSC-009): exactly five fields."""

    releaseId: str
    manifestSha256: str
    course: str
    module: int
    lesson: int

    def key(self) -> tuple:
        return (self.releaseId, self.manifestSha256, self.course,
                self.module, self.lesson)

    def locator(self) -> tuple:
        return (self.course, self.module, self.lesson)

    def to_dict(self) -> dict:
        return {"releaseId": self.releaseId,
                "manifestSha256": self.manifestSha256,
                "course": self.course, "module": self.module,
                "lesson": self.lesson}


def _lesson_focus_from(payload) -> LessonFocus | None:
    """Validated LessonFocus from untrusted/study-built fields, else None."""
    if not isinstance(payload, dict):
        return None
    release_id = payload.get("releaseId")
    digest = payload.get("manifestSha256")
    course = payload.get("course")
    module = payload.get("module")
    lesson = payload.get("lesson")
    if not isinstance(release_id, str) or not release_id or len(release_id) > 64:
        return None
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
        return None
    if not isinstance(course, str) or not course or len(course) > 32:
        return None
    if type(module) is not int or not 1 <= module <= 10000:
        return None
    if type(lesson) is not int or not 1 <= lesson <= 10000:
        return None
    return LessonFocus(releaseId=release_id, manifestSha256=digest.lower(),
                       course=course, module=module, lesson=lesson)


def _clean_participant_id(value) -> str:
    participant_id = str(value or "")
    if not _PARTICIPANT_ID_RE.fullmatch(participant_id):
        raise CollabError("unknown participant")
    return participant_id


def size_limit(message_type: str) -> int:
    return MAX_SNAPSHOT_BYTES if message_type == "lesson.snapshot" else MAX_MESSAGE_BYTES


def encode_message(message: dict) -> bytes:
    return json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def decoded_size(message: dict) -> int:
    return len(encode_message(message))


def make_message(message_type: str, room: str, sender: str, payload: dict) -> dict:
    """Build one WSC-007 envelope, enforcing type and size rules locally."""
    if message_type not in MESSAGE_TYPES:
        raise CollabError(f"unknown message type: {message_type!r}")
    if not isinstance(payload, dict):
        raise CollabError("message payload must be an object")
    if message_type == "chat.post":
        text = payload.get("text", "")
        if not isinstance(text, str) or len(text) > MAX_CHAT_CHARS:
            raise CollabError(f"chat text is limited to {MAX_CHAT_CHARS} characters")
    message = {
        "v": PROTOCOL_VERSION,
        "type": message_type,
        "room": room,
        "from": sender,
        "ts": _now_ms(),
        "payload": payload,
    }
    if decoded_size(message) > size_limit(message_type):
        raise CollabError(
            f"{message_type} exceeds the {size_limit(message_type)}-byte cap")
    return message


def validate_message(message: object) -> dict:
    """Validate an incoming envelope. Payload content stays untrusted text."""
    if not isinstance(message, dict):
        raise CollabError("message must be a JSON object")
    if message.get("v") != PROTOCOL_VERSION:
        raise CollabError("unsupported protocol version")
    message_type = message.get("type")
    if message_type not in MESSAGE_TYPES:
        raise CollabError(f"unknown message type: {message_type!r}")
    for field in ("room", "from"):
        if not isinstance(message.get(field), str) or not message[field]:
            raise CollabError(f"message field {field!r} must be a non-empty string")
    if not isinstance(message.get("ts"), (int, float)):
        raise CollabError("message field 'ts' must be a number")
    if not isinstance(message.get("payload"), dict):
        raise CollabError("message payload must be an object")
    return message


class _FairLock:
    """Re-entrant FIFO lock: waiters are served in arrival order.

    A plain lock lets the reader thread barge ahead of a waiting sender on
    every 0.25s poll cycle (release and immediate reacquire on the same
    running thread), starving panel sends past their timeout. Ticketing
    guarantees the sender queued during one poll runs before the reader's
    next poll. Re-entry by the owning thread (pong replies mid-recv,
    close) bypasses the queue.
    """

    def __init__(self):
        self._cond = threading.Condition(threading.Lock())
        self._owner: int | None = None
        self._depth = 0
        self._next_ticket = 0
        self._serving = 0

    def acquire(self) -> bool:
        ident = threading.get_ident()
        with self._cond:
            if self._owner == ident:
                self._depth += 1
                return True
            ticket = self._next_ticket
            self._next_ticket += 1
            while self._owner is not None or ticket != self._serving:
                self._cond.wait()
            self._owner = ident
            self._depth = 1
            return True

    def release(self) -> None:
        ident = threading.get_ident()
        with self._cond:
            if self._owner != ident:
                raise RuntimeError("_FairLock released by a non-owner thread")
            self._depth -= 1
            if self._depth == 0:
                self._owner = None
                self._serving += 1
                self._cond.notify_all()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()
        return False


class RelayConnection:
    """Minimal standard-library WebSocket client for one relay connection.

    Synchronous: one reader loop calling recv_message, sends from the same
    or another thread. Not safe for concurrent recv_message calls.
    """

    def __init__(self, sock: socket.socket, timeout: float = 10.0):
        self._sock = sock
        self._sock.settimeout(timeout)
        self._buffer = bytearray()
        self._closed = False
        # Serializes send/recv across the reader and HTTP threads: the
        # per-call socket timeout is mutated per recv, so sends must set
        # and restore their own timeout under the same lock. Fair (FIFO)
        # so the reader's poll loop cannot starve a queued sender.
        self._io_lock = _FairLock()

    @classmethod
    def connect(cls, url: str, *, timeout: float = 10.0) -> "RelayConnection":
        parts = urlsplit(url)
        if parts.scheme not in ("wss", "ws") or not parts.hostname:
            raise CollabError("relay endpoint must be a wss:// (or local ws://) URL")
        port = parts.port or (443 if parts.scheme == "wss" else 80)
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"
        try:
            raw = socket.create_connection((parts.hostname, port), timeout=timeout)
        except OSError as exc:
            raise CollabError(f"could not reach the relay at {parts.hostname}: {exc}") from exc
        sock: socket.socket = raw
        if parts.scheme == "wss":
            context = ssl.create_default_context()
            try:
                sock = context.wrap_socket(raw, server_hostname=parts.hostname)
            except (OSError, ssl.SSLError) as exc:
                raw.close()
                raise CollabError(f"TLS to the relay failed: {exc}") from exc
        connection = cls(sock, timeout=timeout)
        try:
            connection._handshake(parts, path)
        except CollabError:
            connection.close()
            raise
        return connection

    def _handshake(self, parts, path: str) -> None:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        host = parts.netloc
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        try:
            self._sock.sendall(request.encode("ascii"))
            deadline = time.monotonic() + 10.0
            while b"\r\n\r\n" not in self._buffer:
                if time.monotonic() > deadline or len(self._buffer) > 64 * 1024:
                    raise CollabError("relay did not answer the WebSocket handshake")
                chunk = self._sock.recv(4096)
                if not chunk:
                    raise CollabError("relay closed during the WebSocket handshake")
                self._buffer.extend(chunk)
        except CollabError:
            raise
        except OSError as exc:
            raise CollabError(f"WebSocket handshake failed: {exc}") from exc
        head, _, rest = bytes(self._buffer).partition(b"\r\n\r\n")
        self._buffer = bytearray(rest)
        lines = head.decode("iso-8859-1").split("\r\n")
        if " 101 " not in f" {lines[0]} ":
            # !r keeps any relay-controlled control bytes inert as text.
            raise CollabError(f"relay refused the WebSocket upgrade ({lines[0]!r})")
        expected = base64.b64encode(
            hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()).decode("ascii")
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(":")
            headers[name.strip().lower()] = value.strip()
        if headers.get("sec-websocket-accept") != expected:
            raise CollabError("relay returned a bad Sec-WebSocket-Accept header")

    def _read_exact(self, count: int) -> bytes:
        while len(self._buffer) < count:
            try:
                chunk = self._sock.recv(65536)
            except socket.timeout:
                raise  # recv_message maps an idle timeout to a None return
            except OSError as exc:
                raise CollabError(f"relay connection failed: {exc}") from exc
            if not chunk:
                raise ConnectionClosed("relay closed the connection")
            self._buffer.extend(chunk)
        data = bytes(self._buffer[:count])
        del self._buffer[:count]
        return data

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(length.to_bytes(2, "big"))
        else:
            header.append(0x80 | 127)
            header.extend(length.to_bytes(8, "big"))
        with self._io_lock:
            if self._closed:
                raise ConnectionClosed("connection is closed")
            previous = self._sock.gettimeout()
            try:
                # Sends always get a sane timeout regardless of the recv
                # poll timeout the reader last installed; restored after.
                self._sock.settimeout(10.0)
                self._sock.sendall(bytes(header) + mask + masked)
            except OSError as exc:
                raise CollabError(f"sending to the relay failed: {exc}") from exc
            finally:
                try:
                    self._sock.settimeout(previous)
                except OSError:
                    pass

    def send_message(self, message: dict) -> None:
        self._send_frame(0x1, encode_message(message))

    def recv_message(self, timeout: float | None = None) -> dict | None:
        """Next message under the I/O lock; None when the timeout expires."""
        with self._io_lock:
            return self._recv_message_once(timeout)

    def _recv_message_once(self, timeout: float | None = None) -> dict | None:
        """Return the next message, or None when the timeout simply expires.

        A timeout mid-message discards byte-wise frame assembly progress for
        that message (raw bytes stay buffered); treat a stall accordingly.
        """
        if timeout is not None:
            self._sock.settimeout(timeout)
        fragments = bytearray()
        assembled = False
        try:
            while True:
                first, second = self._read_exact(2)
                fin = bool(first & 0x80)
                opcode = first & 0x0F
                masked = bool(second & 0x80)
                length = second & 0x7F
                if length == 126:
                    length = int.from_bytes(self._read_exact(2), "big")
                elif length == 127:
                    length = int.from_bytes(self._read_exact(8), "big")
                if length > MAX_FRAME_BYTES:
                    raise CollabError("relay sent an oversize frame")
                mask = self._read_exact(4) if masked else None
                payload = self._read_exact(length) if length else b""
                if mask:
                    payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
                if opcode == 0x9:  # ping -> pong, even mid-fragment
                    self._send_frame(0xA, payload)
                    continue
                if opcode == 0xA:  # pong
                    continue
                if opcode == 0x8:  # close
                    raise ConnectionClosed("relay closed the connection")
                if opcode in (0x1, 0x2):
                    fragments = bytearray(payload)
                    assembled = fin
                elif opcode == 0x0:
                    fragments.extend(payload)
                    assembled = fin
                else:
                    raise CollabError(f"unexpected WebSocket opcode {opcode}")
                if assembled:
                    break
        except (socket.timeout, TimeoutError):
            return None
        try:
            parsed = json.loads(bytes(fragments).decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise CollabError("relay sent a non-JSON message") from exc
        return validate_message(parsed)

    def close(self) -> None:
        with self._io_lock:
            if self._closed:
                return
            self._closed = True
            try:
                self._send_frame(0x8, b"")
            except CollabError:
                pass
            try:
                self._sock.close()
            except OSError:
                pass


class HostSession:
    """One host-owned room: created outbound, ended by the host (WSC-003)."""

    def __init__(self, room_id: str, credential: str, connection: RelayConnection,
                 relay_url: str):
        self.room_id = room_id
        self._credential = credential
        self._connection = connection
        self.relay_url = relay_url
        self.participant_id = "host"

    @classmethod
    def create(cls, relay_url: str | None = None, *,
               participant_limit: int = DEFAULT_PARTICIPANTS,
               timeout: float = 10.0) -> "HostSession":
        if not MIN_PARTICIPANTS <= participant_limit <= MAX_PARTICIPANTS:
            raise CollabError(
                f"participant limit must be {MIN_PARTICIPANTS}..{MAX_PARTICIPANTS}")
        base = resolve_relay_url(relay_url)
        room_id = new_room_id()
        credential = new_host_credential()
        connection = RelayConnection.connect(
            room_endpoint(base, room_id), timeout=timeout)
        session = cls(room_id, credential, connection, base)
        try:
            # Fresh rooms register the digest (WSC-008). The credential rides
            # along over TLS so a later rebind during the reconnect grace can
            # prove possession; relays hash-compare it against the digest
            # they stored and never log either value.
            session.send("room.create", {
                "credential": credential,
                "credentialDigest": sha256_digest(credential),
                "participantLimit": participant_limit,
            })
            reply = connection.recv_message(timeout=timeout)
        except CollabError:
            session.close()
            raise
        if reply is None or reply.get("type") != "room.created":
            session.close()
            raise CollabError("relay did not confirm room creation")
        if reply.get("room") != room_id:
            session.close()
            raise CollabError("relay confirmed a different room")
        return session

    def send(self, message_type: str, payload: dict) -> None:
        self._connection.send_message(
            make_message(message_type, self.room_id, self.participant_id, payload))

    def recv(self, timeout: float | None = None) -> dict | None:
        return self._connection.recv_message(timeout=timeout)

    def register_invite(self, secret: str, *,
                        expires_in_hours: int = DEFAULT_INVITE_HOURS) -> str:
        """Register only the invite digest; return the guest join URL."""
        if not MIN_INVITE_HOURS <= expires_in_hours <= MAX_INVITE_HOURS:
            raise CollabError(
                f"invite expiry must be {MIN_INVITE_HOURS}..{MAX_INVITE_HOURS} hours")
        self.send("invite.register", {
            "digest": sha256_digest(secret),
            "expiresAt": _now_ms() + expires_in_hours * 3600 * 1000,
        })
        return invite_url(self.relay_url, self.room_id, secret)

    def revoke_invite(self, secret: str | None = None, *, digest: str | None = None) -> None:
        """Revoke one invitation by secret or by its registered digest."""
        if digest is None:
            if not secret:
                raise CollabError("an invite secret or digest is required to revoke")
            digest = sha256_digest(secret)
        elif not _DIGEST_RE.fullmatch(digest):
            raise CollabError("invitation digest is invalid")
        self.send("invite.revoke", {"digest": digest.lower()})

    def decide_join(self, participant_id: str, approved: bool, *,
                    role: str = "viewer") -> None:
        """Approve one pending guest with a role, or reject the request."""
        payload = {"participantId": _clean_participant_id(participant_id)}
        if approved:
            if role not in GUEST_ROLES:
                raise CollabError("role must be viewer or collaborator")
            payload.update(decision="approved", role=role)
        else:
            payload["decision"] = "rejected"
        self.send("join.decided", payload)

    def set_role(self, participant_id: str, role: str) -> None:
        if role not in GUEST_ROLES:
            raise CollabError("role must be viewer or collaborator")
        self.send("role.set", {
            "participantId": _clean_participant_id(participant_id), "role": role})

    def remove_participant(self, participant_id: str) -> None:
        self.send("participant.remove", {
            "participantId": _clean_participant_id(participant_id)})

    def end(self) -> None:
        """End the room at the relay, then close the connection (WSC-003)."""
        try:
            self.send("room.end", {})
        except CollabError:
            pass
        finally:
            self.close()

    def close(self) -> None:
        self._connection.close()


class CollaborationManager:
    """Thread-owned host room state behind the local collaboration panel.

    One reader thread owns ``recv``; HTTP handlers act through the locked
    methods below and render ``snapshot()``. Presence (display name, role,
    following state) and chat bodies are kept in memory only so the live
    panel can show them (WSC-010); they are never written to disk, learner
    files or logs, are bounded, and are discarded when the room ends.
    Invite secrets beyond the host-only invitation URL are never stored
    (WSC-008; activity attribution itself is WS-I30).
    """

    def __init__(self, relay_url: str | None = None, *,
                 participant_limit: int = DEFAULT_PARTICIPANTS,
                 invite_hours: int = DEFAULT_INVITE_HOURS,
                 session_factory=None, on_invite=None, on_event=None,
                 lesson_delay: float = LESSON_PUBLISH_DELAY_SECONDS):
        if not MIN_PARTICIPANTS <= participant_limit <= MAX_PARTICIPANTS:
            raise CollabError(
                f"participant limit must be {MIN_PARTICIPANTS}..{MAX_PARTICIPANTS}")
        if not MIN_INVITE_HOURS <= invite_hours <= MAX_INVITE_HOURS:
            raise CollabError(
                f"invite expiry must be {MIN_INVITE_HOURS}..{MAX_INVITE_HOURS} hours")
        self._relay_url = resolve_relay_url(relay_url)
        self._participant_limit = participant_limit
        self._invite_hours = invite_hours
        self._session_factory = session_factory
        self._on_invite = on_invite
        self._on_event = on_event
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._session = None
        self._reader = None
        self._starter = None
        self._status = "idle"
        self._error = ""
        self._room_id = ""
        self._pending: dict[str, dict] = {}
        self._participants: dict[str, dict] = {}
        self._invites: dict[str, dict] = {}
        self._chat: list[dict] = []
        self._chat_truncated = False
        # Host chat mirrors the relay token bucket (burst 5, one per 2s) so
        # locally echoed messages are not silently dropped by the relay.
        self._chat_tokens = 5.0
        self._chat_at = time.monotonic()
        # Host-presence announces are serialized on their own thread with at
        # least the relay's one-per-second spacing, so rapid approvals do
        # not consume each other's slot or block the HTTP thread.
        self._presence_lock = threading.Lock()
        self._last_host_presence_at = 0.0
        # Panel actions never block the HTTP thread on relay I/O longer
        # than this; the local server stays responsive (WSC-013).
        self._send_timeout = 2.0
        # Lesson following (WS-I29): the last topic the host viewed, what
        # this room has already been sent, and the debounce generation.
        # The view survives room restarts (it is the host's current topic,
        # not room content); published marks do not.
        self._lesson_delay = lesson_delay
        self._lesson_view = None
        self._lesson_gen = 0
        self._lesson_focus_sent = None
        self._lesson_focus_locator_sent = None
        self._lesson_published: set = set()
        self._lesson_shared = None
        self._lesson_pending = False

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    def _purge_expired_locked(self) -> None:
        """Drop expired invitations and pending rows bound to them."""
        now = _now_ms()
        stale = {digest for digest, row in self._invites.items()
                 if int(row.get("expiresAt") or 0) <= now}
        for digest in stale:
            del self._invites[digest]
        for participant_id, row in list(self._pending.items()):
            digest = str(row.get("inviteDigest") or "")
            if digest and digest not in self._invites:
                del self._pending[participant_id]

    def snapshot(self) -> dict:
        """Copy of panel state; safe to render from any thread."""
        with self._lock:
            self._purge_expired_locked()
            return {
                "status": self._status,
                "error": self._error,
                "roomId": self._room_id,
                "relayUrl": self._relay_url,
                "participantLimit": self._participant_limit,
                "inviteHours": self._invite_hours,
                "pending": [dict(row) for row in self._pending.values()],
                "participants": [dict(row) for row in self._participants.values()],
                "invites": [dict(row) for row in self._invites.values()],
                "chat": [dict(row) for row in self._chat],
                "chatTruncated": self._chat_truncated,
                "lesson": dict(self._lesson_shared) if self._lesson_shared else None,
                "lessonPending": self._lesson_pending,
            }

    def start(self) -> bool:
        """Create the room on a daemon thread; False when already active."""
        with self._lock:
            if self._status in ("starting", "ready"):
                return False
            self._status = "starting"
            self._error = ""
            self._chat = []
            self._chat_truncated = False
            self._reset_lesson_locked()
            self._stop.clear()
            self._starter = threading.Thread(
                target=self._start_room, name="oee-collab-start", daemon=True)
            starter = self._starter
        starter.start()
        return True

    def _start_room(self) -> None:
        session = None
        try:
            if self._session_factory is not None:
                session = self._session_factory(
                    self._relay_url, participant_limit=self._participant_limit)
            else:
                session = HostSession.create(
                    self._relay_url, participant_limit=self._participant_limit)
            secret = new_secret()
            url = session.register_invite(
                secret, expires_in_hours=self._invite_hours)
            invite = {
                "digest": sha256_digest(secret),
                "url": url,
                "expiresAt": _now_ms() + self._invite_hours * 3600 * 1000,
            }
            with self._lock:
                stopping = self._stop.is_set()
                if not stopping:
                    self._session = session
                    self._room_id = session.room_id
                    self._relay_url = session.relay_url
                    self._invites[invite["digest"]] = invite
                    self._status = "ready"
                    self._reader = threading.Thread(
                        target=self._read_loop, name="oee-collab-read", daemon=True)
                    reader = self._reader
            if stopping:
                session.end()
                return
            if self._on_invite is not None:
                self._on_invite(url, session.room_id, session.relay_url)
            # No host presence is sent here: nobody is in the room yet, the
            # relay does not replay presence to late joiners, and the send
            # would only consume the relay's one-per-second presence slot.
            # Approvals announce the host instead (see _decide).
            reader.start()
            # A topic viewed before the room existed is shared now (WS-I29).
            self._schedule_lesson_publish()
        except Exception as exc:  # relay thread must never die silently
            if session is not None:
                session.close()
            with self._lock:
                if not self._stop.is_set():
                    self._status = "unavailable"
                    self._error = str(exc)

    def _append_chat_locked(self, entry: dict) -> None:
        """Append one chat entry under the lock, keeping only the tail."""
        self._chat.append(entry)
        if len(self._chat) > MAX_CHAT_MESSAGES:
            self._chat_truncated = True
            del self._chat[:len(self._chat) - MAX_CHAT_MESSAGES]

    def _announce_host_presence(self, session) -> None:
        """Re-send host presence off the caller's thread (see ``_decide``).

        A daemon thread owns the send and the relay's one-per-second
        presence spacing, so approvals never block the HTTP thread on it
        and rapid approvals queue instead of dropping each other.
        """
        def run():
            with self._presence_lock:
                wait = self._last_host_presence_at + 1.05 - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                try:
                    session.send("presence", {
                        "displayName": HOST_DISPLAY_NAME, "following": True})
                except Exception:
                    return  # advisory only; the room itself already exists
                self._last_host_presence_at = time.monotonic()

        threading.Thread(target=run, name="oee-collab-host-presence",
                         daemon=True).start()

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                session = self._session
            if session is None:
                return
            try:
                message = session.recv(timeout=0.25)
            except ConnectionClosed:
                self._mark_unavailable("The relay connection ended.")
                return
            except Exception as exc:  # keep panel state honest, not a dead thread
                self._mark_unavailable(str(exc))
                return
            if message is None:
                continue
            kind = message.get("type", "")
            payload = message.get("payload") or {}
            sender = message.get("from", "")
            if kind == "join.request":
                digest = str(payload.get("inviteDigest") or "")
                row = {
                    "participantId": sender,
                    "displayName": clean_display_name(payload.get("displayName", "")),
                    "publicKeyFingerprint": clean_fingerprint(
                        payload.get("publicKeyFingerprint", "")),
                    "inviteDigest": digest.lower()
                    if _DIGEST_RE.fullmatch(digest) else "",
                    "requestedAt": int(message.get("ts") or _now_ms()),
                }
                with self._lock:
                    if sender and sender not in self._participants:
                        self._pending[sender] = row
                if self._on_event is not None:
                    self._on_event("join.request", row)
            elif kind == "presence":
                # The envelope sender is the identity (WSC-007): payload
                # participantId/displayName/role claims are ignored — the
                # row's name and role stay as the host approved them. Only
                # the sender's own following self-report is adopted.
                with self._lock:
                    person = self._participants.get(sender)
                    if person is not None:
                        person["following"] = payload.get("following") is not False
            elif kind == "chat.post":
                # Only approved participants' messages are retained, in
                # memory for the live panel only (WSC-010). Bodies never go
                # to on_event (the terminal), disk or logs.
                text = clean_chat_text(payload.get("text", ""))
                if text.strip() and len(text) <= MAX_CHAT_CHARS:
                    with self._lock:
                        person = self._participants.get(sender)
                        if person is not None:
                            self._append_chat_locked({
                                "participantId": sender,
                                "displayName": person.get("displayName") or sender,
                                "text": text,
                                "ts": int(message.get("ts") or _now_ms()),
                            })
            elif kind == "error":
                with self._lock:
                    self._error = clean_display_name(payload.get("message", ""))[:120]
                if self._on_event is not None:
                    self._on_event("error", {"message": self._error})
            elif kind == "participant.remove":
                # A peer left or was removed (relay-broadcast): drop the
                # row so presence lists never show departed guests.
                removed_id = str(payload.get("participantId") or "")
                with self._lock:
                    self._participants.pop(removed_id, None)
                    self._pending.pop(removed_id, None)
            elif kind == "room.end":
                with self._lock:
                    if not self._stop.is_set():
                        self._status = "ended"
                    # The room is gone: discard the thread and membership
                    # exactly as a host-initiated end() would (WSC-010).
                    self._chat = []
                    self._chat_truncated = False
                    self._pending.clear()
                    self._participants.clear()
                    self._invites.clear()
                    self._reset_lesson_locked()
                return

    def _mark_unavailable(self, detail: str) -> None:
        with self._lock:
            if self._stop.is_set():
                self._status = "ended"
                return
            self._status = "unavailable"
            self._error = detail

    def _session_or_raise(self):
        with self._lock:
            if self._status != "ready" or self._session is None:
                raise CollabError("collaboration session is not active")
            return self._session

    def _call_bounded(self, fn):
        """Run one relay send off the caller's thread, capped in time.

        Panel actions run on the single HTTP thread; a stalled relay must
        not freeze local study (WSC-013, VERIFIED-SETUP single-request
        boundary). Raises CollabError on timeout or relay failure.
        """
        result: dict = {}

        def run():
            try:
                result["value"] = fn()
            except BaseException as exc:  # relayed to the caller below
                result["error"] = exc

        worker = threading.Thread(target=run, name="oee-collab-send", daemon=True)
        worker.start()
        worker.join(self._send_timeout)
        if worker.is_alive():
            raise CollabError("relay did not respond in time")
        if "error" in result:
            error = result["error"]
            if isinstance(error, CollabError):
                raise error
            if isinstance(error, OSError):
                raise CollabError(str(error)) from error
            raise error
        return result.get("value")

    def _take_pending(self, participant_id: str):
        """Pop a pending row, revalidating its invitation under the lock."""
        with self._lock:
            self._purge_expired_locked()
            row = self._pending.get(participant_id)
            if row is None:
                raise CollabError("unknown pending participant")
            digest = str(row.get("inviteDigest") or "")
            if digest and digest not in self._invites:
                del self._pending[participant_id]
                raise CollabError("invitation revoked or expired")
            session = self._session
            if session is None:
                raise CollabError("collaboration session is not active")
            return self._pending.pop(participant_id), session

    def _restore_pending(self, participant_id: str, row: dict) -> None:
        with self._lock:
            self._pending[participant_id] = row

    def approve(self, participant_id: str, role: str = "viewer") -> None:
        self._decide(participant_id, True, role)

    def reject(self, participant_id: str) -> None:
        self._decide(participant_id, False, "viewer")

    def _decide(self, participant_id: str, approved: bool, role: str) -> None:
        participant_id = _clean_participant_id(participant_id)
        if approved and role not in GUEST_ROLES:
            raise CollabError("role must be viewer or collaborator")
        row, session = self._take_pending(participant_id)
        try:
            self._call_bounded(
                lambda: session.decide_join(participant_id, approved, role=role))
        except CollabError:
            self._restore_pending(participant_id, row)
            raise
        if approved:
            with self._lock:
                self._participants[participant_id] = {
                    **row, "role": role, "joinedAt": _now_ms(),
                    # Unknown until the guest's own presence reports it;
                    # the panel says "not reported" rather than guessing.
                    "following": None,
                }
            # Re-announce the host so the new guest can list it: the relay
            # broadcasts presence only to current participants (WSC-010).
            # Fire-and-forget on a daemon thread: approval must stay within
            # the one bounded send above, never two.
            self._announce_host_presence(session)

    def set_role(self, participant_id: str, role: str) -> None:
        participant_id = _clean_participant_id(participant_id)
        if role not in GUEST_ROLES:
            raise CollabError("role must be viewer or collaborator")
        with self._lock:
            person = self._participants.get(participant_id)
            if person is None:
                raise CollabError("unknown participant")
            session = self._session
            if session is None:
                raise CollabError("collaboration session is not active")
        self._call_bounded(lambda: session.set_role(participant_id, role))
        with self._lock:
            if participant_id in self._participants:
                self._participants[participant_id]["role"] = role

    def send_chat(self, text: str) -> None:
        """Post one host chat message to the room (WSC-010).

        The relay excludes the sender, so the host's own entry is appended
        locally after the bounded send. A local token bucket mirroring the
        relay's (WSC-007) rejects over-rate sends before they are echoed,
        so the panel never shows a message the relay silently dropped.
        """
        cleaned = clean_chat_text(text)
        if not cleaned.strip():
            raise CollabError("Write a message before sending.")
        if len(cleaned) > MAX_CHAT_CHARS:
            raise CollabError(f"chat text is limited to {MAX_CHAT_CHARS} characters")
        with self._lock:
            now = time.monotonic()
            self._chat_tokens = min(5.0, self._chat_tokens + (now - self._chat_at) / 2)
            self._chat_at = now
            if self._chat_tokens < 1:
                raise CollabError("Sending too quickly — wait a moment and try again.")
            self._chat_tokens -= 1
        session = self._session_or_raise()
        self._call_bounded(lambda: session.send("chat.post", {"text": cleaned}))
        with self._lock:
            self._append_chat_locked({
                "participantId": "host", "displayName": HOST_DISPLAY_NAME,
                "text": cleaned, "ts": _now_ms(),
            })

    def _reset_lesson_locked(self) -> None:
        """Forget what this room has published (call under ``_lock``).

        The last viewed topic stays recorded so a restarted room re-shares
        it; only the per-room published marks are room content.
        """
        self._lesson_focus_sent = None
        self._lesson_focus_locator_sent = None
        self._lesson_published.clear()
        self._lesson_shared = None
        self._lesson_pending = self._lesson_view is not None

    def note_lesson_view(self, course, module, lesson, build_snapshot) -> None:
        """Record the host's committed current topic (WSC-009).

        Called only for committed views (transport ignores prefetches);
        publication settles briefly in ``_publish_lesson_when_settled``.
        The builder returns the study-owned result (focus + snapshot);
        this manager never builds a wire identity itself. Safe before a
        room exists: the last view is shared once the room is ready.
        Never raises into local study (WSC-013).
        """
        locator = (str(course), module, lesson)
        with self._lock:
            self._lesson_view = (locator, build_snapshot)
            self._lesson_pending = True
            self._lesson_gen += 1
            gen = self._lesson_gen
        threading.Thread(target=self._publish_lesson_when_settled, args=(gen,),
                         name="oee-collab-lesson", daemon=True).start()

    def _schedule_lesson_publish(self) -> None:
        with self._lock:
            if self._lesson_view is None:
                return
            self._lesson_gen += 1
            gen = self._lesson_gen
        threading.Thread(target=self._publish_lesson_when_settled, args=(gen,),
                         name="oee-collab-lesson", daemon=True).start()

    def _snapshot_size(self, payload: dict) -> int:
        return decoded_size({
            "v": PROTOCOL_VERSION, "type": "lesson.snapshot",
            "room": self._room_id or "room", "from": "host",
            "ts": _now_ms(), "payload": payload,
        })

    def _publish_lesson_when_settled(self, gen: int) -> None:
        """Publish focus+snapshot atomically once topic changes settle.

        Building the snapshot (a verified-release read) happens here, off
        the HTTP thread, after the settle confirms this view is still the
        host's current topic. Focus and snapshot are sent together from
        the one study-built identity; any mismatch, build failure or
        oversize snapshot drops the publish whole (WSC-007) and leaves
        the previously shared lesson untouched. Revisiting a lesson
        re-sends its snapshot so a bounded relay (WSC-014) regains it.
        """
        if self._stop.wait(self._lesson_delay):
            return
        with self._lock:
            if gen != self._lesson_gen or self._stop.is_set():
                return
            view = self._lesson_view
            session = self._session
            if view is None or session is None or self._status != "ready":
                return  # flushed by _start_room once the room is ready
            locator, build = view
            if (locator == self._lesson_focus_locator_sent
                    and locator in self._lesson_published):
                self._lesson_pending = False
                return
        result = None
        try:
            result = build() if callable(build) else None
        except Exception:
            result = None
        if not isinstance(result, dict):
            return  # advisory; a later committed view retries
        focus = _lesson_focus_from(result.get("focus"))
        built = result.get("snapshot")
        if focus is None or not isinstance(built, dict) or focus.locator() != locator:
            return  # identity mismatch: never send a split focus/snapshot
        title = built.get("title")
        blocks = built.get("blocks")
        if not isinstance(title, str) or not isinstance(blocks, list) or not blocks:
            return
        resources = []
        for entry in built.get("resources") or []:
            if not isinstance(entry, dict):
                continue
            title_r, locator_r = entry.get("title"), entry.get("locator")
            url_r, access_r = entry.get("url"), entry.get("access")
            if (isinstance(title_r, str) and title_r
                    and isinstance(locator_r, str)
                    and isinstance(url_r, str)
                    and access_r in ("free", "paid", "mixed")):
                resources.append({
                    "title": title_r, "locator": locator_r,
                    "url": url_r, "access": access_r})
        wire = {**focus.to_dict(), "title": title, "blocks": blocks,
                "resources": resources}
        if self._snapshot_size(wire) > MAX_SNAPSHOT_BYTES:
            return  # oversize messages are dropped whole (WSC-007)
        with self._lock:
            if gen != self._lesson_gen or self._stop.is_set():
                return
            need_focus = focus != self._lesson_focus_sent
        try:
            if need_focus:
                session.send("lesson.focus", focus.to_dict())
            session.send("lesson.snapshot", wire)
        except Exception:
            return  # advisory; the next committed view retries
        with self._lock:
            self._lesson_focus_sent = focus
            self._lesson_focus_locator_sent = locator
            self._lesson_published.add(locator)
            self._lesson_shared = {
                "course": focus.course, "module": focus.module,
                "lesson": focus.lesson, "title": title}
            if gen == self._lesson_gen:
                self._lesson_pending = False
    def remove(self, participant_id: str) -> None:
        participant_id = _clean_participant_id(participant_id)
        with self._lock:
            person = self._participants.pop(participant_id, None)
            if person is None:
                raise CollabError("unknown participant")
            session = self._session
            if session is None:
                self._participants[participant_id] = person
                raise CollabError("collaboration session is not active")
        try:
            self._call_bounded(
                lambda: session.remove_participant(participant_id))
        except CollabError:
            with self._lock:
                self._participants[participant_id] = person
            raise

    def add_invite(self, expires_hours: int | None = None) -> str:
        hours = self._invite_hours if expires_hours is None else expires_hours
        if not MIN_INVITE_HOURS <= hours <= MAX_INVITE_HOURS:
            raise CollabError(
                f"invite expiry must be {MIN_INVITE_HOURS}..{MAX_INVITE_HOURS} hours")
        session = self._session_or_raise()
        secret = new_secret()
        url = self._call_bounded(
            lambda: session.register_invite(secret, expires_in_hours=hours))
        with self._lock:
            self._invites[sha256_digest(secret)] = {
                "digest": sha256_digest(secret), "url": url,
                "expiresAt": _now_ms() + hours * 3600 * 1000,
            }
        if self._on_invite is not None:
            self._on_invite(url, self.snapshot()["roomId"], self._relay_url)
        return url

    def revoke_invite(self, digest: str) -> None:
        if not _DIGEST_RE.fullmatch(str(digest or "")):
            raise CollabError("invitation digest is invalid")
        digest = str(digest).lower()
        session = self._session_or_raise()
        self._call_bounded(lambda: session.revoke_invite(digest=digest))
        with self._lock:
            self._invites.pop(digest, None)
            # Pending rows bound to this invite can never be approved now;
            # drop them here as well as at the relay's recheck (WSC-004).
            for participant_id, row in list(self._pending.items()):
                if str(row.get("inviteDigest") or "") == digest:
                    del self._pending[participant_id]

    def end(self) -> None:
        """End the room and discard session state (idempotent)."""
        with self._lock:
            self._status = "ended"
            self._error = ""
            self._pending.clear()
            self._participants.clear()
            self._invites.clear()
            self._chat = []
            self._chat_truncated = False
            self._reset_lesson_locked()
            session = self._session
            self._session = None
            reader = self._reader
        self._stop.set()
        if session is not None:
            # Bounded like every other relay send: ending the room must
            # not stall the HTTP thread on a dead relay (WSC-013).
            try:
                self._call_bounded(session.end)
            except CollabError:
                session.close()
        # The reader thread object exists before start() runs; only join
        # once the starter has actually launched it, and only briefly —
        # it polls at 0.25s and exits on the stop event/session close.
        if (reader is not None and reader.ident is not None
                and reader is not threading.current_thread()):
            reader.join(timeout=0.25)

    def shutdown(self) -> None:
        self.end()
