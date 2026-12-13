# Install and run Workspace

Follow the [first session walkthrough](../README.md#get-started) for a normal installation. This guide covers system requirements, offline setup, troubleshooting and recovery.

## Normal setup

Use CPython 3.11 with `venv` and `pip`, a browser and a terminal. Some Linux distributions package `venv` and `pip` separately. The installer accepts these systems when compatible dependency wheels are available.

| System | Processor |
| --- | --- |
| Windows | x86-64 |
| Linux with glibc | x86-64 or ARM64 |
| macOS | Intel or Apple silicon |

CI tests the available runner architecture for each system. We haven't tested every processor listed here. The installer excludes Windows ARM64, musl Linux and other Python versions.

Extract a trusted Workspace source ZIP into a folder you can keep. Setup needs permission to create `oee-runtime` beside it. To choose another location, add `--runtime PATH` to each setup command and adjust the paths below. The parent directory must exist. Keep the application, runtime and study folders separate.

Run one command from the application folder while online.

### Windows PowerShell

```powershell
py -3.11 -I scripts/setup-workspace.py --add-to-path
```

### Linux or macOS

```sh
python3.11 -I scripts/setup-workspace.py --add-to-path
```

Setup checks the six release files and dependency wheels against the [approved hashes](OEE-RELEASE-TRUST.md). It checks the steward's public key and signature before installing curriculum 2026.12.1. The application uses the following files in `oee-runtime`.

| Location | Purpose |
| --- | --- |
| `assets/` | Verified downloads, including the dependency wheels in `wheels/` |
| `venv/` | Isolated Python environment with Toolkit 0.3.0 and the signature verifier |
| `venv/commands/` | The `oee-workspace` launcher. It starts the private interpreter and loads the original application from any working directory. |
| `store/` | Installed curriculum, indexed by its manifest digest |
| `last-workspace.json` | Path of the last study folder whose browser session started successfully |

With `--add-to-path`, setup appends only the command directory to your Windows user Path, `.bashrc` on Linux with Bash, `.bash_profile` on macOS with Bash, or `.zshrc` with Zsh. Sign out and back in on Windows. On Linux or macOS, open a new terminal. To leave your profile unchanged, omit the flag.

## Use a temporary PATH

Run one of these from the application folder to enable the command in this
terminal. This also works immediately after opting into permanent setup.

### Temporary PATH in Windows PowerShell

```powershell
$Commands = (Resolve-Path ../oee-runtime/venv/commands).Path
$env:Path = "$Commands;$env:Path"
Get-Command oee-workspace
```

### Temporary PATH on Linux or macOS

```sh
commands=$(cd ../oee-runtime/venv/commands && pwd) && export PATH="$commands:$PATH"
command -v oee-workspace
```

Check that the path points to the installation you intend to use.
If you have several copies, use the full command path for each. From
the application folder this is `../oee-runtime/venv/commands/oee-workspace`
on Linux and macOS, or `..\oee-runtime\venv\commands\oee-workspace.cmd`
on Windows. Run `oee-workspace doctor` to verify the installation.
`oee-workspace --version` prints a short fingerprint of the Python CLI
source and the versions selected by the application locks.

## Offline acquisition and installation

On a connected computer with the same operating system, architecture and Python version as the study computer, run the acquisition step from the application folder. On Windows, substitute `py -3.11` for `python3.11` in both commands.

```sh
python3.11 -I scripts/setup-workspace.py --mode acquire
```

Transfer the same source ZIP and the entire `oee-runtime/assets/` folder to the offline computer. Extract the application beside `oee-runtime`. Check that the wheels are in `oee-runtime/assets/wheels/`. From the extracted application folder, run the installation step.

```sh
python3.11 -I scripts/setup-workspace.py --mode install --add-to-path
```

Installation checks the files again and uses only the local cache. If a wheel is missing, damaged or incompatible, setup stops. Check the platform and the transfer before downloading a fresh cache.

## Open a local session

Run `oee-workspace` from a terminal. Choose `1` for a new folder or `2` for a folder you created with Workspace. Enter a path without quotes at the prompt. Press Enter at the first prompt to cancel.

You can also name the folder on the command line. Quote paths with spaces. Relative paths start in the terminal's current directory.

```sh
oee-workspace create "~/My study"
oee-workspace open "~/My study"
```

Use `create` once. It verifies the source and writes a new folder with its curriculum lock. Use `open` to switch folders. It checks the lock before starting the session. A missing or conflicting lock stops the launch. Check the path and restore the original folder from backup if needed.

The terminal shows a local address and a one-time code. Open that address if the browser doesn't start. Enter the code within five minutes. Restart Workspace if the code expires or you want to pair a different browser. Keep the code private.

Use **Home → Workspace settings** to check the folder, curriculum release and manifest digest, change the theme or select **Stop Workspace**. Ctrl+C in the terminal also stops the server. Closing a browser tab can leave the server running.

The next `oee-workspace` launch resumes the last folder. If you moved it, use `oee-workspace open PATH`. To reset the choice, stop Workspace and remove only `last-workspace.json` from the runtime.

## Back up and recover your work

Stop Workspace and copy your entire study folder, including hidden files, to a private location. Check a restored copy with `oee-workspace open PATH --no-browser`. This checks the folder and source without starting a session or changing the remembered path. It doesn't inspect every note or attempt.

Browser edits retain the submitted text as `draft.md` and the displaced
file as `previous.md` in a timestamped save folder under
`notes/.oee-note-saves/<note filename>/`. A save interrupted before moving
the original may have only a draft. To recover, stop Workspace sessions
using this folder and open the recovery folder in your file manager. Show
hidden files if needed. Compare the saved versions and copy the text you
want into a new Markdown file, or merge it into the current note. Keep
the saved copies until you have finished recovering the text.

## Local HTTP boundary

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

- If the terminal can't find the command, try the [temporary PATH](#use-a-temporary-path) and check which installation the shell found. If you moved the application, restore its original location or install it in a fresh runtime.
- If a download stops, retry acquisition. Inspect any leftover staging folder before removing it. Move a damaged cache aside and acquire the files again. Keep all integrity checks enabled.
- Setup refuses to replace an existing `venv`. To repair it, stop Workspace and move just `venv` outside the runtime. Keep `assets` and `store` where they are. Repeat the offline installation.
- To undo `--add-to-path`, remove the command directory from your Windows user Path or the matching line ending in `# OEE Workspace` from the shell profile that setup named. Refresh your session.
- To uninstall, stop Workspace and undo the PATH change. Confirm that the application and runtime contain no personal files before removing those two folders. Keep your study folder and backup.

For persistent errors, [report the problem](https://github.com/0xbuffdev/oee-workspace/issues) with your operating system, Python version and the error text. Remove personal paths, codes and private data first.
