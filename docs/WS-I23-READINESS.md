# WS-I23 readiness record

Hold publication. We have recorded zero novice sessions. We still need independent review of the protocol, reading plan and accessibility, tests on the final merged source, and a separate release decision from the steward. Keep the published [v0.1.0](https://github.com/0xbuffdev/oee-workspace/releases/tag/v0.1.0) tag in place.

## December verification before the launcher change

[Workspace #43](https://github.com/0xbuffdev/oee-workspace/pull/43) merged at
[e036e6a](https://github.com/0xbuffdev/oee-workspace/commit/e036e6aadd1ae172fa3711eaffca232ada07759c)
with Toolkit 0.3.0 and signed curriculum 2026.12.1.
[Quality](https://github.com/0xbuffdev/oee-workspace/actions/runs/49168442208),
[contracts](https://github.com/0xbuffdev/oee-workspace/actions/runs/49168442236),
[official release](https://github.com/0xbuffdev/oee-workspace/actions/runs/49168442277)
and [disposable release](https://github.com/0xbuffdev/oee-workspace/actions/runs/49168442218)
checks passed. Those runs used absolute runtime paths. They missed the
setup failure with a relative sibling path and predate the installed command.

The [December proposal](../resources/editorial/SEF1-2026.12.1-REVIEW.md)
has 47 optional references across 42 lessons. It proposes 37 free starts
and five course-only decisions. The reading plan remains inactive.
Record the missing guide during testing. Repeat first-reading discovery
after independent approval and activation.

The [earlier readiness record](https://github.com/0xbuffdev/oee-workspace/blob/e036e6aadd1ae172fa3711eaffca232ada07759c/docs/WS-I23-READINESS.md) preserves the WS-I21 checks, previous release identities and run links. Those results predate the current installation procedure.

## Check the candidate on each system

Record the complete merged commit ID, its signature status, operating system, architecture, browser, [software selection](../oee-toolkit.lock.json) and [release identity](OEE-RELEASE-TRUST.md). Use sample data on Windows, Linux and macOS. Keep the actual novice sessions separate from this checklist.

1. Follow [verified setup](VERIFIED-SETUP.md) in a clean account. Check command discovery from outside the application. Record PATH changes, permission problems and manual recovery.
2. Run `oee-workspace --version` and `oee-workspace doctor`. Launch `oee-workspace`, create a folder with spaces in its name, pair the browser and set the first SEF1 topic. Save and link a note.
3. Stop the session, disconnect from the internet and launch from a different directory. Confirm the topic and note return. A failed open must leave the last valid selection intact.
4. Read AS4 and O8. Record two practice attempts, select one and check the exported JSON. Verify that the other attempt and supporting file contents stayed out of the export.
5. In a second disposable location, test `oee-workspace create "./Trial folder" --no-browser` and `oee-workspace open "./Trial folder" --no-browser`. Confirm that the next interactive launch still opens the original folder.
6. Repeat [repository checks](../CONTRIBUTING.md#run-checks-locally) and [release verification](../scripts/README.md#verify-the-published-oee-release). Record the exact run URLs, job results, failures and skips. A headless check cannot establish that a person can complete the browser steps.

| Acceptance area | Baseline automated evidence | Remaining on final candidate |
| --- | --- | --- |
| Trust and setup | [Launcher tests](../tests/test_verified_setup_launcher.py) and [installer tests](../tests/test_official_release_install.py) | Test a clean installation, a damaged download, an incompatible lock and an offline installation on each system. |
| Study and recovery | [Study](../tests/test_study.py), [transport](../tests/test_local_transport.py) and [file creation](../tests/test_safe_publication.py) tests | Check topic recovery, conflicting edits, interrupted saves and shutdown. Open the printed URL when the browser fails to launch. |
| Assessment and export | [Assessment context](../tests/test_assessment_context.py) and [evidence](../tests/test_evidence_operations.py) tests | Check the manual review warning and the unevaluated attempt. Ask the learner what the export contains. |
| Security | Tests for Host, Origin, authentication, request limits, paths and independent sessions | Confirm that the server listens only on loopback, external resources stay unloaded and failed requests leave files intact. |
| Accessibility | PR #39 records the developer's Chromium checks. | Check keyboard use, screen-reader announcements, both themes, 360 px width, 200% zoom and reduced motion. Identify which results came from assistive technology users. |
| Packaging | Source ZIP, local stylesheet and release locks | Inspect the command, files and dependencies listed below. |

## Dependencies and scope

The [installer](VERIFIED-SETUP.md) uses CPython 3.11, venv, pip, Toolkit 0.3.0 and the [pinned dependencies](../oee-release-requirements.txt) cryptography 46.0.5, cffi 2.0.0 and pycparser 2.23. The standard library starts the browser and loopback server. Development checks also use Git, JSON Schema validation and Node.

Inspect the application ZIP for the command, local stylesheet, licenses and notices. With the runtime interpreter, run `python -I -m pip list --format=json` and `python -I -m pip check`. Inspect browser requests and record any unexpected dependency. State which architectures and assistive technologies you actually checked.

## Independent and human gates

| Gate | Current disposition |
| --- | --- |
| Protocol | An independent reviewer must check the [proposed protocol](WS-I23-NOVICE-PROTOCOL.md) before recruitment. |
| Novice observations | No sessions or timing data yet. |
| SEF1 resources | [Issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18) needs an independent decision for December. The [previous approval](https://github.com/0xbuffdev/oee-workspace/issues/18#issuecomment-7344048004) covered November only. Check each edition, section, free route, access condition and limitation. |
| Final candidate | Record the merged commit and fresh results. |
| Accessibility and usability | Independent review remains open. |
| Academic readiness | The [SEF trials](https://github.com/0xbuffdev/open-engineering-education/issues/253) and [curriculum validation](https://github.com/0xbuffdev/open-engineering-education/issues/280) track this separately. Course status stays unchanged. |
| Distribution | The steward has yet to authorize a version, tag or publication. |

## Decision process

Obtain independent protocol review before recruitment. Record the observed barriers, corrective changes and results of fresh beginner sessions. Publish only approved aggregates. Keep consent records, private session notes and learner exports out of this repository.

Ask an independent reviewer to record a go or hold decision with the exact merged commit and workflow results in a linked report or pull request. Recheck any subsequent source change. A go recommendation requires independent completion of the core tasks, observed resolution of blockers, independent resource acceptance, current technical and accessibility evidence, and explicit limitations.

The steward decides whether to authorize a version, signed tag and distribution. The OEE pilot owners decide academic readiness.
