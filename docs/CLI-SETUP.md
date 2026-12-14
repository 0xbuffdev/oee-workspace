# Workspace commands

[Install Workspace once](VERIFIED-SETUP.md). Run `oee-workspace` from any directory. The first time, choose a study folder in the terminal, then enter the one-time code in your browser. On later visits, the same command reopens your last folder.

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

For terminal-only study, run `oee-workspace create "~/my-study" --no-browser` once. This creates the folder and its curriculum lock. With `--no-browser`, both `create` and `open` leave your last browser folder unchanged.

If your terminal can't find the command, [set PATH for this session](VERIFIED-SETUP.md#use-a-temporary-path).

## Manage your installation

These commands belong to the [single-file installer](VERIFIED-SETUP.md). Close open Workspace sessions before using them.

| Command | Result |
| --- | --- |
| `oee-workspace setup` | Repair from the local cache and optionally register the command |
| `oee-workspace setup --online` | Repair with a fresh download |
| `oee-workspace update` | Ask for a [verified replacement](VERIFIED-SETUP.md#update-workspace) and the approved checksum |
| `oee-workspace uninstall` | Ask before removing the application and its PATH entry |

## Create course folders

Open a terminal **inside your study folder**. In the examples below, `--dest .` means “use this directory.” If your terminal is elsewhere, replace the dot with the path to your study folder. Workspace checks that the folder uses the installed curriculum.

```sh
oee-workspace course add SEF1 --dest . --preview
oee-workspace course add SEF1 --dest . --labs --exercises
```

The preview lists proposed changes. The second command writes `notes/SEF/SEF1/resources.md` and the optional lab and exercise logs. Omit `--labs` or `--exercises` if you don't need them. For a project course like SEF10, Workspace also creates a project brief. It preserves files you already have. If everything exists, there's nothing left to create.

## Browse and resume a topic

```sh
oee-workspace study catalog --dest .
oee-workspace study resume --dest .
```

The catalog lists the programs, courses, modules and lessons in the signed curriculum. Resume shows your current topic and a revision that identifies the saved state. For a folder with no saved topic, select SEF1, module 1, lesson 1.

```sh
oee-workspace study select SEF1 1 1 --dest . --revision new
oee-workspace note add --dest . --path notes/first.md
oee-workspace study resume --dest .
```

Write your explanation in `notes/first.md`. Copy the latest `revision` from `study resume` and replace `REVISION` below.

```sh
oee-workspace study link notes/first.md --dest . --revision REVISION
```

After each change, use the new revision for the next command. Run `oee-workspace study mark --dest . --revision REVISION` to record activity. For later selections, replace `new` with the latest revision. If Workspace says the revision changed, run `oee-workspace study resume --dest .` again. Check the current topic before retrying with the new revision.

Workspace saves your place in `oee-study-state.json`. If an interruption leaves `.oee-study-state.lock`, stop all sessions and confirm no study command is running before removing that temporary lock. Leave `oee-curriculum.lock.json` in place.

## Read requirements and save an attempt

```sh
oee-workspace evidence requirements --course SEF1 --assessment SEF1-AS1 --dest .
oee-workspace assessment-context SEF1 --dest .
```

The first command shows what the assessment asks you to do. The second returns the original course and any linked briefs as JSON. If you see `manual-resolution-required`, read those documents to find which shared rules apply. The December release has no reviewed line ranges for Workspace to highlight.

```sh
oee-workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
oee-workspace evidence show --path ATTEMPT_PATH --dest .
oee-workspace evidence update --path ATTEMPT_PATH --dest . --revision REVISION --artifact notes/first.md --note "Recorded my observations"
```

Replace `ATTEMPT_PATH` with the path from `evidence init`. For `REVISION`, use the value from `evidence show`. The value from `study resume` applies only to your current topic. Attach only work that supports your attempt. Repeat `--outcome` to select the outcomes you addressed. Use `oee-workspace evidence update --help` for evaluation fields.

See the [evidence guide](../evidence/README.md) to check an attempt, read its status or export it for review.
