"""Trusted local launcher and verified workspace selection."""
from __future__ import annotations

from pathlib import Path
import tempfile
from threading import Thread
from urllib.parse import urlsplit
import webbrowser

from . import operations
from .evidence import incomplete, invalid, resolve_lock
from .local import exists, linked, publish, real_directory, relative_destination
from .transport import LocalServer

ROOT = Path(__file__).resolve().parents[1]
APP_LOCK = ROOT / "oee-curriculum.lock.json"


def separate(left: Path, right: Path) -> bool:
    return not (left == right or left.is_relative_to(right) or right.is_relative_to(left))


def separate_from_installation(root: Path, runtime: Path) -> bool:
    managed = Path.home().resolve() / ".oee-workspace"
    return (separate(root, runtime) and separate(root, ROOT)
            and (not runtime.is_relative_to(managed) or separate(root, managed)))


def study_folder(destination: Path, runtime: Path) -> Path:
    """Only a separate, explicitly created folder can receive learner files."""
    root = operations.learner_root(destination)
    if not separate_from_installation(root, runtime):
        invalid("choose a study folder separate from the application and runtime", "WSC004")
    if not exists(root / APP_LOCK.name):
        invalid("this folder has no curriculum lock. Select a study folder or use "
                "oee-workspace create PATH for a new one", "WSC004")
    resolve_lock(root, APP_LOCK)
    return root


def prepare_workspace(destination: Path, runtime: Path, *, create: bool = False) -> dict:
    """Verify source before creating a new folder; do not alter existing work."""
    runtime = operations.learner_root(runtime)
    store = runtime / "store"
    if not exists(store):
        incomplete("verified runtime store is missing; run the verified setup first", "WSC003")
    real_directory(store, "verified runtime store")
    if create:
        destination = destination.expanduser().absolute()
        if linked(destination):
            invalid("learner folder must not be a symlink or junction", "WSC004")
        relative_destination(Path(destination.name))
        parent = operations.learner_root(destination.parent)
        root = parent / destination.name
        if not separate_from_installation(root, runtime):
            invalid("choose a learner folder separate from the application and runtime", "WSC004")
        if exists(root):
            invalid("new learner folder already exists; open it instead", "WSC004")
        checked = operations.read_course(ROOT, "SEF1", lock=APP_LOCK, store=store)
        # Publish a complete minimum folder, not a partial learner setup.
        with tempfile.TemporaryDirectory(prefix=".oee-stage-", dir=parent) as directory:
            stage = Path(directory)
            new = stage / root.name
            new.mkdir()
            (new / "oee-curriculum.lock.json").write_bytes(APP_LOCK.read_bytes())
            publish(parent, stage, [Path(root.name)])
    else:
        root = study_folder(destination, runtime)
        checked = operations.read_course(root, "SEF1", lock=APP_LOCK, store=store)
    return {"root": root, "store": store, "lock": APP_LOCK, "source": checked["source"]}


def local_url(value: str) -> str:
    """Only a trusted numeric loopback root URL may reach the browser seam."""
    try:
        parsed = urlsplit(value)
        if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
                or parsed.port is None or not 1 <= parsed.port <= 65535
                or parsed.netloc != f"127.0.0.1:{parsed.port}"
                or parsed.path not in ("", "/") or parsed.query or parsed.fragment
                or "?" in value or "#" in value
                or value not in (f"http://127.0.0.1:{parsed.port}",
                                 f"http://127.0.0.1:{parsed.port}/")):
            raise ValueError("unexpected local URL")
    except (ValueError, TypeError) as exc:
        invalid("local transport returned an unsafe browser URL", "WSC004")
    return value


def launch_local(selection: dict, start_local, *, open_browser=None) -> dict:
    """Open the trusted listener URL with a manual fallback."""
    try:
        endpoint = start_local(selection)
    except (OSError, RuntimeError):
        incomplete("local startup failed; check the runtime and selected folder", "WSC003")
    url = local_url(endpoint)
    opener = open_browser if open_browser is not None else webbrowser.open
    try:
        opened = bool(opener(url))
    except (OSError, RuntimeError, webbrowser.Error):
        opened = False
    return {"url": url, "browserOpened": opened,
            "instruction": None if opened else "Open this local URL manually: " + url}


def serve_workspace(destination: Path, runtime: Path, *, create: bool,
                    announce, report, open_browser=None, on_ready=None,
                    collaboration: dict | None = None,
                    launch_browser: bool = True) -> None:
    """Verify one selection and serve it in the foreground until stopped."""
    try:
        listener = LocalServer()
    except OSError:
        incomplete("could not start the loopback listener; check the local network settings", "WSC003")
    try:
        with listener:
            selection = prepare_workspace(destination, runtime, create=create)
            code = listener.activate(selection, collaboration=collaboration)
            url = local_url(listener.origin + "/")
            if on_ready is not None:
                on_ready(selection["root"])
            announce(url, code)

            def open_view():
                result = launch_local(selection, lambda _: url, open_browser=open_browser)
                if result["instruction"] and not listener.stopping:
                    report(result["instruction"])

            # Terminal browsers can wait for user input inside webbrowser.open().
            if launch_browser:
                Thread(target=open_view, name="oee-browser-launcher", daemon=True).start()
            listener.serve()
    except KeyboardInterrupt:
        return
