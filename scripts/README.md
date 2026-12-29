# Workspace maintenance tools

For study, [install Workspace](../README.md#install-once) and run `oee-workspace`. These scripts support installation, source verification, editorial review and testing. Run them from the application directory.

## Scripts at a glance

| Script | Purpose |
| --- | --- |
| `build-installer.py` | Build one reproducible Python archive from the reviewed checkout |
| `installer.py` | Run first setup, repair, verified replacement and removal |
| `workspace-command.py` | Install the launcher, the optional PATH entry, and the optional shortcut (Start menu, applications menu, or macOS app). CI also uses this script to test the same handlers against disposable stores. |
| `setup-workspace.py` | Acquire approved assets and install an isolated runtime and launcher. See [verified setup](../docs/VERIFIED-SETUP.md) |
| `install-official-curriculum.py` | Check the six release assets and verify and install the signed archive offline |
| `check-resources.py` | Validate the catalogue and any active release-keyed resource maps (mapping for all courses is still in progress; see [resources](../resources/README.md)) |
| `render-resource-guides.py` | Generate or check reading guides for approved, matching resource maps |
| `run-pinned-toolkit.py` | Verify the installed Toolkit identity and run it in isolated Python |
| `verify-oee-export.py` | Check the course export v2 structure and source identity |
| `verify-assessment-context.py` | Check context v1 against the course export, manifest and reviewed source ranges |
| `report-oee-drift.py` | Compare reviewed installed releases without changing learner locks or files |
| `verify-external-workspace.py` | Run independent learner-flow smoke with a disposable test-signed OEE release |
| `verify-official-workspace.py` | Exercise real published Toolkit and curriculum assets against the Workspace CLI |
| `verify-release-inventory.py` | Verify the signed course inventory, navigation, assessment contexts and rejection of an incompatible map |

## Build the installer

Use a clean checkout of the exact reviewed commit and CPython 3.11. Run the build from the repository root. On Windows, substitute `py -3.11` for `python3.11`. Choose a fresh output filename.

```sh
python3.11 -I scripts/build-installer.py ../oee-workspace-setup.pyz
python3.11 -m zipfile -l ../oee-workspace-setup.pyz
```

The build reads tracked application files, the two locks, dependency requirements, templates, catalogue and notices. It normalizes line endings and ZIP metadata. It includes only the public draft maps listed by `preview_paths` in [check-resources.py](check-resources.py) for the locked release. It excludes review reports, learner folders, tests, keys and runtime binaries. Review the contents and compare the printed SHA-256 with a separate build from the same revision. An internal manifest detects damaged members. Authenticate the entire archive separately before running it.

Follow [verified setup](../docs/VERIFIED-SETUP.md) in a clean test account. Set `OEE_INSTALLER_ASSETS` to the absolute path of a verified `assets` folder to include full offline lifecycle tests. The official workflow compares installer digests across runner systems. It publishes only test reports.

It does not publish the installer. The steward publishes releases separately. The first published installer is on the [v0.2.0 release page](https://github.com/0xbuffdev/oee-workspace/releases/tag/v0.2.0).

## Validate repository contracts

Use a separate [development environment](../CONTRIBUTING.md#run-checks-locally) for unit tests, JSON Schema and Markdown lint. Check [reading plans](../resources/README.md#reviewing-a-resource-map) against the installed source. The catalogue can pass with no active reading plans.

## Verify the published OEE release

The maintainer checks use a temporary runtime beside the checkout. From a separate development environment, run `python -I scripts/setup-workspace.py --runtime ../oee-runtime` to prepare it. This direct test runtime has no lifecycle commands. The [official workflow](../.github/workflows/official-release-smoke.yml) acquires the six [approved files](../docs/OEE-RELEASE-TRUST.md) and dependency wheels, installs offline and runs `oee-workspace` outside the source directory. It compares the inventory, export, navigation and assessment context results across Ubuntu, macOS and Windows.

For the offline check, use the runtime's Python. The following examples assume the default runtime directory.

### Windows PowerShell

```powershell
..\oee-runtime\venv\Scripts\python.exe scripts/verify-official-workspace.py --artifacts ../oee-runtime/assets --report ../official-report.json
```

### Linux or macOS

```sh
../oee-runtime/venv/bin/python scripts/verify-official-workspace.py --artifacts ../oee-runtime/assets --report ../official-report.json
```

The test uses a temporary store and synthetic work. It verifies the steward signature, rejects tampering, checks all 76 courses and exercises study, evidence and export. The inventory covers five programs, 1,234 outcomes, 456 required assessments and 169 prerequisite links. Its digest includes every course's source and assessment context.

## Test a disposable release

The [independent workflow](../.github/workflows/release-readiness.yml) builds a separate test archive from the exact OEE source commit. It signs with a temporary key, installs into a temporary store and exercises the consumer without reference to Git. Never distribute that archive or trust its key for learner installations.

Use a full OEE checkout and the same runtime interpreter as above. On Windows substitute `..\oee-runtime\venv\Scripts\python.exe`.

```sh
../oee-runtime/venv/bin/python scripts/verify-external-workspace.py --workspace-source . --oee-source ../open-engineering-education --report ../disposable-report.json
```

## Review curriculum changes

Use the [release comparison guide](../docs/OEE-UPSTREAM-DRIFT.md) to check an active map against a proposed release. The report cannot activate recommendations or change learner records. Follow the [release checklist](../CONTRIBUTING.md#releases) before publishing.

## Preserve learner files

Use disposable study folders for tests. Verify that a second creation or export leaves existing files intact. After an interruption, inspect the folder before retrying. [Exports](../evidence/README.md) contain selected JSON records. Keep real records and supporting files out of test reports.
