# Workspace commands

[Install Workspace once](VERIFIED-SETUP.md). For everyday study, run `oee-workspace` from any directory. It opens your browser and asks for a folder the first time. You can do the same work from the terminal.

## Choose a folder

| Command | When to use it |
| --- | --- |
| `oee-workspace` or `oee-workspace open` | Resume the last folder or choose one |
| `oee-workspace create "~/my-study"` | Make a new folder under your home directory and start a session |
| `oee-workspace open "~/my-study"` | Switch to a folder you created with Workspace |
| `oee-workspace open "~/my-study" --no-browser` | Check the folder and curriculum without starting a session |
| `oee-workspace doctor` | Check the installed Toolkit and curriculum offline |
| `oee-workspace --version` | Identify your installation when reporting a problem |
| `oee-workspace --help` | See the list of commands |

For terminal-only study, run `oee-workspace create "~/my-study" --no-browser` once. This creates the folder and its curriculum lock. Neither command with `--no-browser` changes the folder that opens in your browser next time.

The examples below use `--dest .`, which means the current directory. First open a terminal **inside your study folder**. If you prefer to stay elsewhere, replace `--dest .` with `--dest "~/my-study"` or your chosen path. The launcher supplies the verified curriculum and checks that the folder belongs to this release.

## Create course folders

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

The catalogue lists the programs, courses, modules and lessons in the signed curriculum. Resume shows your current topic and a revision that identifies the saved state. For a folder with no saved topic, select SEF1, module 1, lesson 1.

```sh
oee-workspace study select SEF1 1 1 --dest . --revision new
oee-workspace note add --dest . --path notes/first.md
oee-workspace study resume --dest .
```

Write your explanation in `notes/first.md`. Copy the latest `revision` from `study resume` and replace `REVISION` below.

```sh
oee-workspace study link notes/first.md --dest . --revision REVISION
```

After each change, use the new revision for the next command. Run `oee-workspace study mark --dest . --revision REVISION` to record activity. For later selections, replace `new` with the latest revision. A stale revision stops the save so you can check what changed.

Workspace saves your place in `oee-study-state.json`. If an interruption leaves `.oee-study-state.lock`, stop all sessions and confirm no study command is running before removing that temporary lock. Leave `oee-curriculum.lock.json` in place.

## Read requirements and save an attempt

```sh
oee-workspace evidence requirements --course SEF1 --assessment SEF1-AS1 --dest .
oee-workspace assessment-context SEF1 --dest .
```

The first command shows the assessment. The second returns JSON with the original course and any linked briefs. When you see `manual-resolution-required`, read the full documents and shared rules. For this curriculum, the Toolkit supplies no reviewed line ranges.

```sh
oee-workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
oee-workspace evidence show --path ATTEMPT_PATH --dest .
oee-workspace evidence update --path ATTEMPT_PATH --dest . --revision REVISION --artifact notes/first.md --note "Recorded my observations"
```

Use the path from `evidence init` and the attempt revision from `evidence show`. The study revision belongs to a different file. Attach only work that supports your attempt. Repeat `--outcome` to select the outcomes you addressed. Use `oee-workspace evidence update --help` for evaluation fields.

See the [evidence guide](../evidence/README.md) to check an attempt, read its status or export it for review.
