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
import hashlib
import json
import os
import secrets
import socket
import ssl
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
        if self._closed:
            raise ConnectionClosed("connection is closed")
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
        try:
            self._sock.sendall(bytes(header) + mask + masked)
        except OSError as exc:
            raise CollabError(f"sending to the relay failed: {exc}") from exc

    def send_message(self, message: dict) -> None:
        self._send_frame(0x1, encode_message(message))

    def recv_message(self, timeout: float | None = None) -> dict | None:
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
