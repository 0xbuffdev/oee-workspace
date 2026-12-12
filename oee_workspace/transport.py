"""Foreground HTTP transport for a single verified local Workspace selection."""
from __future__ import annotations

from hmac import compare_digest
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
from pathlib import Path
import re
import secrets
import socket
from socketserver import TCPServer
from time import monotonic
from urllib.parse import parse_qsl

from . import operations
from .evidence import EvidenceIssue, relative_artifact
from .local import PublicationError

LOOPBACK = "127.0.0.1"
COOKIE = "oee_workspace_session"
PAIRING_SECONDS = 300
REQUEST_SECONDS = 5
MAX_HEADERS = 8192
MAX_FORM = 4096
MAX_REQUEST = MAX_HEADERS + MAX_FORM
CSP = "default-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"


def secret_matches(candidate: str, expected: str | None) -> bool:
    if expected is None or not candidate.isascii():
        return False
    return compare_digest(candidate, expected)


class RequestReader(io.RawIOBase):
    """Give each request one byte budget and one deadline, including headers."""

    def __init__(self, connection: socket.socket):
        self.connection = connection
        self.deadline = monotonic() + REQUEST_SECONDS
        self.remaining = MAX_REQUEST

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        remaining_time = self.deadline - monotonic()
        if remaining_time <= 0 or self.remaining <= 0:
            raise TimeoutError("local request limit reached")
        self.connection.settimeout(remaining_time)
        count = self.connection.recv_into(buffer, min(len(buffer), self.remaining))
        self.remaining -= count
        return count


class LocalServer(HTTPServer):
    """Own the listener, folder selection and in-memory credentials."""

    allow_reuse_address = False
    timeout = 0.25

    def __init__(self, port: int = 0):
        self.bootstrap_code = None
        self.session = None
        self.csrf = None
        self.root = None
        self.stopping = False
        # The browser may retain this route. It does not convey authorization.
        self.scope = f"/w/{secrets.token_hex(16)}/"
        super().__init__((LOOPBACK, port), LocalRequest, bind_and_activate=False)
        try:
            self.server_bind()
            self.server_activate()
        except OSError:
            self.server_close()
            raise
        self.host = f"{LOOPBACK}:{self.server_port}"
        self.origin = f"http://{self.host}"

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # HTTPServer otherwise resolves its bound address with getfqdn().
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def activate(self, selection: dict) -> str:
        if self.root is not None or self.stopping:
            raise RuntimeError("local Workspace has already been started")
        self.root = selection["root"]
        self.release = selection["source"]["releaseId"]
        metadata = self.root.stat()
        self.root_identity = (metadata.st_dev, metadata.st_ino)
        self.bootstrap_code = secrets.token_urlsafe(18)
        self.pairing_deadline = monotonic() + PAIRING_SECONDS
        return self.bootstrap_code

    def pair(self, code: str) -> str | None:
        if monotonic() >= self.pairing_deadline:
            self.bootstrap_code = None
        if not secret_matches(code, self.bootstrap_code):
            return None
        self.bootstrap_code = None
        self.session = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        return self.session

    def stop(self) -> None:
        self.stopping = True
        self.bootstrap_code = self.session = self.csrf = None

    def server_close(self) -> None:
        self.stop()
        super().server_close()

    def handle_error(self, request, client_address) -> None:
        # Closed and timed-out connections may carry sensitive request headers.
        pass

    def serve(self) -> None:
        while not self.stopping:
            self.handle_request()

    def create_note(self, filename: str) -> None:
        relative = relative_artifact(filename)
        if (len(relative.parts) != 1 or len(filename) > 120 or relative.suffix != ".md"
                or re.search(r"%[0-9a-fA-F]{2}", filename)):
            raise PublicationError("provide one Markdown filename")
        if operations.learner_root(self.root) != self.root:
            raise PublicationError("the selected folder changed")
        metadata = self.root.stat()
        if (metadata.st_dev, metadata.st_ino) != self.root_identity:
            raise PublicationError("the selected folder changed")
        operations.create_note(self.root, Path("notes") / relative)


class LocalRequest(BaseHTTPRequestHandler):
    server: LocalServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(REQUEST_SECONDS)
        self.rfile.close()
        self.rfile = io.BufferedReader(RequestReader(self.connection), buffer_size=4096)

    def parse_request(self) -> bool:
        # Allow only one request per connection, including parser error paths.
        valid = super().parse_request()
        self.close_connection = True
        return valid

    def version_string(self) -> str:
        return "OEE Workspace"

    def log_message(self, *args) -> None:
        pass

    def respond(self, status: HTTPStatus, text: str = "", *, cookie: str | None = None,
                location: str | None = None) -> None:
        body = text.encode("utf-8")
        self.close_connection = True
        if self.request_version == "HTTP/0.9":
            self.request_version = "HTTP/1.0"
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        # Preserve the browser's Origin on same-origin form POSTs.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        if location is not None:
            self.send_header("Location", location)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None) -> None:
        status = HTTPStatus.METHOD_NOT_ALLOWED if code == 501 else HTTPStatus(code)
        self.respond(status, page(status.phrase, "<p>The local request was refused.</p>"))

    def verified_route(self) -> str | None:
        request = self.requestline.split()
        if (self.request_version not in ("HTTP/1.0", "HTTP/1.1") or len(request) != 3
                or len(request[1]) > 2048):
            self.send_error(400)
            return None
        headers = list(self.headers.raw_items())
        if self.headers.defects or any(re.search(r"[\x00\r\n]", value) for _, value in headers):
            self.send_error(400)
            return None
        if sum(len(name) + len(value) + 4 for name, value in headers) > MAX_HEADERS:
            self.send_error(431)
            return None
        if self.headers.get_all("Host") != [self.server.host]:
            self.send_error(403)
            return None
        origins = self.headers.get_all("Origin", [])
        if ((origins or self.command == "POST") and origins != [self.server.origin]
                or self.headers.get_all("Sec-Fetch-Site", ["none"]) not in (["none"], ["same-origin"])):
            self.send_error(403)
            return None
        if any(name in self.headers for name in ("Transfer-Encoding", "Content-Encoding", "Expect")):
            self.send_error(400)
            return None
        if self.command == "GET" and self.headers.get_all("Content-Length", ["0"]) != ["0"]:
            self.send_error(400)
            return None
        return request[1]

    def authorized(self) -> bool:
        cookies = self.headers.get_all("Cookie", [])
        values = []
        for header in cookies:
            for part in header.split(";"):
                key, _, value = part.strip().partition("=")
                if key == COOKIE:
                    values.append(value)
        return len(values) == 1 and secret_matches(values[0], self.server.session)

    def read_form(self, expected: set[str]) -> dict[str, str] | None:
        if (len(self.headers.get_all("Content-Type", [])) != 1
                or self.headers.get_content_type() != "application/x-www-form-urlencoded"
                or self.headers.get_content_charset("utf-8") != "utf-8"):
            self.send_error(415)
            return None
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,8}", lengths[0]):
            self.send_error(400)
            return None
        length = int(lengths[0])
        if length > MAX_FORM:
            self.send_error(413)
            return None
        try:
            raw = self.rfile.read(length)
            encoded = raw.decode("ascii")
            if len(raw) != length or re.search(r"%(?![0-9a-fA-F]{2})", encoded):
                raise ValueError("invalid form encoding")
            pairs = parse_qsl(encoded, encoding="utf-8", errors="strict", keep_blank_values=True,
                              max_num_fields=len(expected), strict_parsing=True)
            data = dict(pairs)
            if len(pairs) != len(data) or data.keys() != expected:
                raise ValueError("unexpected form fields")
        except (ValueError, UnicodeError):
            self.send_error(400)
            return None
        return data

    def do_GET(self) -> None:
        route = self.verified_route()
        if route is None:
            return
        scope = self.server.scope
        if route == "/":
            self.respond(HTTPStatus.SEE_OTHER, location=scope)
        elif route == scope:
            if self.authorized():
                self.home()
            elif self.server.bootstrap_code is not None and monotonic() < self.server.pairing_deadline:
                self.respond(HTTPStatus.OK, page("Open your Workspace",
                    '<p>Enter the one-time code shown in the Workspace terminal.</p>'
                    '<form method="post" action="session">'
                    '<label for="code">One-time code</label> '
                    '<input id="code" name="code" type="password" autocomplete="off" required> '
                    '<button>Open Workspace</button></form>'))
            else:
                self.respond(HTTPStatus.FORBIDDEN, page("Session unavailable",
                    "<p>Return to the Workspace terminal and restart the launcher to pair again.</p>"))
        elif route in {scope + action for action in ("session", "note", "stop")}:
            self.send_error(405)
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        route = self.verified_route()
        if route is None:
            return
        scope = self.server.scope
        if route == scope + "session":
            form = self.read_form({"code"})
            if form is None:
                return
            token = self.server.pair(form["code"])
            if token is None:
                self.send_error(403)
                return
            cookie = f"{COOKIE}={token}; Path={scope}; HttpOnly; SameSite=Strict"
            self.respond(HTTPStatus.SEE_OTHER, cookie=cookie, location=scope)
            return
        if route not in (scope + "note", scope + "stop"):
            self.send_error(404)
            return
        if not self.authorized():
            self.send_error(403)
            return
        saving_note = route == scope + "note"
        form = self.read_form({"csrf", "filename"} if saving_note else {"csrf"})
        if form is None:
            return
        if not secret_matches(form["csrf"], self.server.csrf):
            self.send_error(403)
            return
        if not saving_note:
            self.server.stop()
            cookie = f"{COOKIE}=; Path={scope}; Max-Age=0; HttpOnly; SameSite=Strict"
            self.respond(HTTPStatus.OK, page("Workspace stopped", "<p>You can close this tab.</p>"),
                         cookie=cookie)
            return
        try:
            self.server.create_note(form["filename"])
        except EvidenceIssue as exc:
            if exc.kind == "conflict":
                self.home("That note already exists. Choose a different filename.", HTTPStatus.CONFLICT)
            else:
                self.home("Use a valid Markdown filename in the selected folder.", HTTPStatus.BAD_REQUEST)
        except PublicationError:
            self.home("Workspace could not safely create the note in the selected folder.",
                      HTTPStatus.BAD_REQUEST)
        except OSError:
            self.home("Workspace could not write the note. Check the folder in the terminal.",
                      HTTPStatus.INTERNAL_SERVER_ERROR)
        else:
            self.home("Note created.")

    def home(self, notice: str = "", status: HTTPStatus = HTTPStatus.OK) -> None:
        root = escape(str(self.server.root))
        release = escape(self.server.release)
        csrf = escape(self.server.csrf)
        field = f'<input type="hidden" name="csrf" value="{csrf}">'
        self.respond(status, page("OEE Workspace",
            f"<p>Folder <code>{root}</code></p><p>Curriculum release <code>{release}</code></p>"
            f'<p role="status">{escape(notice)}</p>'
            '<form method="post" action="note">'
            '<label for="filename">Markdown filename</label> '
            '<input id="filename" name="filename" placeholder="study-note.md" required maxlength="120"> '
            f'{field}<button>Create note</button></form>'
            f'<form method="post" action="stop">{field}<button>Stop Workspace</button></form>'))


def page(title: str, body: str) -> str:
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><main><h1>{escape(title)}</h1>{body}</main></html>"
    )
