"""Foreground HTTP transport for a single verified local Workspace selection."""
from __future__ import annotations

from hmac import compare_digest
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
from pathlib import Path
import re
import secrets
import socket
from socketserver import TCPServer
from threading import Thread
from time import monotonic
from urllib.parse import parse_qsl, urlsplit

from . import browser, operations
from .evidence import EvidenceIssue
from .local import PublicationError

LOOPBACK = "127.0.0.1"
COOKIE = "oee_workspace_session"
PAIRING_SECONDS = 300
REQUEST_SECONDS = 5
MAX_HEADERS = 8192
MAX_FORM = 16384
MAX_REPEATED_FIELDS = 100
MAX_REQUEST = MAX_HEADERS + MAX_FORM
CSP = ("default-src 'none'; base-uri 'none'; form-action 'self'; "
       "frame-ancestors 'none'; img-src 'self'; style-src 'self'; script-src 'self'; "
       "connect-src 'self'")
ACTION_FIELDS = {**browser.FORMS, "note": ("filename", None), "stop": ("", None)}
STYLE = Path(__file__).with_name("workspace.css")
SCRIPT = Path(__file__).with_name("workspace.js")
FAVICON = Path(__file__).with_name("favicon.ico")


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
        self.collaboration = None
        self.collab_options = None
        self.landing_path = ""
        self._collaboration_factory = None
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
        # Browsers treat localhost and 127.0.0.1 as the same loopback listener,
        # and learners commonly type either name (notably in a Windows browser
        # under WSL). Accept only those two exact loopback authorities, on this
        # port, for Host and Origin; DNS-rebinding names still fail.
        self.hosts = {self.host, f"localhost:{self.server_port}"}
        self.origins = {self.origin, f"http://localhost:{self.server_port}"}

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # HTTPServer otherwise resolves its bound address with getfqdn().
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address

    def activate(self, selection: dict, collaboration: dict | None = None) -> str:
        if self.root is not None or self.stopping:
            raise RuntimeError("local Workspace has already been started")
        self.selection = selection
        self.theme = "system"
        self.notice = ""
        self.collab_options = dict(collaboration) if collaboration else None
        landing = (self.collab_options or {}).get("landing", "")
        self.landing_path = landing if landing in ("collaboration",) else ""
        self.root = selection["root"]
        self.release = selection["source"]["releaseId"]
        metadata = self.root.stat()
        self.root_identity = (metadata.st_dev, metadata.st_ino)
        self.bootstrap_code = secrets.token_urlsafe(18)
        self.pairing_deadline = monotonic() + PAIRING_SECONDS
        # Warm the verified-release and evidence caches while the learner
        # reads the pairing code, so the first pages render immediately.
        # Best-effort only: real requests surface any error themselves.
        Thread(target=self._warm_caches, daemon=True, name="oee-cache-warm").start()
        if self.collab_options and self.collab_options.get("start"):
            self.ensure_collaboration(self.collab_options, start=True)
        return self.bootstrap_code

    def ensure_collaboration(self, options: dict | None = None, *, start: bool = True):
        """Return the active collaboration manager, creating one when needed.

        A ready/starting manager is reused as-is; an ended or unavailable
        one is replaced so the panel's Start action can retry with fresh
        participant/expiry settings. Creation never blocks on the relay:
        the manager connects on its own thread (WSC-013).
        """
        options = dict(options or self.collab_options or {})
        current = self.collaboration
        if current is not None and current.status in ("starting", "ready"):
            return current
        if current is not None:
            # Replace a dead manager only after its room is ended, so no
            # ghost host connection is left holding the old room open.
            try:
                current.shutdown()
            except Exception:
                pass
        from .collab import CollaborationManager
        manager = CollaborationManager(
            options.get("relay"),
            participant_limit=options.get("participants", 12),
            invite_hours=options.get("expiry_hours", 24),
            session_factory=self._collaboration_factory,
            on_invite=options.get("on_invite"),
            on_event=options.get("on_event"))
        self.collaboration = manager
        if start:
            manager.start()
        return manager

    def _warm_caches(self) -> None:
        try:
            view = browser.Browser(self)
            view.study().catalog()
            view._records_safe()
        except Exception:
            pass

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
        # Stopping the local session ends the room (WSC-001). Best-effort:
        # a relay failure here must never block local shutdown.
        manager, self.collaboration = self.collaboration, None
        if manager is not None:
            try:
                manager.shutdown()
            except Exception:
                pass

    def server_close(self) -> None:
        self.stop()
        super().server_close()

    def handle_error(self, request, client_address) -> None:
        # Closed and timed-out connections may carry sensitive request headers.
        pass

    def serve(self) -> None:
        while not self.stopping:
            self.handle_request()

    def verify_root(self) -> None:
        if operations.learner_root(self.root) != self.root:
            raise PublicationError("the selected folder changed")
        metadata = self.root.stat()
        if (metadata.st_dev, metadata.st_ino) != self.root_identity:
            raise PublicationError("the selected folder changed")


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
                location: str | None = None, content_type: str = "text/html",
                raw: bytes | None = None, headers: dict | None = None) -> None:
        body = raw if raw is not None else text.encode("utf-8")
        self.close_connection = True
        if self.request_version == "HTTP/0.9":
            self.request_version = "HTTP/1.0"
        self.send_response(status)
        # Binary bodies (favicon) carry their exact type, no charset suffix.
        self.send_header("Content-Type", content_type if raw is not None
                         else content_type + "; charset=utf-8")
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
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_error(self, code, message=None, explain=None) -> None:
        status = HTTPStatus.METHOD_NOT_ALLOWED if code == 501 else HTTPStatus(code)
        self.respond(status, browser.layout(
            status.phrase,
            f'<h1 class="text-xl sm:text-2xl font-bold m-0">{browser.esc(status.phrase)}</h1>'
            "<p>The local request was refused.</p>"))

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
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0] not in self.server.hosts:
            self.send_error(403)
            return None
        origins = self.headers.get_all("Origin", [])
        if (((origins or self.command == "POST")
                and not (len(origins) == 1 and origins[0] in self.server.origins))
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

    def read_form(self, expected: set[str], repeated=None) -> tuple[dict[str, str], list[str]] | None:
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
                              max_num_fields=len(expected) + (MAX_REPEATED_FIELDS if repeated else 0),
                              strict_parsing=True)
            data, selected = {}, []
            for key, value in pairs:
                if key == repeated:
                    selected.append(value)
                elif key in data:
                    raise ValueError("duplicate form field")
                else:
                    data[key] = value
            if data.keys() != expected or len(selected) > MAX_REPEATED_FIELDS:
                raise ValueError("unexpected form fields")
        except (ValueError, UnicodeError):
            self.send_error(400)
            return None
        return data, selected

    def do_GET(self) -> None:
        route = self.verified_route()
        if route is None:
            return
        scope = self.server.scope
        if route == "/":
            self.respond(HTTPStatus.SEE_OTHER, location=scope)
            return
        # The icon is public static content (like the stylesheet): browsers
        # may ask for it before pairing or outside the session scope.
        if route == "/favicon.ico":
            self.respond(HTTPStatus.OK, raw=FAVICON.read_bytes(), content_type="image/x-icon")
            return
        if not route.startswith(scope) or "?" in route or "#" in route:
            self.send_error(404)
            return
        path = route[len(scope):]
        if path == "workspace.css":
            self.respond(HTTPStatus.OK, STYLE.read_text(encoding="utf-8"), content_type="text/css")
            return
        if path == "workspace.js":
            self.respond(HTTPStatus.OK, SCRIPT.read_text(encoding="utf-8"),
                         content_type="text/javascript")
            return
        if path == "favicon.ico":
            self.respond(HTTPStatus.OK, raw=FAVICON.read_bytes(), content_type="image/x-icon")
            return
        # GET on a POST action is refused, except the quick-jump palette page,
        # which is read-only and shares the search action's path.
        if path == "session" or (path in ACTION_FIELDS and path != "search"):
            self.send_error(405)
            return
        if not self.authorized():
            if path:
                self.send_error(403)
            elif self.server.bootstrap_code is not None and monotonic() < self.server.pairing_deadline:
                self.respond(HTTPStatus.OK, browser.layout("Open your Workspace",
                    '<h1 class="text-xl sm:text-2xl font-bold m-0">Open your Workspace</h1>'
                    '<p>Enter the one-time code shown in the Workspace terminal.</p>'
                    '<form method="post" action="session" class="space-y-3">'
                    '<label class="block text-xs font-semibold">One-time code'
                    '<input name="code" type="password" autocomplete="one-time-code" '
                    'autocapitalize="off" required '
                    'class="mt-1 w-full px-2.5 py-1.5 text-sm font-mono"></label>'
                    '<button type="submit" class="oee-btn">Open Workspace</button></form>', scope=scope))
            else:
                self.respond(HTTPStatus.FORBIDDEN, browser.layout("Session unavailable",
                    '<h1 class="text-xl sm:text-2xl font-bold m-0">Session unavailable</h1>'
                    "<p>Return to the Workspace terminal and restart the launcher to pair again.</p>",
                    scope=scope))
            return
        view = browser.Browser(self.server)
        # Prefetch renders must not move lesson-following guests (WSC-009);
        # only committed topic views are recorded by the browser hook.
        view.lesson_prefetch = self.headers.get("X-OEE-Prefetch") == "1"
        try:
            self.server.verify_root()
            content = view.get(path)
        except (EvidenceIssue, PublicationError, OSError) as exc:
            self.respond(*view.failure(exc))
            return
        if content is None:
            self.send_error(404)
            return
        notice, self.server.notice = self.server.notice, ""
        self.respond(HTTPStatus.OK, view.page(*content, notice=notice))

    def theme_return(self, scope: str, target: str) -> str:
        """Same-scope page the theme form was submitted from, else the default target.

        Only the path is used and the redirect stays inside this session scope,
        so a forged Referer cannot produce an open redirect; traversal-like
        segments are refused and fall back to the default target.
        """
        referer = self.headers.get("Referer", "")
        path = urlsplit(referer).path if referer else ""
        if not path.startswith(scope):
            return target
        route = path[len(scope):]
        lowered = route.casefold()
        if (not route or route in ACTION_FIELDS or route in ("session", "workspace.css", "workspace.js", "favicon.ico")
                or "?" in route or "#" in route or "\\" in route or "//" in route
                or "%2e" in lowered or ".." in route.split("/")):
            return target
        return route

    def do_POST(self) -> None:
        route = self.verified_route()
        if route is None:
            return
        scope = self.server.scope
        if not route.startswith(scope) or "?" in route or "#" in route:
            self.send_error(404)
            return
        action = route[len(scope):]
        if action == "session":
            form = self.read_form({"code"})
            if form is None:
                return
            token = self.server.pair(form[0]["code"])
            if token is None:
                self.respond(HTTPStatus.FORBIDDEN, browser.layout("Session unavailable",
                    '<h1 class="text-xl sm:text-2xl font-bold m-0">Session unavailable</h1>'
                    "<p>That code was invalid, already used, or expired. "
                    "Return to the Workspace terminal and restart the launcher to pair again.</p>",
                    scope=scope))
                return
            cookie = f"{COOKIE}={token}; Path={scope}; HttpOnly; SameSite=Strict"
            # A share-launched session lands on its collaboration panel
            # right after pairing (WSC-001); plain launches land on Home.
            self.respond(HTTPStatus.SEE_OTHER, cookie=cookie,
                         location=scope + self.server.landing_path)
            return
        if action not in ACTION_FIELDS:
            self.send_error(404)
            return
        if not self.authorized():
            self.send_error(403)
            return
        fields, repeated = ACTION_FIELDS[action]
        parsed = self.read_form({"csrf", *fields.split()}, repeated)
        if parsed is None:
            return
        form, selected = parsed
        if not secret_matches(form["csrf"], self.server.csrf):
            self.send_error(403)
            return
        if action == "stop":
            self.server.stop()
            cookie = f"{COOKIE}=; Path={scope}; Max-Age=0; HttpOnly; SameSite=Strict"
            # The prototype's stopped panel, minus its demo-only Resume button:
            # stopping ends this listener, so resuming means relaunching.
            stopped_body = (
                '<section class="oee-panel p-6 max-w-xl mx-auto my-8 space-y-3">'
                '<h1 class="text-xl font-bold m-0">Workspace stopped</h1>'
                '<p class="text-sm m-0 oee-muted">'
                f'Your local folder <code class="oee-code-inline">{browser.esc(self.server.root)}</code> is saved. '
                'In the local launcher, return to your terminal and run '
                '<code class="oee-code-inline">oee-workspace</code> to resume or open another folder.</p>'
                '<p class="text-sm m-0 oee-muted">You can close this tab.</p></section>')
            self.respond(HTTPStatus.OK, browser.layout("Workspace stopped", stopped_body, scope=scope),
                         cookie=cookie)
            return
        view = browser.Browser(self.server)
        try:
            self.server.verify_root()
            if action == "note":
                operations.create_note(self.server.root, browser.note_path(form["filename"]))
                self.respond(HTTPStatus.OK, view.page("Note created", "<p>Local Markdown note created.</p>"))
                return
            target, self.server.notice = view.post(action, form, selected)
            if action == "theme":
                target = self.theme_return(scope, target)
            if self.headers.get("X-OEE-Partial") == "1":
                # Progressive navigation: render the redirect target directly
                # so the page script can swap it in without a document reload.
                # The notice is consumed exactly as the following GET would.
                content = view.get(target)
                if content is None:
                    self.send_error(404)
                    return
                notice, self.server.notice = self.server.notice, ""
                self.respond(HTTPStatus.OK, view.page(*content, notice=notice),
                             headers={"X-OEE-Target": scope + target})
                return
        except (EvidenceIssue, PublicationError, OSError) as exc:
            status, body = view.failure(exc, draft=form.get("text"))
            if action == "note" and status == HTTPStatus.UNPROCESSABLE_ENTITY:
                status = HTTPStatus.BAD_REQUEST
            self.respond(status, body)
            return
        self.respond(HTTPStatus.SEE_OTHER, location=scope + target)
