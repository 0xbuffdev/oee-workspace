#!/usr/bin/env python3
"""Explicit acquisition and offline installation; never reads learner data."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener, Request
import venv

ROOT = Path(__file__).resolve().parents[1]
# The application tree is already trusted by the person running this script.
# -I deliberately excludes the caller's cwd and PYTHONPATH.
sys.path.insert(0, str(ROOT))
from oee_workspace.command import LAST  # noqa: E402
from oee_workspace.local import (  # noqa: E402
    PublicationError, exists, linked, publish, real_directory,
)

INSTALLER = runpy.run_path(str(ROOT / "scripts/install-official-curriculum.py"))
COMMAND = runpy.run_path(str(ROOT / "scripts/workspace-command.py"))
REQUIREMENTS = ROOT / "oee-release-requirements.txt"
RELEASE_URL = "https://github.com/0xbuffdev/open-engineering-education/releases/download"
DOWNLOAD_HOSTS = {"github.com", "release-assets.githubusercontent.com",
                  "objects.githubusercontent.com"}


def supported_runtime() -> None:
    machine = platform.machine().lower()
    system = platform.system()
    supported = (
        system == "Windows" and machine in ("amd64", "x86_64")
        or system == "Darwin" and machine in ("x86_64", "arm64")
        or system == "Linux" and machine in ("x86_64", "aarch64", "arm64")
        and platform.libc_ver()[0] == "glibc"
    )
    if (sys.implementation.name != "cpython" or sys.version_info[:2] != (3, 11)
            or not supported):
        raise ValueError("setup requires CPython 3.11 on supported glibc Linux, "
                         "macOS or Windows x86-64; see docs/VERIFIED-SETUP.md")


def runtime_directory(path: Path) -> Path:
    path = path.expanduser().absolute()
    if linked(path):
        raise ValueError("runtime directory must not be a symlink or junction")
    real_directory(path.parent, "runtime parent")
    canonical = path.parent.resolve(strict=True) / path.name
    if canonical == ROOT or canonical.is_relative_to(ROOT) or ROOT.is_relative_to(canonical):
        raise ValueError("runtime must be separate from the application tree")
    # Path.absolute() retains "..". Checking its raw parents would count the
    # application lock as an ancestor of a sibling named ../oee-runtime.
    # Keep the resolved location independent of lexical normalization for links.
    requested = Path(os.path.abspath(path))
    # Inspect both the normalized spelling and its resolved location before
    # creating anything. Even a malformed or dangling linked lock marks an
    # identifiable learner directory; do not parse or follow its contents.
    for location in dict.fromkeys((requested, canonical, *requested.parents, *canonical.parents)):
        try:
            (location / "oee-curriculum.lock.json").lstat()
        except FileNotFoundError:
            continue
        raise ValueError("runtime must not be inside an identifiable learner workspace; "
                         "choose a separate sibling directory")
    path.mkdir(mode=0o700, exist_ok=True)
    real_directory(path, "runtime directory")
    if exists(path / LAST) and (linked(path / LAST) or not (path / LAST).is_file()):
        raise ValueError("invalid runtime preference file")
    if any(entry.name not in ("assets", "venv", "store", LAST) for entry in path.iterdir()):
        raise ValueError("runtime must be a dedicated directory; move unrelated files "
                         "or inspect and remove interrupted setup staging before retrying")
    return canonical


def trusted_url(url: str) -> None:
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname not in DOWNLOAD_HOSTS
            or parsed.username is not None or parsed.password is not None
            or parsed.port not in (None, 443)):
        raise ValueError("unexpected official asset download destination")


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        trusted_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_asset(url: str, destination: Path, size: int, digest: str) -> None:
    """Stream only the pinned number of bytes and verify before publication."""
    trusted_url(url)
    opener = build_opener(OfficialRedirect())
    with opener.open(Request(url, headers={"User-Agent": "OEE-Workspace-Setup"}),
                     timeout=60) as response:
        trusted_url(response.geturl())
        data = response.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("official asset size or SHA-256 mismatch: " + destination.name)
    with destination.open("xb") as stream:
        stream.write(data)


def run_python(python: Path, *args: str) -> None:
    # No shell, user-supplied commands, learner cwd or ambient pip config.
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("PIP_")}
    env["PIP_CONFIG_FILE"] = os.devnull
    subprocess.run([str(python), "-I", *args], cwd=ROOT, env=env,
                   check=True, timeout=600)


def pip(python: Path, *args: str) -> None:
    run_python(python, "-m", "pip", "--isolated", "--disable-pip-version-check",
               "--no-cache-dir", *args)


def verify_assets(assets: Path) -> None:
    real_directory(assets, "official assets directory")
    real_directory(assets / "wheels", "dependency wheels directory")
    for name in INSTALLER["asset_specs"]():
        if linked(assets / name):
            raise ValueError("linked official asset: " + name)
    INSTALLER["validate_lock"](ROOT / "oee-curriculum.lock.json")
    INSTALLER["read_and_hash_assets"](assets)
    wheels = list((assets / "wheels").iterdir())
    if not wheels or any(linked(path) or not path.is_file() or path.suffix != ".whl"
                         for path in wheels):
        raise ValueError("dependency wheel directory is missing or unsafe")
    # Use pip's own compatible-wheel selection and the same reviewed hash
    # requirements as installation. A fresh destination prevents a prior
    # download from satisfying the check. Never repair or fetch a cache here.
    with tempfile.TemporaryDirectory(prefix="oee-wheel-check-") as directory:
        pip(Path(sys.executable), "download", "--no-index",
            "--find-links", str(assets / "wheels"), "--only-binary=:all:",
            "--require-hashes", "--no-deps", "-r", str(REQUIREMENTS),
            "--dest", directory)


def acquire(runtime: Path) -> Path:
    assets = runtime / "assets"
    if exists(assets):
        verify_assets(assets)
        return assets
    selection = INSTALLER["software_selection"]()["selection"]()
    software = INSTALLER["software_selection"]()["software_assets"](selection)
    with tempfile.TemporaryDirectory(prefix=".oee-stage-", dir=runtime) as folder:
        stage = Path(folder)
        staged = stage / "assets"
        staged.mkdir()
        for name, (size, digest) in INSTALLER["asset_specs"]().items():
            tag = ("toolkit-v" + selection["toolVersion"] if name in software
                   else "curriculum-" + INSTALLER["RELEASE_ID"])
            download_asset(f"{RELEASE_URL}/{tag}/{name}", staged / name, size, digest)
        # Explicit network setup only; every wheel must match the reviewed pins.
        wheels = staged / "wheels"
        wheels.mkdir()
        pip(Path(sys.executable), "download", "--only-binary=:all:", "--require-hashes",
            "--no-deps", "--index-url", "https://pypi.org/simple", "-r", str(REQUIREMENTS),
            "--dest", str(wheels))
        verify_assets(staged)
        publish(runtime, stage, [Path("assets")])
    return assets


def environment_python(environment: Path) -> Path:
    return environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install_runtime(runtime: Path) -> Path:
    """Install only from local checked assets into a new dedicated environment."""
    assets = runtime / "assets"
    verify_assets(assets)
    environment = runtime / "venv"
    if exists(environment):
        raise ValueError("runtime venv already exists; preserve assets/store and "
                         "use the existing environment or explicitly remove it to repair")
    store = runtime / "store"
    if exists(store):
        real_directory(store, "verified curriculum store")
    environment.mkdir(mode=0o700)
    try:
        # Link rather than copy the interpreter on POSIX, as `python -m venv` does.
        # A copied relocatable interpreter (such as uv-managed CPython, typically
        # reached through a ~/.local/bin shim) cannot find its standard library
        # from the copy, so ensurepip fails. Windows keeps copies as before.
        venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(environment)
        python = environment_python(environment)
        pip(python, "install", "--no-index", "--find-links", str(assets / "wheels"),
            "--only-binary=:all:", "--require-hashes", "--no-deps", "-r", str(REQUIREMENTS))
        version = INSTALLER["software_selection"]()["selection"]()["toolVersion"]
        pip(python, "install", "--no-index", "--no-deps",
            str(assets / f"oee_toolkit-{version}-py3-none-any.whl"))
        pip(python, "check")
        # Reuse the canonical isolated verifier, including steward fingerprint
        # and detached Ed25519 signature, before touching the verified store.
        run_python(python, str(ROOT / "scripts/install-official-curriculum.py"),
                   "--artifacts", str(assets), "--lock",
                   str(ROOT / "oee-curriculum.lock.json"), "--store", str(store))
        COMMAND["install_command"](environment, python, ROOT)
    except BaseException:
        # Only this invocation's newly created environment is removed.
        # The asset cache and installed releases are never rolled back.
        shutil.rmtree(environment)
        raise
    return python


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=ROOT.parent / "oee-runtime",
                        help="runtime directory (default: oee-runtime beside the application)")
    parser.add_argument("--mode", choices=("setup", "acquire", "install"), default="setup",
                        help="setup/acquire explicitly use network; install is offline")
    parser.add_argument("--add-to-path", action="store_true",
                        help="add the command directory to your Bash/Zsh profile or Windows user Path")
    args = parser.parse_args(argv)
    if args.add_to_path and args.mode == "acquire":
        parser.error("--add-to-path requires installation")
    try:
        if not sys.flags.isolated:
            raise ValueError("run this setup script with python -I")
        supported_runtime()
        INSTALLER["validate_lock"](ROOT / "oee-curriculum.lock.json")
        runtime = runtime_directory(args.runtime)
        if args.mode in ("setup", "acquire"):
            acquire(runtime)
            print("Official asset cache acquired or already verified.")
        if args.mode in ("setup", "install"):
            python = install_runtime(runtime)
            print(f"Verified runtime installed: {runtime}")
            print(f"Python executable: {python}")
            commands = runtime / "venv" / "commands"
            print(f"Workspace command directory: {commands}")
            if args.add_to_path:
                try:
                    COMMAND["add_to_path"](commands)
                except (OSError, ValueError) as exc:
                    print(f"Runtime installed, but PATH setup failed: {exc}", file=sys.stderr)
                    print("See docs/VERIFIED-SETUP.md to use the installed command.", file=sys.stderr)
                    return 3
            else:
                print("Add this directory to PATH or use the full command path.")
    except (OSError, ValueError, PublicationError, subprocess.SubprocessError) as exc:
        print("Workspace setup rejected: " + str(exc), file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("Workspace setup interrupted; existing assets and learner work preserved.",
              file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
