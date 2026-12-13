<!-- markdownlint-disable MD041 -->
<img width="1800" height="298" alt="OEE Workspace banner" src="https://github.com/user-attachments/assets/137ba418-0429-418e-8e71-917bd008577f" />

# OEE Workspace

[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/christophersesugh)

OEE Workspace is a free learning workspace for studying software engineering and keeping your work in one place. Use it with the [Open Engineering Education (OEE) curriculum](https://github.com/0xbuffdev/open-engineering-education), whether you're learning your first programming concepts or developing skills in a new engineering field.

OEE provides the courses, lessons and assessments. Keep your notes, code, experiments, projects and progress in your Workspace. A folder and a text editor are enough to get started; you don't need an account, a paid book or command-line setup.

## Get started

### 1. Choose what to learn

Browse [curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum) and pick a course that fits your current experience.

- **Starting out?** Begin with [SEF1: Demystifying the Computer System](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) and follow the [Foundations study order](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/README.md).
- **Already an engineer?** Choose a course from [Application Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/APP), [Systems Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SYS), [AI Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/AI), or [Security Engineering](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEC). Check the course's prerequisites before starting.

New workspaces select [curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/releases/tag/curriculum-2026.12.1). SEF1 now ends with SEF1-AS4. It includes a historical comparison tied to your machine diagram or trace. If you started on November's release, [keep using that copy](docs/VERIFIED-SETUP.md#keep-studying-on-2026111) with its original SEF1-AS3 attempts.

You can [compare the releases](https://github.com/0xbuffdev/open-engineering-education/blob/main/tooling/RELEASE-2026.12.1.md) or [browse work in progress](https://github.com/0xbuffdev/open-engineering-education/tree/main/curriculum). To check which version your folder uses, open [`oee-curriculum.lock.json`](oee-curriculum.lock.json) and look for `releaseId`.

### 2. Make your own Workspace

On the [OEE Workspace repository](https://github.com/0xbuffdev/oee-workspace), select **Use this template**, then **Create a new repository**. Give it a name and choose **Private** if your work, notes or assessment evidence should stay personal.

If you don't use GitHub repositories, select **Code → Download ZIP** instead. Extract the ZIP to a folder on your computer.

### 3. Open it locally

If you created a repository on GitHub, copy its URL and clone it:

```sh
git clone https://github.com/YOUR-USERNAME/YOUR-WORKSPACE.git
cd YOUR-WORKSPACE
```

Replace `YOUR-USERNAME` and `YOUR-WORKSPACE` with your repository details. You need [Git](https://git-scm.com/) for this option.

If you downloaded a ZIP, open the extracted folder instead. Open your Workspace in VS Code or any editor that can work with Markdown files.

### 4. Begin your course

Open the course you chose in the [OEE curriculum](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum). Read its outcomes and required assessments, then work through the lessons and activities in the course's prescribed order.

Keep what you produce in your Workspace:

| Where | What goes there |
| --- | --- |
| [`progress.md`](progress.md) | Your current course, completed work and next steps |
| [`notes/`](notes/README.md) | Explanations, questions and useful references |
| [`labs/`](labs/README.md) | Experiments, observations and results |
| [`exercises/`](exercises/README.md) | Solutions, reasoning and tests |
| [`projects/`](projects/README.md) | Designs, implementations and evaluations |
| [`resources/`](resources/README.md) | Optional books and free learning materials |
| [`evidence/`](evidence/README.md) | Records of work submitted for course assessments |

You can create folders and Markdown files yourself. For example, start a `study/SEF1/` folder and write down what you understood from the first lesson. Link your work from `progress.md` as you go.

When an assessment asks you to build, explain or demonstrate something, save the actual work and how you tested it. The course tells you what counts as completion.

## Create course folders with the CLI

The [verified setup guide](docs/VERIFIED-SETUP.md) covers isolated installation and the local browser launcher.

The optional Python CLI creates course folders using the OEE curriculum. It requires Python 3.11 and a one-time setup. Follow the [CLI setup guide](docs/CLI-SETUP.md), then run these commands from your Workspace folder:

```sh
python -m oee_workspace doctor
python -m oee_workspace course add SEF1 --dest .
```

Replace `SEF1` with the code of the course you selected. The first command checks your setup. The second creates a small course note under `notes/`. Project courses also get a canonical brief under `projects/`. Use `--labs` or `--exercises` only when you want those optional folders.

Add `--preview` to see what would be created or preserved without writing. Existing files and folders stay in place. You can also create an empty Markdown note without installing a curriculum:

```sh
python -m oee_workspace note add --dest . --path study/SEF1/notes.md
```

The selected workspace supplies its curriculum lock. An explicit `--lock` cannot contradict an existing workspace lock.

## Track your progress and assessments

Update [`progress.md`](progress.md) as you study. Note what you finished, link your code or experiments, and record what you still need to work on.

If you use the CLI, read the assessment requirements for your selected course before starting the work:

```sh
python -m oee_workspace assessment-context SEF1
```

The command returns the original course text and any required assessment briefs. See the [evidence guide](evidence/README.md) for help reading the output.

Once you have completed the work for an assessment, create a record. For example, for the first SEF1 assessment:

```sh
python -m oee_workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
python -m oee_workspace status --course SEF1 --dest .
```

Open the new record and add references to your actual work. The evidence guide also explains how to check and share records. Workspace helps you organize evidence; it does not grade work or award certificates.

## Need help?

If a command fails or the Workspace behaves unexpectedly, [open an issue](https://github.com/0xbuffdev/oee-workspace/issues). Don't include passwords, private files or personal assessment records.

To contribute to the Workspace, read [CONTRIBUTING.md](CONTRIBUTING.md). Changes to OEE lessons and assessment requirements belong in the [OEE curriculum repository](https://github.com/0xbuffdev/open-engineering-education).

## Support OEE

OEE Workspace is part of Open Engineering Education. If it helps you study, you can support maintenance of the upstream Workspace, its learning resources and the OEE curriculum through [GitHub Sponsors](https://github.com/sponsors/christophersesugh). Sponsorship is voluntary, and the Workspace remains free to use.
