# Verified setup and local launcher

Use a reviewed Workspace source ZIP extracted into a dedicated application
folder. Obtain the ZIP from a trusted revision and verify that revision before
running the setup script. Keep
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

On Windows use `py -3.11` in place of `python` if necessary.

Setup uses [Toolkit 0.3.0 and curriculum 2026.12.1](OEE-RELEASE-TRUST.md).
Setup downloads the
six files for those versions and the dependency wheels, checks them against
the approved hashes and installs from disk. The installer checks the steward
key fingerprint and signature. Setup does not run source distributions,
check out Git repositories or read learner folders.

The runtime directory contains:

- `assets/`: six checked official release assets and `wheels/`.
- `venv/`: isolated Python environment with pip and the approved software.
- `store/`: verified installed curriculum, addressed by manifest digest.

## Keep studying on 2026.11.1

Check `releaseId` in your learner folder's `oee-curriculum.lock.json`.
For November work, reopen the folder with the original application and
runtime. Keep your lock, notes, reading plan, study state and attempts
together. If you need to reinstall, use the [November-compatible Workspace
source](https://github.com/0xbuffdev/oee-workspace/tree/e17e060d92f40b1ee84d96934255bc05270a9595)
and its [setup instructions](https://github.com/0xbuffdev/oee-workspace/blob/e17e060d92f40b1ee84d96934255bc05270a9595/docs/VERIFIED-SETUP.md)
in a separate directory. Open your existing folder without `--create`.

To try December, use a separate application copy, runtime and new learner
folder. If the launcher reports a lock conflict, check the folder and
runtime you selected. Leave the old lock in place. Twenty courses changed
required assessment IDs. Keep SEF1-AS3 evidence with November, even if
you also start a new SEF1-AS4 attempt in December.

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

## Open a local session

From the application folder on Linux or macOS, use:

```sh
../oee-runtime/venv/bin/python -m oee_workspace open --runtime ../oee-runtime --dest ../my-study --create
```

On Windows PowerShell:

```powershell
..\oee-runtime\venv\Scripts\python.exe -m oee_workspace open --runtime ../oee-runtime --dest ../my-study --create
```

Remove `--create` to select an existing learner directory. The parent of a
new learner folder must exist. The launcher verifies the approved source
before creating the new folder with its curriculum lock. Choose a learner
folder separate from the application and runtime. An existing folder with
a different curriculum lock needs its own supported installation.

Start the command in an interactive terminal. Enter the one-time code shown
there into the browser. If the default browser does not open, use the
printed local URL manually. An unused code expires after five minutes.
Restart the launcher to pair another browser. Open **Curriculum** to browse
programs and follow a course outline. Set a current topic to resume it from
**Home** next time. Topic pages show objectives, optional reviewed resources,
and a form for linking existing local work.

Use **Notes** to create and edit small UTF-8 Markdown files in `notes/`.
Course pages link to the published requirements before you start an
assessment attempt. Use **Evidence** to find recorded attempts and export
selected records to a new JSON file in `exports/`. Review the exported
text before sharing it. Canonical source and resource links require internet
access when opened. The local workflow uses the verified installed source.

Use **Workspace settings** on Home to see the selected folder, curriculum
release ID and manifest SHA-256, change the theme, or select **Stop Workspace**. Ctrl+C in the terminal also
closes the listener and invalidates the session.

For a backup, stop Workspace and copy the entire learner folder to your
backup location. Include its curriculum lock, local study state and evidence
folder. To check a restored copy, open that copy with `--dest` and the
installed runtime for the same release. You can read and edit your Markdown
files directly with a local editor.

Browser edits retain the submitted text as `draft.md` and the displaced
file as `previous.md` in a timestamped save folder under
`notes/.oee-note-saves/<note filename>/`. A save interrupted before moving
the original may have only a draft. To recover, stop Workspace sessions
using this folder and open the recovery folder in your file manager. Show
hidden files if needed. Compare the saved versions and copy the text you
want into a new Markdown file, or merge it into the current note. Keep
the saved copies until you have finished recovering the text.

Use `--prototype` to check the folder and source without starting the
listener. For CLI work, pass `--store ../oee-runtime/store` and the learner
`--dest`. For a folder without a curriculum lock, also pass
`--lock ./oee-curriculum.lock.json` to source-dependent commands. See the
[manual CLI setup](CLI-SETUP.md).

### Local HTTP boundary

The standard-library server binds to `127.0.0.1` on a fresh OS-assigned
port. It checks the exact Host on every routed request and the matching
Origin on every POST. The pairing code travels in the POST body. Pairing
sets an HttpOnly, SameSite session cookie scoped to a per-launch path.
The session cookie and a separate form token are required for every
write. Responses suppress caching and cross-origin referrers and apply a
content policy that allows same-origin forms and the local stylesheet.
Each connection serves one bounded request.

The server handles one request at a time. Browser note editing uses one
Markdown filename under the selected folder's `notes/` directory. New files
use no-clobber writes. Study, note and attempt edits check the version shown
in the form before saving. Each launch owns its
port and credentials. Stop each session from its browser page or terminal.
The session assumes a trusted OS account and browser. A local process
that can read terminal output, inspect browser memory or modify learner
files directly operates outside the HTTP session's protections.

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

Use the source ZIP and dedicated Python runtime. The standard library
supplies acquisition, browser launch and the HTTP listener. The approved
Toolkit, cryptography, cffi and pycparser remain the runtime dependencies.
WS-I23 owns novice and release verification.

The official smoke workflow exercises fresh installation from fixed releases,
offline install from the acquired cache, the launcher prototype and
loopback request checks on Linux, Windows and macOS. Tests cover failed
launch, request rejection, session shutdown and no-clobber note creation.
