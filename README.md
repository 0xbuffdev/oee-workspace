<!-- markdownlint-disable MD041 -->
<img width="1800" height="298" alt="OEE Workspace banner" src="https://github.com/user-attachments/assets/137ba418-0429-418e-8e71-917bd008577f" />

# OEE Workspace

[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/christophersesugh)

OEE Workspace lets you study [Open Engineering Education](https://github.com/0xbuffdev/open-engineering-education) in your browser and keep your work on your computer. Pick a lesson, take notes and link the files you made. When you come back, run `oee-workspace` to pick up where you left off.

The signed [December curriculum](https://github.com/0xbuffdev/open-engineering-education/releases/tag/curriculum-2026.12.1) includes 76 courses in five programs. You can study offline after setup. Links to websites need a connection. You can use Workspace for free without an account, Git or a paid textbook.

## Get started

### Install once

The single-file installer is [under review](docs/WORKSPACE-READINESS.md). The [published release](https://github.com/0xbuffdev/oee-workspace/releases) doesn't include it yet. If you're joining a [practice session](docs/NOVICE-PROTOCOL.md), use the file your facilitator verified. Contributors can [build it from reviewed source](scripts/README.md#build-the-installer).

1. Install CPython 3.11 with `pip` and `venv`. Check [supported systems](docs/VERIFIED-SETUP.md).
2. Save `oee-workspace-setup.pyz`. [Check the file](docs/VERIFIED-SETUP.md#check-the-installer) before running it.
3. Open a terminal in the download folder. While online, run the command for your system.

#### Windows PowerShell

```powershell
py -3.11 -I oee-workspace-setup.pyz
```

#### Linux or macOS

```sh
python3.11 -I oee-workspace-setup.pyz
```

Setup installs the application and signed curriculum in your home folder. Say yes to the PATH prompt to make `oee-workspace` available from any directory. Choose **Open Workspace now** to start immediately. You can move or delete the downloaded file after setup.

For your next session, open a new terminal on Linux or macOS. On Windows, sign out and back in to refresh your user Path. You can also [use the command in this terminal](docs/VERIFIED-SETUP.md#use-a-temporary-path).

### Open Workspace in your browser

If you skipped the launch offer or want to return later, run this from any folder.

```sh
oee-workspace
```

1. On your first run, enter `1` to create a study folder. At the next prompt, type `~/my-study` without quotes. Pick a new name if that folder exists. Keep your study folder outside the installation directory.
2. Enter the one-time code from the terminal in your browser. If the browser stays closed, open the local address printed in the terminal. Leave the terminal open.
3. Choose **Curriculum → SEF1 → From Bits to Computers**. Select **Set as current topic**.
4. Open **Notes**. Create `first.md` and write down one thing you understood or one question you still have. Back on the topic page, link `notes/first.md` to the lesson.
5. Go to **Home → Workspace settings → Stop Workspace**. Next time, run `oee-workspace` and choose **Resume**.

### Choose a course

Browse [curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum) and pick a course that fits your current experience.

- **Starting out?** Begin with [SEF1: Demystifying the Computer System](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) and follow the [Foundations study order](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/README.md).
- **Already an engineer?** Choose a course from [Application Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/APP), [Systems Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SYS), [AI Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/AI), or [Security Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEC). Check the course's prerequisites before starting.

Read the course outcomes and assessment requirements before starting. In SEF1, the final assessment asks you to connect a historical change to your own machine diagram or trace. The [optional reading plan](resources/README.md) still needs independent review. You can study the course and record your work while that review is open.

## Find your work

Your study folder holds the curriculum lock and the files you create. **Workspace settings** shows its location. To back it up, stop Workspace and copy the whole folder.

| I want to… | Where to start |
| --- | --- |
| Find my last topic | Choose **Home**. For a longer journal, copy the [progress log](progress.md). |
| Record an explanation | Use **Notes** or open the [notes guide](notes/README.md). |
| Organize practice | See [exercises](exercises/README.md), [labs](labs/README.md) and [projects](projects/README.md). |
| Document an assessment | Open the assessment in the course outline. Follow the [evidence guide](evidence/README.md) to record and export selected attempts. |

Workspace records what you did and any review you report. It cannot grade your work or issue a certificate.

## Use the terminal

| Command | Result |
| --- | --- |
| `oee-workspace` | Resume the last folder or choose one |
| `oee-workspace create "~/My study"` | Create a new study folder and open it |
| `oee-workspace open "~/My study"` | Switch to an existing study folder |
| `oee-workspace setup` | Rebuild the installation from its verified local files |
| `oee-workspace update` | Install a [verified replacement](docs/VERIFIED-SETUP.md#update-workspace) you choose |
| `oee-workspace uninstall` | Remove the application after confirmation and keep your study folders |
| `oee-workspace doctor` | Check the installed curriculum offline |
| `oee-workspace --version` | Show the source build, Toolkit and curriculum versions |
| `oee-workspace --help` | List the commands |

See the [command guide](docs/CLI-SETUP.md) for course folders, notes and assessment records.

## Need help?

Start with [setup and troubleshooting](docs/VERIFIED-SETUP.md). For a bug, [open an issue](https://github.com/0xbuffdev/oee-workspace/issues) with your operating system, Workspace version and a short example. Keep pairing codes, private files and assessment records out of the report. [Report security concerns privately](SECURITY.md).

Read [CONTRIBUTING.md](CONTRIBUTING.md) to help improve Workspace. Send changes to lessons and assessment requirements to the [OEE curriculum repository](https://github.com/0xbuffdev/open-engineering-education).

## Support OEE

[GitHub Sponsors](https://github.com/sponsors/christophersesugh) helps fund maintenance of Workspace, its resources and the curriculum. Sponsorship is optional.
