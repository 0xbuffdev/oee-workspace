# Set up the OEE Workspace CLI

You can study with OEE Workspace without this setup. Follow the [getting-started guide](../README.md) to create a Workspace, choose a course and start working with Markdown files.

Use the CLI to create course folders, read assessment requirements from the selected curriculum and keep local assessment records. The [verified setup guide](VERIFIED-SETUP.md) covers automated acquisition, isolated installation and the local browser launcher.

## 1. Check Python

Install [Python 3.11](https://www.python.org/downloads/) and open a terminal in your Workspace folder.

```sh
python --version
```

If your computer uses a different command to launch Python (such as `py` on Windows or `python3` on macOS/Linux), use that command throughout this guide.

Create a fresh [virtual environment](https://docs.python.org/3/library/venv.html) with CPython 3.11. The reviewed binary wheels support glibc Linux and macOS (x86-64/ARM64), and Windows x86-64:

```sh
python -m venv .venv
```

Activate it with `source .venv/bin/activate` on macOS/Linux or `.\.venv\Scripts\Activate.ps1` in Windows PowerShell. If PowerShell prevents activation, see the [Python venv documentation](https://docs.python.org/3/library/venv.html). The example commands below assume the environment is active.

## 2. Download the release files

Download Toolkit `0.3.0` and curriculum `2026.12.1` for this Workspace. The installer checks each file against the [approved versions and hashes](OEE-RELEASE-TRUST.md). If your folder selects `2026.11.1`, follow the [November instructions](VERIFIED-SETUP.md#keep-studying-on-2026111).

From the [OEE Toolkit release](https://github.com/0xbuffdev/open-engineering-education/releases/tag/toolkit-v0.3.0):

- `oee_toolkit-0.3.0-py3-none-any.whl`
- `oee_toolkit-0.3.0.tar.gz`

From [OEE curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/releases/tag/curriculum-2026.12.1):

- `oee-curriculum-2026.12.1.tar`
- `oee-curriculum-2026.12.1.attestation.json`
- `oee-curriculum-2026.12.1.sig`
- `oee-steward-ed25519-public.pem`

Create a folder named `oee-official-assets` **next to** your Workspace folder and place all six files there. Keep their original filenames. Do not extract the TAR archive or commit the downloaded files to your learning repository.

Your folders should look like this:

```text
learning/
  YOUR-WORKSPACE/
    README.md
    oee-curriculum.lock.json
    scripts/
  oee-official-assets/
    oee_toolkit-0.3.0-py3-none-any.whl
    oee_toolkit-0.3.0.tar.gz
    oee-curriculum-2026.12.1.tar
    oee-curriculum-2026.12.1.attestation.json
    oee-curriculum-2026.12.1.sig
    oee-steward-ed25519-public.pem
```

## 3. Check and install

From `YOUR-WORKSPACE/`, check the files before installing the Toolkit:

```sh
python -I scripts/install-official-curriculum.py --artifacts ../oee-official-assets --verify-only
```

If the check fails, confirm that you downloaded all six files from the release pages and kept their names. Do not bypass a verification failure.

Download the signature-verification packages with their approved hashes, then install them and the checked Toolkit wheel from disk. The first command needs internet access; the installation commands work offline.

```sh
python -I -m pip download --only-binary=:all: --require-hashes -r oee-release-requirements.txt --dest ../oee-official-assets/wheels
python -I -m pip install --no-index --find-links ../oee-official-assets/wheels --only-binary=:all: --require-hashes -r oee-release-requirements.txt
python -I -m pip install --no-index --no-deps ../oee-official-assets/oee_toolkit-0.3.0-py3-none-any.whl
python -I -m pip check
```

Now install the verified curriculum:

```sh
python -I scripts/install-official-curriculum.py --artifacts ../oee-official-assets
```

The installer verifies the signature and the approved public-key fingerprint before storing the curriculum locally. Your Workspace already contains the matching software and curriculum selections. Leave them unchanged.

## 4. Check that it works

Still in your Workspace folder, run:

```sh
python -m oee_workspace doctor
python -m oee_workspace course add SEF1 --dest .
```

If you are studying another course, replace `SEF1` with its OEE course code. The generator creates a small course note and, for a project course, a source brief. Add `--labs` or `--exercises` only if you want those folders. Use `--preview` to inspect the proposed changes without writing.

Existing learner files stay intact. The command creates only missing files, so a repeated command can finish interrupted setup without replacing work. The selected `--dest` supplies the default curriculum lock; commands without a required destination accept optional `--dest` (default current directory). An explicit lock is allowed for a folder without a local lock, but must match an existing local lock. It does not copy or change that lock.

## 5. Start studying

Read your chosen course in the [selected OEE curriculum](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum) and follow its lessons and assessments. For the original assessment wording and source locations, run:

```sh
python -m oee_workspace assessment-context SEF1
```

The JSON contains the full verified course and any required linked briefs. Toolkit 0.3.0 returns empty `reviewedRanges` for this version of SEF1. If you see `manual-resolution-required`, read the original documents and applicable OEE rules to identify the requirements. The [evidence guide](../evidence/README.md#read-the-assessment-requirements) explains how to use the reviewed ranges when they are available.

Store your work in the new folders and update [`progress.md`](../progress.md).

For more help, use the [labs](../labs/README.md), [exercises](../exercises/README.md), [notes](../notes/README.md), [projects](../projects/README.md) and [assessment evidence](../evidence/README.md) guides.

### Browse and resume a topic

```sh
python -m oee_workspace study catalog --dest .
python -m oee_workspace study resume --dest .
python -m oee_workspace study select SEF1 1 1 --dest . --revision new
```

Use `new` for the first selection. For later selections, pass the `revision` shown by `study resume`. The numbers select a module and lesson in the signed curriculum. Workspace resumes that exact topic and displays the published prerequisites and optional resource availability.

Use `study mark --dest . --revision REVISION` to record that you studied a topic. Use `note add --dest . --path notes/my-note.md` to start a Markdown note and `study link notes/my-note.md --dest . --revision REVISION` to link it. Get a fresh revision after each write. Study activity records what you chose to mark and carries no assessment decision.

The selected folder holds its state in `oee-study-state.json`. A stale revision reports a conflict, so reopen the state before retrying. If a process was interrupted and left `.oee-study-state.lock`, end any active study command before removing that lock file and resuming.

### Read requirements and save an attempt

```sh
python -m oee_workspace evidence requirements --course SEF1 --assessment SEF1-AS1 --dest .
python -m oee_workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
python -m oee_workspace evidence show --path ATTEMPT_PATH --dest .
python -m oee_workspace evidence update --path ATTEMPT_PATH --dest . \
    --revision REVISION --artifact notes/my-note.md --note "Observed the circuit output"
```

Replace `ATTEMPT_PATH` with the path printed by `evidence init` and use the
`Revision` from `evidence show` or the last save. Pass `--outcome` for each
outcome your attempt addresses if you are submitting partial evidence.
Use `--decision` with the evaluator kind, reviewer label, criteria summary,
and limitations when you explicitly report an evaluation. Review the original
course and briefs when the requirements view asks for manual interpretation.

## If setup fails

Run the commands from the Workspace root, confirm that you're using Python 3.11 and verify that all six downloads are present. If `doctor` reports a missing local curriculum, repeat step 3; the installer checks existing files and does not overwrite a valid installation.

If it still fails, [open a Workspace issue](https://github.com/0xbuffdev/oee-workspace/issues) with the error message, operating system and Python version. Never include personal work, credentials or private files. Contributors maintaining the release verification should use [CONTRIBUTING.md](../CONTRIBUTING.md) and the [release trust record](OEE-RELEASE-TRUST.md).
