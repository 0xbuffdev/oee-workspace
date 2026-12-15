# Install and run Workspace

For your first session, follow [Get started](../README.md#get-started). If your study computer has no internet connection, you can [prepare the files on another computer](#offline-acquisition-and-installation). If Workspace is already installed, [open a session](#open-a-local-session) or [troubleshoot a problem](#if-you-get-stuck).

## What you need

You need a browser and Python 3.11 (CPython). Workspace uses `venv` to keep its software separate from your other programs and `pip` to install the packages it needs.

A terminal is a window where you type commands. Open PowerShell on Windows or Terminal on Linux or macOS. Run the check for your system and press Enter.

| System | Check Python | If you need Python 3.11 |
| --- | --- | --- |
| Windows | `py -3.11 --version` | Get the [Python install manager](https://www.python.org/downloads/windows/). Open a new PowerShell window and run `py install 3.11` with the manager. |
| Linux or macOS | `python3.11 --version` | If your package manager offers Python 3.11, install it there. Another option is to [install uv](https://docs.astral.sh/uv/getting-started/installation/), then run [`uv python install 3.11`](https://docs.astral.sh/uv/guides/install-python/). |

The version should start with `Python 3.11` followed by a dot and a number. If you just installed Python, open a new terminal and check again. Some Linux distributions package `venv` and `pip` separately. If either is missing, install the matching package for Python 3.11.

### Supported computers

| System | Processor |
| --- | --- |
| Windows | x86-64 |
| Linux with glibc | x86-64 or ARM64 |
| macOS | Intel or Apple silicon |

Automated tests cover one processor type per system. Setup needs prebuilt Python packages (wheels) for your computer. Windows on ARM64, Linux distributions that use musl and Python versions other than 3.11 are unsupported.

## Open a terminal in Downloads

Save `oee-workspace-setup.pyz` in your Downloads folder. Keep the filename and extension as they are. If you saved it elsewhere, use that folder in the steps below.

- On Windows, open **Downloads** in File Explorer. Click the address bar, type `powershell` and press Enter. Run `dir` to list the files.
- On Linux or macOS, open Terminal, type `cd ~/Downloads` and press Enter. Run `ls` to list the files.

Look for `oee-workspace-setup.pyz` in the list before continuing. The GitHub source ZIP doesn't contain a ready-to-run installer. If you only have that ZIP, [check where to get the installer](../README.md#install-once).

## Check the installer

Before running the installer, check that you have the file you expected. A SHA-256 checksum is a string of 64 letters and numbers calculated from the file.

For a [practice session](NOVICE-PROTOCOL.md), ask the person running it for the checksum or have them verify your copy with you. For a published installer, use a release record you can verify independently. Someone who replaces a download could also change a checksum posted alongside it.

Run the command for your system in the folder that contains the installer.

| System | Command in the download folder |
| --- | --- |
| Windows PowerShell | `Get-FileHash .\oee-workspace-setup.pyz -Algorithm SHA256` |
| Linux | `sha256sum oee-workspace-setup.pyz` |
| macOS | `shasum -a 256 oee-workspace-setup.pyz` |

Compare all 64 characters with the checksum you received. Uppercase and lowercase letters count as a match. **Stop if you can't verify the checksum or if it differs.** Ask for a verified copy before proceeding.

## Install from one file

While online, run [the command for your system](../README.md#install-once) in the same terminal. If Windows associates `.pyz` files with CPython 3.11, you can also open the verified installer by double-clicking it. Use PowerShell to see errors if a window closes. The terminal command selects the right interpreter explicitly.

Wait for **Workspace is ready**. Setup downloads six release files and the Python packages it needs, [verifies the curriculum and software](OEE-RELEASE-TRUST.md) and runs an offline check called `doctor`. Keep Python 3.11 installed in the same location. You can delete the downloaded installer after setup.

### Answer the setup prompts

Press Enter at each prompt to accept the defaults. Type `n` and press Enter to decline a choice.

1. **Add oee-workspace to your user PATH** lets your terminal find the command from any folder. PATH is the list of folders it searches. Setup updates your Windows user Path, `.zshrc` for Zsh, or the Bash startup file (`.bashrc` on Linux and `.bash_profile` on macOS). If you decline, use a [temporary PATH](#use-a-temporary-path).
2. **Add OEE Workspace to your applications menu and Desktop** creates a shortcut to the `oee-workspace` command. Windows gets it in the Start menu, Linux in the applications menu, and macOS as `OEE Workspace.app` in your Applications folder inside your home folder, so no administrator rights are needed. Double-clicking the macOS app opens a Terminal window running the command, because the session needs a terminal for its Workspace URL and one-time code. Windows and Linux also get a copy on the Desktop when a Desktop folder exists. Updates replace the command the shortcut points to, so the shortcut keeps working. When you uninstall Workspace, Setup removes the shortcut only if it is unchanged since installation; a shortcut you edited stays in place.
3. **Open Workspace now** starts the [first session](../README.md#open-workspace-in-your-browser). If you answer no, run `oee-workspace` when you're ready. After a PATH change, open a new terminal on Linux or macOS. On Windows, sign out and back in or use a temporary PATH.

For an unattended installation, choose `--add-to-path` or `--no-add-to-path` and `--create-shortcut` or `--no-create-shortcut`, and include `--no-launch`. Setup skips the prompts when it has no interactive input.

### Where the files go

Workspace keeps the application in `.oee-workspace` under your home folder. Choose a separate study folder such as `~/my-study` for your work. You can find your study folder under **Home → Workspace settings**.

| Inside the installation | Purpose |
| --- | --- |
| `bin/` | The command your terminal finds |
| `build-…/app/` | Workspace code, templates, catalog, notices and locks |
| `build-…/runtime/` | The isolated Python environment, checked downloads in `assets/` and signed curriculum in `store/` |
| `build-…/runtime/last-workspace.json` | Path to the last study folder you opened successfully |
| `build-…/setup.pyz` and `inventory.json` | The installer used for repairs and the list of installed files |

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

Look for a path inside `.oee-workspace/bin` under your home folder and the message `OEE Workspace doctor: passed (offline)`. Run `oee-workspace` in this same window. The PATH change lasts until you close it.

## Offline acquisition and installation

Both computers need Python 3.11. Use a connected computer with the same operating system and processor type as the study computer. [Verify the installer](#check-the-installer) on both computers.

On Windows, replace `python3.11` with `py -3.11` in both commands below.

### On the computer with internet access

Open a terminal in the folder that contains the installer. The next command downloads the files into a new folder named `offline-kit`. If that name is already in use, choose a new name and use it in both commands.

```sh
python3.11 -I oee-workspace-setup.pyz --acquire offline-kit
```

Copy the installer and the entire `offline-kit` folder to the study computer, for example on a USB drive.

### On the study computer

Keep the installer and `offline-kit` side by side. Open a terminal in the folder that contains both. After checking the installer, run this command.

```sh
python3.11 -I oee-workspace-setup.pyz --offline offline-kit/assets
```

The offline installer checks the files again. When you see **Workspace is ready**, [answer the setup prompts](#answer-the-setup-prompts). If a wheel or release file is missing, incompatible or damaged, it stops without downloading replacements.

## Open a local session

Run `oee-workspace` from a terminal. If Workspace remembers a folder, it opens that folder. Otherwise, enter `1` to create a folder or `2` to open an existing one. At the next prompt, type the path without quotes or press Enter to use the default `~/OEE Study` folder (created on a first run, reopened afterwards). To cancel, leave the first prompt blank and press Enter.

To choose a specific folder, use one of these commands. On the command line, put quotes around paths with spaces. A relative path starts in the current directory.

```sh
oee-workspace create "~/My study"
oee-workspace open "~/My study"
```

Use `create` once. It verifies the source and writes a new folder with its curriculum lock. Use `open` to switch folders. It checks the lock before starting the session. A missing or conflicting lock stops the launch. Check the path and restore the original folder from backup if needed.

Keep the terminal open. It shows a **Workspace URL** beginning with `http://127.0.0.1` and a **One-time Workspace code**. That address opens a page on your own computer. Enter the code in the browser within five minutes and choose **Open Workspace**. Keep the address and code private.

Use **Home → Workspace settings** to check the folder, curriculum release and manifest digest, change the theme or select **Stop Workspace**. Ctrl+C in the terminal also stops the server. Closing a browser tab can leave the server running.

The next `oee-workspace` launch reopens the last folder. If you moved it, use `oee-workspace open PATH`. Replace `PATH` with the new location. To clear the remembered location, stop Workspace and remove only `last-workspace.json` from the [runtime folder](#where-the-files-go).

## If you get stuck

| What you see | What to do |
| --- | --- |
| The terminal can't find `py` or `python3.11` | [Check Python 3.11](#what-you-need) and open a new terminal. |
| Python can't open `oee-workspace-setup.pyz` | [Check the folder and filename](#open-a-terminal-in-downloads). Your browser may have renamed a second download. |
| `Already installed` | Start with `oee-workspace`. Use [repair](#repair-the-installation) if the installation is broken or [update](#update-workspace) for a new installer. |
| `oee-workspace` is unknown or gives “command not found” | [Set PATH in this terminal](#use-a-temporary-path), then try again. |
| The study folder already exists | Use `oee-workspace open "~/my-study"` if that's your Workspace folder. Otherwise choose a new folder name. |
| The folder has no curriculum lock | Look for the study folder containing `oee-curriculum.lock.json`. Keep the original lock with your work. |

### If the browser won't open or the code expires

Copy the full **Workspace URL** from the running terminal into your browser. Use the code from that same window. Each session has its own address and code.

If you see **Session unavailable**, save any unsaved text elsewhere. Press Ctrl+C in the Workspace terminal, run `oee-workspace` again and use the new address and code. Do the same if you want to switch browsers.

## Back up and recover your work

Stop Workspace and copy your entire study folder, including hidden files, to a private location. Check a restored copy with `oee-workspace open PATH --no-browser`. Replace `PATH` with the location of the restored folder. This checks the folder and curriculum without starting a session or changing the remembered path. It doesn't inspect every note or attempt.

### Recover a note after an interrupted save

If Workspace shows unsaved text, copy it somewhere safe before reopening the note. A second edit may have changed the file while you were typing.

1. Stop all sessions that use this study folder.
2. In your file manager, show hidden files and open `notes/.oee-note-saves/`. Find the folder named after your note and open the folder for the time of the save.
3. Compare the current note with `draft.md` (what you submitted) and `previous.md` (the earlier version). If the save stopped before Workspace moved the original, you may see only the draft.
4. Copy the text you want into a new Markdown file or merge it into your note. Keep the saved copies until you've checked the result.

## Local HTTP boundary

Each launch starts a server on `127.0.0.1` with its own port and credentials. The server accepts one request at a time and limits each connection to one request. It checks the Host on every routed request and the Origin on every POST.

The browser sends the one-time code in the body of a POST. After pairing, the server sets an HttpOnly, SameSite cookie for this session's path. Each write needs that cookie and a separate form token. Responses disable caching and cross-origin referrers. The content policy allows local forms, the Workspace stylesheet, and the same-origin Workspace script with its page fetches to this server. That script only swaps server-rendered pages in place and shows a delayed loading indicator for slower requests; with JavaScript disabled, links and forms still work as full page loads.

Collaboration does not change this boundary. The local server still binds `127.0.0.1` only and guests never receive its session cookie or form token. If — and only if — you start a collaboration session (`oee-workspace share` or **Start collaboration**), the host application opens one outbound TLS connection to the relay named in the panel; guests talk only to that relay. Stopping the local session ends the room. A session that never starts collaboration makes no outbound connection, and a relay failure never blocks or alters local study.

The browser edits one Markdown file at a time under `notes/`. Workspace refuses to replace a file when creating a new one. Before saving changes to a note, topic or attempt, it checks the version you saw. Stop each session separately.

Use a trusted account and browser. Another process on the same computer may be able to read terminal output, inspect browser memory or change your files directly.

## Repair the installation

Stop all Workspace sessions first. Run `oee-workspace setup` to rebuild from the local installer and cached files. If the cache is damaged, connect to the internet and run `oee-workspace setup --online` to download a fresh copy. You can answer the PATH prompt again.

If the terminal can't find Workspace, try the [temporary PATH](#use-a-temporary-path). If you moved or removed Python, restore it to its original location.

If setup stopped halfway, first make sure all Workspace sessions and installers have closed. A folder called `.installing` or a file beginning with `.session-` can indicate a process is still running. Remove a leftover marker only after you've confirmed that the process has ended. If an unsuccessful first installation left unexpected files, move the installation directory aside before retrying. Keep your study folder intact.

## Update Workspace

Workspace only checks for a replacement when you supply one. Save the new installer and [check its SHA-256](#check-the-installer). Stop all sessions and run `oee-workspace update` from the folder containing the new installer.

1. At **New installer path**, enter `oee-workspace-setup.pyz`.
2. At **SHA-256 from the trusted release record**, paste the approved 64-character checksum.

For an offline update, use a matching [offline kit](#offline-acquisition-and-installation) and replace `SHA256` below with the actual checksum.

```sh
oee-workspace update oee-workspace-setup.pyz --sha256 SHA256 --offline offline-kit/assets
```

Workspace verifies the staged copy before using it. Installation and repair build a fresh environment and run offline diagnostics before switching the command. If verification fails, the current command still works. Updates cannot switch your curriculum. Your files and last folder selection stay in place.

## Uninstall

Stop all sessions, run `oee-workspace uninstall` and confirm removal. Unattended removal requires `--yes`. The command removes the installed files and the PATH entry it added. If it reports that the profile changed, inspect that file and remove only the Workspace line. Refresh the terminal after removal.

Workspace leaves your study folders, backups, downloaded installer and any separately prepared offline kit alone. Review any changed or additional files that setup reports keeping.

For persistent errors, [report the problem](https://github.com/0xbuffdev/oee-workspace/issues) with your operating system, Python version and the error text. Remove personal paths, codes and private data first.
