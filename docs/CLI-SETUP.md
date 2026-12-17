# Workspace commands

For most sessions, open a terminal, type `oee-workspace` and press Enter. If you haven't installed Workspace yet, start with [Install once](../README.md#install-once). The first time you run the command, choose a study folder in the terminal and enter the one-time code in your browser. The same command reopens your last folder next time.

You can do the [first lesson](../README.md#try-your-first-lesson) entirely in the browser. The commands below let you work in a terminal when you prefer.

## Choose a folder

| Command | When to use it |
| --- | --- |
| `oee-workspace` or `oee-workspace open` | Resume the last folder or choose one |
| `oee-workspace create` | Ask for the path of a new study folder |
| `oee-workspace create "~/my-study"` | Make a new folder under your home directory and start a session |
| `oee-workspace open "~/my-study"` | Switch to a folder you created with Workspace |
| `oee-workspace open "~/my-study" --no-browser` | Check the folder and curriculum without starting a session |
| `oee-workspace doctor` | Check the installed Toolkit and curriculum offline |
| `oee-workspace --version` | Identify your installation when reporting a problem |
| `oee-workspace --help` | See the list of commands |

Replace `~/my-study` with your own folder path. The `~` stands for your home folder. Use quotes around a path that contains spaces when you type a command. Leave the quotes off when Workspace asks for a path.

For terminal-only study, run `oee-workspace create "~/my-study" --no-browser` once. This creates the folder and its curriculum lock. With `--no-browser`, both `create` and `open` leave your last browser folder unchanged.

If your terminal can't find the command, [set PATH for this session](VERIFIED-SETUP.md#use-a-temporary-path).

## Manage your installation

Use these commands after installing from the [single-file installer](VERIFIED-SETUP.md). Choose **Stop this session** in each open session first. The `setup` command repairs an existing installation. To start on a new computer, run the installer there.

| Command | Result |
| --- | --- |
| `oee-workspace setup` | Repair using the files saved during installation and answer the PATH prompt again |
| `oee-workspace setup --online` | Repair with a fresh download |
| `oee-workspace update` | Ask for a [verified replacement](VERIFIED-SETUP.md#update-workspace) and the approved checksum |
| `oee-workspace uninstall` | Ask before removing the application and its PATH entry |

## Create course folders

The rest of the examples use your study folder. If you followed the README, open a terminal and run `cd ~/my-study`. Otherwise use the folder shown in **Home → Workspace settings**.

The dot in `--dest .` means "use this folder." If your terminal is elsewhere, replace the dot with the path to your study folder. Workspace checks that the folder uses the installed curriculum.

```sh
oee-workspace course add SEF1 --dest . --preview
oee-workspace course add SEF1 --dest . --labs --exercises
```

The preview lists proposed changes. The second command writes `notes/SEF/SEF1/resources.md` and the optional lab and exercise logs. Omit `--labs` or `--exercises` if you don't need them. For a project course like SEF10, Workspace also creates a project brief. It preserves files you already have. If everything exists, there's nothing left to create.

The course page in the browser does the same thing: open the course, choose options under **Course workspace files**, preview, then create.

## Browse and resume a topic

```sh
oee-workspace study catalog --dest .
oee-workspace study resume --dest .
```

The catalog lists the programs, courses, modules and lessons in the signed curriculum. The `resume` command shows your current topic and a `revision` value. That value lets Workspace check whether something changed since you last looked.

In a new study folder, select SEF1, module 1, lesson 1 and create your first note. Use `--revision new` only before you've saved a topic. If you followed the README and already linked `first.md`, skip to [assessment requirements](#read-requirements-and-save-an-attempt).

```sh
oee-workspace study select SEF1 1 1 --dest . --revision new
oee-workspace note add --dest . --path notes/first.md
oee-workspace study resume --dest .
```

Write your explanation in `notes/first.md` and save it. Copy the latest `revision` from `study resume` without the surrounding quotes and replace `REVISION` below. If you already linked the note in the browser, skip this command.

```sh
oee-workspace study link notes/first.md --dest . --revision REVISION
```

After each change, use the new revision for the next study command. Run `oee-workspace study mark --dest . --revision REVISION` to record activity. For later selections, replace `new` with the latest revision. If Workspace says the revision changed, run `oee-workspace study resume --dest .` again. Check the current topic before retrying with the new revision.

Workspace saves your place in `oee-study-state.json`. If an interruption leaves `.oee-study-state.lock`, stop all sessions and confirm no study command is running before removing that temporary lock. Leave `oee-curriculum.lock.json` in place.

## Read requirements and save an attempt

```sh
oee-workspace evidence requirements --course SEF1 --assessment SEF1-AS1 --dest .
oee-workspace assessment-context SEF1 --dest .
```

The first command shows what the assessment asks you to do. The second returns the original course and any linked briefs as JSON, a text format you can open in a text editor. If you see `manual-resolution-required`, read those documents to find which shared rules apply. This release includes the full documents without highlighting the passages that apply.

Run the next three commands one at a time. The first creates a new attempt. Use its file path in place of `ATTEMPT_PATH` in the next two commands. The second shows the attempt's current revision. Copy it in place of `REVISION` in the third command.

```sh
oee-workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
oee-workspace evidence show --path ATTEMPT_PATH --dest .
oee-workspace evidence update --path ATTEMPT_PATH --dest . --revision REVISION --artifact notes/first.md --note "Recorded my observations"
```

Each attempt has its own revision. Use the one from `evidence show` here. Attach only work that supports your attempt and replace the sample observation with what you saw. Repeat `--outcome` to select the outcomes you addressed. Use `oee-workspace evidence update --help` for evaluation fields.

To say what help you used for the work, add `--assistance-class` to `evidence init` or `evidence update`. The class is `none`, `ai-assistant`, `human-collaborator`, or `other-tool`. `--assistance-summary` adds a short note of at most 280 characters. `--clear-assistance-declaration` removes a saved declaration. See [Say if you used help](../evidence/README.md#say-if-you-used-help-for-an-attempt).

See the [evidence guide](../evidence/README.md) to check an attempt, read its status or export it for review.
