# Verified setup and launcher prototype

This is the WS-I17 engineering prototype, not a published installer or a
working browser application. Use a reviewed Workspace source ZIP extracted
into a dedicated application folder. Obtain that ZIP from a trusted reviewed
revision; the setup does not authenticate its own application code. Keep
personal learner folders separate. Use a dedicated sibling runtime directory,
never a directory inside learner work. Setup rejects ancestors containing
an `oee-curriculum.lock.json` entry, even if malformed or linked. Lockless
learner folders cannot be identified reliably, so choose their sibling
location explicitly. No Git, account or GitHub CLI is required.

## Normal setup

Install CPython 3.11 with its standard virtual environment and pip modules.
On some Linux distributions the Python venv and pip packages are separate.
Reviewed binary-wheel coverage is glibc Linux and macOS x86-64/ARM64, and
Windows x86-64. Other interpreters, musl Linux and Windows ARM64 are not
supported by this prototype. CI exercises the runner architectures, not
every listed architecture.

From the extracted application folder run:

```sh
python -I scripts/setup-workspace.py --runtime ../oee-runtime
```

On Windows use `py -3.11` in place of `python` if necessary. The explicitly
requested setup downloads the six selected release assets and hash-pinned
binary dependency wheels, then installs from disk into its own environment.
It uses the existing software lock, installer, archive hashes and steward
fingerprint; no new trust anchor, Git checkout or remote latest selection.
No source distribution is executed. No learner folder is read by setup.

The runtime directory contains:

- `assets/`: six checked official release assets and `wheels/`.
- `venv/`: isolated Python environment with pip and the approved software.
- `store/`: verified installed curriculum, addressed by manifest digest.

## Offline acquisition and installation

On a connected machine with the same supported OS, architecture and CPython
version as the target, acquire only:

```sh
python -I scripts/setup-workspace.py --runtime ../oee-runtime --mode acquire
```

Copy the entire `assets/` directory to a fresh runtime directory on the
offline machine, along with the same reviewed application source ZIP.
From the application folder:

```sh
python -I scripts/setup-workspace.py --runtime ../oee-runtime --mode install
```

The offline mode uses local wheels, no index and the reviewed dependency
hashes. The canonical installer verifies the key fingerprint and signature
before installing the source. A missing or altered asset fails closed.
Acquisition stages downloads before publishing the cache. An existing cache
is never silently replaced. Acquisition (including reuse of an existing
cache) checks that all required compatible dependency wheels match the
reviewed hashes using offline pip resolution in a temporary directory.
Installation independently repeats the dependency hash checks. Missing,
corrupted or incompatible cached wheels fail without fetching replacements.

## Prototype launch

From the application folder on Linux/macOS:

```sh
../oee-runtime/venv/bin/python -m oee_workspace open --prototype --runtime ../oee-runtime --dest ../my-study --create
```

On Windows PowerShell:

```powershell
..\oee-runtime\venv\Scripts\python.exe -m oee_workspace open --prototype --runtime ../oee-runtime --dest ../my-study --create
```

Remove `--create` to select an existing learner directory. The parent of a
new learner folder must exist. The prototype verifies the approved source
before creating a folder containing only the selected lock. Selecting an
existing folder is read-only; an incompatible lock is rejected. An ordinary
folder without a lock can be selected with the application's reviewed lock.
Neither setup nor launch can use the application/runtime as learner data.

The command reports the verified root and release; it does not start a
server, claim to open a browser or publish a URL. The launch operation has
a trusted local transport seam tested using a stub, including browser failure
and the exact loopback URL fallback. WS-I20 provides the actual protected
listener, session bootstrap and lifecycle; WS-I21 integrates the UI and
WS-I23 observes novice installation and use. Until then, use the existing
CLI (with `--store ../oee-runtime/store` and the selected learner `--dest`)
or ordinary Markdown files. If the existing folder has no curriculum lock,
also pass `--lock ./oee-curriculum.lock.json` to source-dependent CLI
commands. The [manual setup](CLI-SETUP.md) remains valid.

## Repair and uninstall

A download interrupted before publication leaves no usable partial cache;
an abrupt process kill can leave an isolated staging directory. Inspect
and remove only that staging directory before retrying. Do not bypass
hash checks or replace the existing verified source. If a cached asset is
damaged, move the cache aside and acquire a fresh one explicitly.

The installer refuses an existing environment rather than mutate it.
For repair, close any Workspace process, remove only the runtime's
`venv/` directory after confirming its location, then run offline install
again. An ordinary failed installation removes its newly created environment;
an abrupt termination may require this manual repair. Keep verified assets
and store for repair and offline use. To uninstall, remove the dedicated
application and runtime directories after confirming they contain no learner
files. Never remove a learner directory as part of software uninstall.

## Distribution decision

| Approach | Prerequisites and cost |
| --- | --- |
| Reviewed source ZIP + CPython 3.11 | Existing approved wheel/sdist, three hash-pinned verification dependencies, standard venv/pip and browser; one explicit setup command, offline cache, no packaging build pipeline |
| Bundled native runtime or desktop executable | Per-OS/architecture build, signing/notarization, runtime security updates and larger distributions; no demonstrated need at this stage |

Choose the source ZIP and dedicated Python runtime for the prototype.
No new third-party runtime dependency is added beyond the existing Toolkit,
cryptography, cffi and pycparser selection. The standard library supplies
acquisition and launcher primitives. A published package/console script,
bundled runtime, actual HTTP server, browser lifecycle and distribution
signing require later review. The eventual normal launch spelling remains
subject to the WS-I20/WS-I21 integration decision. No auto-update, hidden
network activity, remote UI, separate frontend or account is added.

The official smoke workflow exercises fresh installation from fixed releases,
offline install from the acquired cache, and the create/open prototype on
Linux, Windows and macOS. Mocked negative tests exercise partial or
tampered downloads, existing caches, interruption and loopback fallback.
Actual workflow results and maintainer review are separate from this design.
