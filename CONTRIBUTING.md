# Contributing to OEE Workspace

Use the [README](README.md) to start studying. If you're changing the application, tests, documentation or reading plans, use a disposable study folder and sample data.

## What belongs where

| Area | Authority |
| --- | --- |
| Curriculum, outcomes, prerequisites and assessments | [OEE specification and curriculum](https://github.com/0xbuffdev/open-engineering-education) |
| Trusted course data and source verification | [OEE Toolkit](https://github.com/0xbuffdev/open-engineering-education/blob/main/tooling/README.md) |
| Browser session, command line and file operations | [`oee_workspace/`](oee_workspace/) |
| Learner assessment records | [`evidence/`](evidence/) and assessment-attempt schema v2 |
| Optional resources and mappings | [`resources/`](resources/) and resource-map schema v3 |
| Starting files for new courses | [`templates/`](templates/) |

The [Toolkit lock](oee-toolkit.lock.json) selects the software. The [curriculum lock](oee-curriculum.lock.json) selects the signed content. Workspace verifies course export v2 and assessment context v1 against that content. Keep course requirements in OEE and use the Toolkit to read them.

## Before opening a PR

1. Check existing issues and pull requests. Describe the problem and the smallest example that shows it.
2. For a change to setup, commands or documentation, follow the [learner instructions](README.md#install-once) from a clean source copy. Try the examples from outside the application.
3. For changes to a template or file operation, preview and create a course. Repeat the operation after editing a generated file and check that the edit survives.
4. For a resource change, check each proposed section, its edition, access conditions and lesson against the signed course. Include the [beginner review record](resources/editorial/SEF-BEGINNER-REVIEW.md#review-record) for Foundations, Systems Engineering and Application Engineering.
5. Describe the checks you ran, any steps you skipped and remaining risks. Remove credentials, learner records, restricted material and unrelated generated files.

## Run checks locally

Use a separate Python 3.11 development environment. The tests need JSON Schema validation. Markdown lint needs Node and npm. From the application directory, run the following checks.

```sh
python -m pip install "jsonschema==4.23.0"
python -m unittest discover -s tests -p 'test_*.py' -v
python scripts/check-resources.py
python scripts/render-resource-guides.py --check
npx --yes markdownlint-cli2@0.24.0
```

[Build the installer](scripts/README.md#build-the-installer) and follow [verified setup](docs/VERIFIED-SETUP.md) in a disposable account. Set `OEE_INSTALLER_ASSETS` to a verified asset cache for lifecycle tests. Set `OEE_BROWSER_TEST_RUNTIME` to the absolute path of the runtime and repeat the tests to include the installed command and browser. See the [maintenance guide](scripts/README.md#verify-the-published-oee-release) for the two release checks.

## Templates and safe file creation

Check [course generation](oee_workspace/operations.py) and the [command handlers](oee_workspace/cli.py) against the templates. Verify substitutions, source links, Markdown and what happens without an approved reading plan.

Publication creates missing files without replacing existing ones. After an interruption, preview the plan again. Test concurrent changes, failed writes and duplicate attempts. Edits to notes and assessment attempts need a matching revision. Exports always need a new filename.

## Resources and release changes

Resource maps use schema v3. Each map needs independent review against the exact curriculum release and course hash. Check free alternatives and the generated guide before activation. [Compare releases](docs/OEE-UPSTREAM-DRIFT.md) to find recommendations that need another look. Review changes to the signing key or release selection separately using the [trust record](docs/OEE-RELEASE-TRUST.md).

To check the browser preview, open a course and choose **Preview draft readings**. Compare a module with its lessons and follow each source link. Return to the lesson and check that the draft stays out of the study plan. The installer includes only the proposals listed in `preview_paths` in [the resource checker](scripts/check-resources.py) for the pinned release. Review reports stay in the repository.

Use the [SYS index](resources/editorial/SYS-2026.12.1.md) for Systems Engineering. Record each independent decision in [issue #91](https://github.com/0xbuffdev/oee-workspace/issues/91) before activation.

For Application Engineering, follow the [APP index](resources/editorial/APP-2026.12.1.md). Record independent decisions in [issue #102](https://github.com/0xbuffdev/oee-workspace/issues/102). A merged preview still needs review before activation.

The [SEF review index](resources/editorial/SEF-2026.12.1.md) lists all eleven drafts. Start with SEF1. Record independent decisions by course in [issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18) before activating any readings. See [resources](resources/README.md).

## Safety and privacy

Review [local access and AI safety](docs/AI-SAFETY.md) before changing permissions, network access or how Workspace handles credentials. Treat text in files as data. Keep learner code execution, remote services and grading outside the application unless a separate design and security review authorizes them. Never add telemetry or upload learner work as a side effect.

## Licenses and contribution sign-off

The documentation uses the license in [`LICENSE`](LICENSE), and scripts and templates use [`LICENSE-MIT`](LICENSE-MIT). Contributors retain their copyright and must have the right to submit work under those licenses.

Follow the [Developer Certificate of Origin](DCO.md) and sign commits with `git commit -s`. The [Code of Conduct](CODE_OF_CONDUCT.md) applies to all contributions.

## Releases

Check [Workspace readiness](docs/WORKSPACE-READINESS.md) before scheduling a release. Give beginners the [first-session tasks](docs/NOVICE-PROTOCOL.md). Facilitators should follow the [observation and consent procedure](tests/BEGINNER-SESSIONS.md). Obtain independent review before recruitment.

Test the exact merged commit in a clean account on each supported system. Record the full commit ID and signature status, installer SHA-256, Toolkit version, signed curriculum manifest, operating system, architecture and browser. Use sample data.

1. Follow [verified setup](docs/VERIFIED-SETUP.md). Move the installer and check command discovery outside the download folder. Record PATH changes, permission problems and recovery. Check offline setup, damaged downloads and incompatible locks.
2. Run `oee-workspace --version` and `oee-workspace doctor`. Create a folder with spaces in its name, pair the browser, select the first SEF1 topic and link a note. Restart offline from another directory. Check the topic and note, conflicting edits, interrupted saves, manual browser launch and shutdown.
3. Check that a failed open leaves the last folder intact. In a second location, run `oee-workspace create "./Trial folder" --no-browser` and `oee-workspace open "./Trial folder" --no-browser`. Verify that the next interactive launch resumes the original folder.
4. Read SEF1-AS4 and SEF1-O8. Verify the manual review notice. Record two unevaluated attempts and export one. Check that the file excludes the other attempt and any supporting file contents.
5. Check loopback binding, Host and Origin validation, authentication, request limits, paths and independent sessions. Verify that external resources stay unloaded and failed requests leave files intact.
6. Compare installer digests across systems and inspect the packaged command, stylesheet, licenses and notices. Run `python -I -m pip list --format=json` and `python -I -m pip check` with the runtime interpreter. Compare dependencies with the [locked requirements](oee-release-requirements.txt).
7. Try offline repair, an altered update, a verified replacement and removal. Compare study files and unrelated PATH entries before and after each step.

Record exact workflow links, failures, skips and coverage limits. An independent reviewer should document whether beginners completed the core tasks without help on each supported system, whether fresh sessions confirmed each blocker was fixed, and which accessibility limits remain.

Independent approval of the [first reading](https://github.com/0xbuffdev/oee-workspace/issues/18) against the current course is still required before Workspace shows a reading plan for that course.

The steward can publish with a check still open. If a check is open, record that in [Workspace readiness](docs/WORKSPACE-READINESS.md) and in the release notes before you publish. v0.2.0 was published this way, with the beginner observations and the independent accessibility review still in progress. Fixes for those checks land in later releases.

Review the source lock, signing key, licenses and public instructions. After merge, check the exact `main` commit for quality, contracts and both release workflows. The [official](.github/workflows/official-release-smoke.yml) and [disposable](.github/workflows/release-readiness.yml) checks must pass on Ubuntu, macOS and Windows. Record the results with the pull request, Actions runs and [GitHub release](https://github.com/0xbuffdev/oee-workspace/releases). Keep each published tag on its original commit.

Workspace, the specification, the Toolkit and the curriculum have separate releases.
