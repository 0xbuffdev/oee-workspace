# Install and run Workspace

For your first session, follow [Get started](../README.md#get-started). If the computer you study on has no internet connection, [prepare the files on another computer](#offline-acquisition-and-installation).

## What you need

Use CPython 3.11 with `venv` and `pip`, a browser and a terminal. Some Linux distributions package `venv` and `pip` separately. The installer needs prebuilt Python packages, also called wheels, for your system.

| System | Processor |
| --- | --- |
| Windows | x86-64 |
| Linux with glibc | x86-64 or ARM64 |
| macOS | Intel or Apple silicon |

We run automated tests on Windows, Linux and macOS. They cover one processor type per system. The installer doesn't support Windows ARM64, Linux distributions that use musl, or other Python versions.

## Check the installer

A SHA-256 checksum identifies the exact file you downloaded. During a trial, ask the person who verified your copy of `oee-workspace-setup.pyz` for its checksum. They can also check the file for you before handing it over. For a published installer, get the checksum from a release record you can verify independently. Anyone who replaces a download can also replace a checksum posted beside it.

Open a terminal in the download folder and run the command for your system. Compare all 64 characters with the checksum you received. Uppercase and lowercase letters mean the same thing. If the checksum is missing or differs, stop before running the file.

| System | Command in the download folder |
| --- | --- |
| Windows PowerShell | `Get-FileHash .\oee-workspace-setup.pyz -Algorithm SHA256` |
| Linux | `sha256sum oee-workspace-setup.pyz` |
| macOS | `shasum -a 256 oee-workspace-setup.pyz` |

## Install from one file

Use [the command for your system](../README.md#install-once). If Windows associates `.pyz` files with CPython 3.11, you can also open the verified installer by double-clicking it. Use PowerShell to see errors if a window closes. The terminal command selects the right interpreter explicitly.

Setup puts the application in `.oee-workspace` under your home folder. It downloads six release files and the dependency wheels. It checks [the approved hashes, steward key and signature](OEE-RELEASE-TRUST.md) and runs `doctor` offline before making the new command available. Keep Python 3.11 installed in the same location. You can delete the original download.

| Inside the installation | Purpose |
| --- | --- |
| `bin/` | The command your terminal finds |
| `build-…/app/` | Workspace code, templates, catalog, notices and locks |
| `build-…/runtime/` | The isolated Python environment, checked downloads in `assets/` and signed curriculum in `store/` |
| `build-…/runtime/last-workspace.json` | Path to the last study folder you opened successfully |
| `build-…/setup.pyz` and `inventory.json` | The installer used for repairs and the list of installed files |

### Answer the setup prompts

1. PATH is the list of folders your terminal searches for commands. Say yes to add the Workspace command folder. Setup updates your Windows user Path, `.zshrc` for Zsh, or the Bash startup file (`.bashrc` on Linux and `.bash_profile` on macOS). If you decline, you can still use a [temporary PATH](#use-a-temporary-path).
2. Choose **Open Workspace now** to start your first session immediately. To use the command later, open a new terminal on Linux or macOS. On Windows, sign out and back in.

For an unattended installation, choose `--add-to-path` or `--no-add-to-path` and include `--no-launch`. Setup skips both prompts when it has no interactive input.

## Use a temporary PATH

If your terminal can't find the command or you left your profile unchanged, run the following in the terminal you want to use.

### Windows PowerShell

```powershell
$env:Path = "$HOME\.oee-workspace\bin;$env:Path"
Get-Command oee-workspace
oee-workspace doctor
```

### Linux or macOS

```sh
export PATH="$HOME/.oee-workspace/bin:$PATH"
command -v oee-workspace
oee-workspace doctor
```

Check that the reported path points inside your home folder's `.oee-workspace/bin` directory. A different copy of the command earlier on PATH can take precedence.

## Offline acquisition and installation

Use a connected computer with the same operating system, processor architecture and Python version as the study computer. On Windows, use `py -3.11` in place of `python3.11`. Choose a new folder name for the cache.

```sh
python3.11 -I oee-workspace-setup.pyz --acquire offline-kit
```

Copy the installer and the entire `offline-kit` folder to the study computer. Verify the installer on that computer. From the folder containing both, run the following.

```sh
python3.11 -I oee-workspace-setup.pyz --offline offline-kit/assets
```

The offline installer checks the files again. If a wheel or release file is missing, incompatible or damaged, it stops without downloading replacements.

## Open a local session

Run `oee-workspace` from a terminal. If Workspace remembers a folder, it opens that folder. Otherwise, enter `1` to create a folder or `2` to open an existing one. At the next prompt, type the path without quotes. To cancel, leave the prompt blank and press Enter.

To choose a specific folder, use one of these commands. On the command line, put quotes around paths with spaces. A relative path starts in the current directory.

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

### Recover a note after an interrupted save

If Workspace shows unsaved text, copy it somewhere safe before reopening the note. A second edit may have changed the file while you were typing.

1. Stop all sessions that use this study folder.
2. In your file manager, show hidden files and open `notes/.oee-note-saves/`. Find the folder named after your note and open the folder for the time of the save.
3. Compare the current note with `draft.md` (what you submitted) and `previous.md` (the earlier version). If the save stopped before Workspace moved the original, you may see only the draft.
4. Copy the text you want into a new Markdown file or merge it into your note. Keep the saved copies until you've checked the result.

## Local HTTP boundary

Each launch starts a server on `127.0.0.1` with its own port and credentials. The server accepts one request at a time and limits each connection to one request. It checks the Host on every routed request and the Origin on every POST.

The browser sends the one-time code in the body of a POST. After pairing, the server sets an HttpOnly, SameSite cookie for this session's path. Each write needs that cookie and a separate form token. Responses disable caching and cross-origin referrers. The content policy allows local forms and the Workspace stylesheet.

The browser edits one Markdown file at a time under `notes/`. Workspace refuses to replace a file when creating a new one. Before saving changes to a note, topic or attempt, it checks the version you saw. Stop each session separately.

Use a trusted account and browser. Another process on the same computer may be able to read terminal output, inspect browser memory or change your files directly.

## Repair the installation

Stop all Workspace sessions first. Run `oee-workspace setup` to rebuild from the local installer and cached files. If the cache is damaged, connect to the internet and run `oee-workspace setup --online` to download a fresh copy. You can answer the PATH prompt again.

If the terminal can't find Workspace, try the [temporary PATH](#use-a-temporary-path). If you moved or removed Python, restore it to its original location.

If setup stopped halfway, first make sure all Workspace sessions and installers have closed. A folder called `.installing` or a file beginning with `.session-` can indicate a process is still running. Remove a leftover marker only after you've confirmed that the process has ended. If an unsuccessful first installation left unexpected files, move the installation directory aside before retrying. Keep your study folder intact.

## Update Workspace

There are no background update checks. Get the new installer and its independently approved SHA-256. Stop all sessions, run `oee-workspace update` and supply the file path and digest when prompted. For a local cache, use the following form with the actual digest in place of `SHA256`.

```sh
oee-workspace update oee-workspace-setup.pyz --sha256 SHA256 --offline offline-kit/assets
```

Workspace verifies the staged copy before using it. Installation and repair build a fresh environment and run offline diagnostics before switching the command. If verification fails, the current command still works. Updates cannot switch your curriculum. Your files and last folder selection stay in place.

## Uninstall

Stop all sessions, run `oee-workspace uninstall` and confirm removal. Unattended removal requires `--yes`. The command removes the installed files and the PATH entry it added. If it reports that the profile changed, inspect that file and remove only the Workspace line. Refresh the terminal after removal.

Workspace leaves your study folders, backups, downloaded installer and any separately prepared offline kit alone. Review any changed or additional files that setup reports keeping.

For persistent errors, [report the problem](https://github.com/0xbuffdev/oee-workspace/issues) with your operating system, Python version and the error text. Remove personal paths, codes and private data first.
