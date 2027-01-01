<!-- markdownlint-disable MD041 -->
<img width="1800" height="298" alt="OEE Workspace banner" src="https://github.com/user-attachments/assets/137ba418-0429-418e-8e71-917bd008577f" />

# OEE Workspace

[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/christophersesugh)

OEE Workspace is a local study app for [Open Engineering Education](https://github.com/0xbuffdev/open-engineering-education). You read the signed curriculum in your browser. Workspace saves your place, your notes, and your practice attempts in a folder on your own computer, so you can stop and pick up where you left off. It is free to use, and you do not need an account, Git, or a paid textbook.

The [signed curriculum](https://github.com/0xbuffdev/open-engineering-education/releases/tag/curriculum-2026.12.1) has 76 courses across five programs. Setup checks the curriculum files before it installs them. After setup you can study offline. Links to websites in the lessons still need an internet connection.

<img width="1918" height="975" alt="Workspace home page with the course list, a resume panel, and study folder settings" src="https://github.com/user-attachments/assets/9abdb897-2743-4361-8675-3e7c1d13564e" />

## What you can do

- Read courses in program order, with lesson objectives, prerequisites, and assessment requirements from the signed release.
- Save your place with **Set as current topic**, then mark a topic as studied when you finish it.
- Write notes in Markdown and link them to a course or a topic. Your files stay in your study folder.
- Record practice attempts for assessments, and export only the records you select as JSON.
- Stop the session and restart later. Workspace reopens your last topic.

Workspace records your study activity and any review you report. It does not grade your work or issue a certificate.

## Status

The v0.2.0 release includes the installer. Download `oee-workspace-setup.pyz` from the [release page](https://github.com/0xbuffdev/oee-workspace/releases/tag/v0.2.0) and follow [Install once](#install-once).

If you are joining a [practice session](docs/NOVICE-PROTOCOL.md), the person running it may also give you a verified copy. You can also [read the first course online](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) without installing anything. The [release status](docs/WORKSPACE-READINESS.md) page lists the checks that are still in progress, including beginner trials and an independent accessibility review.

Contributors can [build the installer from source](scripts/README.md#build-the-installer).

## Install once

You need Python 3.11 with `pip` and `venv`. Other Python versions can stay installed. [Check what you need](docs/VERIFIED-SETUP.md#what-you-need), including the [supported computers](docs/VERIFIED-SETUP.md#supported-computers).

1. Save `oee-workspace-setup.pyz` in Downloads and leave it as one file.
2. [Open a terminal in that folder](docs/VERIFIED-SETUP.md#open-a-terminal-in-downloads) and [check the installer file](docs/VERIFIED-SETUP.md#check-the-installer).
3. Connect to the internet and run the command for your system. On an offline study computer, follow the [offline instructions](docs/VERIFIED-SETUP.md#offline-acquisition-and-installation) instead.

### Windows PowerShell

```powershell
py -3.11 -I oee-workspace-setup.pyz
```

### Linux or macOS

```sh
python3.11 -I oee-workspace-setup.pyz
```

Setup downloads the curriculum and checks its signature. When you see **Workspace is ready**, press Enter at each prompt to accept the defaults.

Setup also asks whether you want three things. You can add the `oee-workspace` command to your user PATH, so your terminal can find it from any folder. You can add a shortcut. On Windows it goes in the Start menu. On Linux it goes in the applications menu. On macOS it is an `OEE Workspace.app` in your Applications folder. Where a Desktop folder exists, you also get a Desktop shortcut. And you can open Workspace as soon as setup finishes.

Keep Python 3.11 installed after setup. You can move or delete the downloaded installer. If you said no to opening Workspace during setup, [start it from the terminal](#stop-and-come-back-later) instead.

Already installed? Run `oee-workspace` in any terminal to reopen your last study folder or [choose a folder](#open-workspace-in-your-browser). If the terminal cannot find the command, [check your PATH](docs/VERIFIED-SETUP.md#use-a-temporary-path).

## Open Workspace in your browser

1. At **Choose a study folder**, type `1` and press Enter to create a folder. Type `2` to open a folder you created earlier.
2. At **Folder path (without quotes)**, press Enter for the default `~/OEE Study` folder, or type a new name such as `~/my-study` or the path to an existing study folder. The `~` stands for your home folder.
3. Leave the terminal open. It runs Workspace on your computer. If the browser does not open, copy the full **Workspace URL** from the terminal into your browser address bar.
4. Copy the **One-time Workspace code** into the browser and choose **Open Workspace**. The code expires after five minutes. [Get a new code](docs/VERIFIED-SETUP.md#if-the-browser-wont-open-or-the-code-expires) if you need one.

### Try your first lesson

1. On **Home**, choose **Start SEF1 1.1** under **Where to start**.
2. Read the objective and choose **Set as current topic** to save your place. You can open the [course text](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) at any time.
3. Open **Notes** and choose **New note**. Enter `first.md` as the filename and write a question in the text box, for example "How can a computer store a number?" Choose **Create note**.
4. Choose **Link to SEF1 1.1**. You will find `notes/first.md` under "Files linked to this topic" on the lesson page.
5. When you finish the topic, choose **Mark as studied**. Linking a note and marking a topic as studied are two separate steps.

### Find readings for a lesson

Open **Curriculum**, choose **SEF1** and look for **Course resources** above the outline. Choose **Preview draft readings** to see the sources for the course. Pick **Module 1** to find the signal exercise for lesson 1.1. Each entry tells you where to start and when to stop.

Already in a lesson? Under **Optional study resources**, choose **Preview draft readings for this lesson**. Use **Open lesson** to return.

Curriculum 2026.12.1 has draft readings for all eleven Foundations courses, all ten [Systems Engineering courses](resources/editorial/SYS-2026.12.1.md) and [all 14 Application Engineering core courses and the APP10 elective](resources/editorial/APP-2026.12.1.md). The [reading plans](resources/README.md) still need independent review. Opening a preview leaves your files and progress alone. You can skip the readings and finish the course without buying a book.

## Stop and come back later

Save your edits, then choose **Home**, open **Workspace settings**, and choose **Stop this session**. Closing the browser tab on its own can leave Workspace running in the terminal.

After you install Workspace for the first time, open a new terminal on Linux or macOS before you start it again. On Windows, sign out and back in to refresh your PATH, or [use the command in your current terminal](docs/VERIFIED-SETUP.md#use-a-temporary-path).

To start again from any folder, run:

```sh
oee-workspace
```

Workspace reopens your last study folder and prints a new one-time code. Enter the code, then choose your saved lesson under **Resume study** on **Home**. If you declined to open Workspace during setup, the command takes you to the folder prompt first.

## Choose a course

Browse [curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum) and pick a course that fits your experience.

If you are starting out, begin with [SEF1: Demystifying the Computer System](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) and follow the [Foundations study order](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/README.md).

If you already work as an engineer, choose a course from [Application Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/APP), [Systems Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SYS), [AI Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/AI), or [Security Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEC). Read the course prerequisites before you start.

Course outcomes say what you will learn to do. Each assessment explains how to show that you can do it. The final SEF1 assessment asks you to connect a historical change to a diagram or trace of your own machine.

## Find your work

**Home**, then **Workspace settings**, shows your study folder path, your course version, and the course files check (SHA-256). Keep `oee-curriculum.lock.json` in your study folder. It records which curriculum version you used. [Back up the whole folder](docs/VERIFIED-SETUP.md#back-up-and-recover-your-work) so you can restore your work together.

| I want to... | Where to start |
| --- | --- |
| Find my last topic | Choose **Home**. For a longer record, see the [progress log](progress.md). |
| Record an explanation | Use **Notes** or open the [notes guide](notes/README.md). |
| Organize practice | See [exercises](exercises/README.md), [labs](labs/README.md), and [projects](projects/README.md). |
| Document an assessment | Open the assessment in the course outline. Follow the [evidence guide](evidence/README.md) to record and export selected attempts. |
| Summarize my progress | Open **Home**, then **Workspace settings**, and choose **Progress summary**. It lists your marked topics, attempts, and reported decisions by course. You can print it from your browser. |

## Commands

Day to day, `oee-workspace` is enough. Use the other commands to change folders or manage the installation.

| Command | Result |
| --- | --- |
| `oee-workspace` | Resume the last folder or choose one |
| `oee-workspace create "~/My study"` | Create a new study folder and open it |
| `oee-workspace open "~/My study"` | Switch to an existing study folder |
| `oee-workspace setup` | Repair an existing installation using files saved during setup |
| `oee-workspace update` | Install a [verified replacement](docs/VERIFIED-SETUP.md#update-workspace) you choose |
| `oee-workspace uninstall` | Remove the application after confirmation and keep your study folders |
| `oee-workspace doctor` | Check the installed curriculum offline |
| `oee-workspace --version` | Show the source build, Toolkit, and curriculum versions |
| `oee-workspace --help` | List the commands |

See the [command guide](docs/CLI-SETUP.md) for course folders, notes, and assessment records.

## Help

For setup trouble, see the [setup guide](docs/VERIFIED-SETUP.md) or [look up a common problem](docs/VERIFIED-SETUP.md#if-you-get-stuck).

Found a bug? [Open an issue](https://github.com/0xbuffdev/oee-workspace/issues) with your operating system, your Workspace version, and a short example. Leave out your local address, one-time code, private files, and assessment records. [Report security concerns privately](SECURITY.md).

Want to improve Workspace? Read [CONTRIBUTING.md](CONTRIBUTING.md). Send changes to lessons and assessment requirements to the [OEE curriculum repository](https://github.com/0xbuffdev/open-engineering-education).

## Support OEE

[GitHub Sponsors](https://github.com/sponsors/christophersesugh) funds maintenance of Workspace, its resources, and the curriculum. Sponsoring is optional.

## License

Workspace documentation is under [CC BY 4.0](LICENSE). Scripts and templates are under [MIT](LICENSE-MIT).
