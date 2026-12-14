<!-- markdownlint-disable MD041 -->
<img width="1800" height="298" alt="OEE Workspace banner" src="https://github.com/user-attachments/assets/137ba418-0429-418e-8e71-917bd008577f" />

# OEE Workspace

[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/christophersesugh)

Study [Open Engineering Education](https://github.com/0xbuffdev/open-engineering-education) in your browser. Workspace saves your place, notes and practice attempts in a folder on your computer. It's free to use. You don't need an account, Git or a paid textbook.

The [signed curriculum](https://github.com/0xbuffdev/open-engineering-education/releases/tag/curriculum-2026.12.1) includes 76 courses across five programs. After setup, you can study offline. Links to websites still need an internet connection.

## Get started

Already installed? Type `oee-workspace` in a terminal and press Enter. Workspace reopens your last study folder or [asks you to choose one](#open-workspace-in-your-browser). If your terminal can't find the command, [check your PATH](docs/VERIFIED-SETUP.md#use-a-temporary-path).

### Install once

Use the single file `oee-workspace-setup.pyz`. If you're joining a [practice session](docs/NOVICE-PROTOCOL.md), ask the person running it for a verified copy.

The [public releases](https://github.com/0xbuffdev/oee-workspace/releases) don't include the installer yet. You can [read the first course online](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) or [check the release status](docs/WORKSPACE-READINESS.md). Contributors can [build the installer from source](scripts/README.md#build-the-installer).

1. [Check that you have Python 3.11](docs/VERIFIED-SETUP.md#what-you-need) with `pip` and `venv`. You can keep other versions of Python installed.
2. Save the installer in **Downloads**. Leave it as a single file. [Open a terminal in that folder](docs/VERIFIED-SETUP.md#open-a-terminal-in-downloads) and [check the file](docs/VERIFIED-SETUP.md#check-the-installer).
3. Connect to the internet. Copy the command for your system into the terminal and press Enter. If your study computer is offline, use the [offline instructions](docs/VERIFIED-SETUP.md#offline-acquisition-and-installation) instead.

#### Windows PowerShell

```powershell
py -3.11 -I oee-workspace-setup.pyz
```

#### Linux or macOS

```sh
python3.11 -I oee-workspace-setup.pyz
```

Setup downloads and checks the curriculum. When you see **Workspace is ready**, press Enter at each question to accept the defaults.

- **Add oee-workspace to your user PATH** lets you start Workspace from any folder.
- **Add OEE Workspace to your Start/applications menu and Desktop** creates a shortcut to the `oee-workspace` command: the Start menu on Windows, the applications menu on Linux, and an `OEE Workspace.app` in your Applications folder on macOS. Windows and Linux also get a Desktop copy when a Desktop folder exists.
- **Open Workspace now** takes you straight to the study folder prompt.

Keep Python 3.11 installed. You can move or delete the downloaded installer. If you answered no to **Open Workspace now**, [start Workspace from the terminal](#stop-and-come-back-later).

### Open Workspace in your browser

1. At **Choose a study folder**, type `1` and press Enter to create a folder. Choose `2` if you want to open a folder you created with Workspace earlier.
2. At **Folder path (without quotes)**, press Enter to use the default `~/OEE Study` folder, or enter a new name such as `~/my-study` or the path to your existing study folder. The `~` stands for your home folder.
3. Leave the terminal open. It runs Workspace on your computer. If your browser doesn't open, copy the full **Workspace URL** from the terminal into the browser's address bar.
4. Copy the **One-time Workspace code** into the browser and choose **Open Workspace**. The code expires after five minutes. [Get a new code](docs/VERIFIED-SETUP.md#if-the-browser-wont-open-or-the-code-expires) if you need one.

### Try your first lesson

1. On **Home**, choose **Start SEF1 1.1** under **Where to start**.
2. Read the objective and choose **Set as current topic** to save your place. If you see “No public resource map” under the optional readings, continue with the [course text](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md).
3. Open **Notes** and choose **New note**. Enter `first.md` as the filename. In the text box, write a question such as “How can a computer store a number?” Choose **Create note**.
4. Choose **Link to SEF1 1.1**. Look for `notes/first.md` under **Linked local files** on the lesson page.
5. When you've studied the topic, choose **Record study activity**. Linking a note and recording activity are separate steps.

<img width="1899" height="978" alt="workspace" src="https://github.com/user-attachments/assets/2cbc4983-ec9c-4fc6-ae9f-c5092eed2f00" />

### Stop and come back later

Save any edits, then choose **Home → Workspace settings → Stop Workspace**. Closing the browser tab alone can leave Workspace running.

After installing for the first time, open a new terminal on Linux or macOS. On Windows, sign out and back in to refresh your user Path, or [use the command in your current terminal](docs/VERIFIED-SETUP.md#use-a-temporary-path).

To start another session, run this command from any folder.

```sh
oee-workspace
```

Workspace reopens your last study folder. Enter the new code in the browser. On **Home**, choose **Resume From Bits to Computers** to return to the lesson you saved. If you declined **Open Workspace now** during setup, the command takes you to the folder prompt first.

### Choose a course

Browse [curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum) and pick a course that fits your current experience.

- **Starting out?** Begin with [SEF1: Demystifying the Computer System](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) and follow the [Foundations study order](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/README.md).
- **Already an engineer?** Choose a course from [Application Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/APP), [Systems Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SYS), [AI Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/AI), or [Security Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEC). Check the course's prerequisites before starting.

The course outcomes describe what you'll learn to do. Each assessment explains how to show that you can do it. In SEF1, the final assessment asks you to connect a historical change to your own machine diagram or trace. You can study the course and record your work while the [optional reading plan](resources/README.md) awaits independent review.

## Find your work

Open **Home → Workspace settings** to see the full path to your study folder. Keep `oee-curriculum.lock.json` with your work. It tells Workspace which curriculum version you used. [Back up the entire folder](docs/VERIFIED-SETUP.md#back-up-and-recover-your-work) so you can restore everything together.

| I want to… | Where to start |
| --- | --- |
| Find my last topic | Choose **Home**. For a longer journal, copy the [progress log](progress.md). |
| Record an explanation | Use **Notes** or open the [notes guide](notes/README.md). |
| Organize practice | See [exercises](exercises/README.md), [labs](labs/README.md) and [projects](projects/README.md). |
| Document an assessment | Open the assessment in the course outline. Follow the [evidence guide](evidence/README.md) to record and export selected attempts. |

Workspace records what you did and any review you report. It cannot grade your work or issue a certificate.

## Use the terminal

For everyday study, `oee-workspace` is enough. Use these commands if you want to change folders or manage the installation.

| Command | Result |
| --- | --- |
| `oee-workspace` | Resume the last folder or choose one |
| `oee-workspace create "~/My study"` | Create a new study folder and open it |
| `oee-workspace open "~/My study"` | Switch to an existing study folder |
| `oee-workspace setup` | Repair an existing installation using files saved during setup |
| `oee-workspace update` | Install a [verified replacement](docs/VERIFIED-SETUP.md#update-workspace) you choose |
| `oee-workspace uninstall` | Remove the application after confirmation and keep your study folders |
| `oee-workspace doctor` | Check the installed curriculum offline |
| `oee-workspace --version` | Show the source build, Toolkit and curriculum versions |
| `oee-workspace --help` | List the commands |

See the [command guide](docs/CLI-SETUP.md) for course folders, notes and assessment records.

## Need help?

See the [setup guide](docs/VERIFIED-SETUP.md) or [look up a common problem](docs/VERIFIED-SETUP.md#if-you-get-stuck). For a bug, [open an issue](https://github.com/0xbuffdev/oee-workspace/issues) with your operating system, Workspace version and a short example. Leave out your local address, one-time code, private files and assessment records. [Report security concerns privately](SECURITY.md).

Read [CONTRIBUTING.md](CONTRIBUTING.md) to help improve Workspace. Send changes to lessons and assessment requirements to the [OEE curriculum repository](https://github.com/0xbuffdev/open-engineering-education).

## Support OEE

[GitHub Sponsors](https://github.com/sponsors/christophersesugh) helps fund maintenance of Workspace, its resources and the curriculum. Sponsorship is optional.
