# WS-I23 readiness record

**Recommendation: HOLD.** Protocol preparation and exact-merge engineering
reconciliation are complete at the baseline below. Novice observations,
independent resource review, final candidate acceptance and separate
steward distribution authorization are outstanding. Do not publish or
retag Workspace on the basis of this record. The currently published
Workspace remains [v0.1.0](https://github.com/0xbuffdev/oee-workspace/releases/tag/v0.1.0).

## Candidate baseline (2026-12-13)

This baseline covers November's curriculum. For the December source,
use the [current smoke instructions](../scripts/README.md#verify-the-published-oee-release).
The [December resource review](OEE-UPSTREAM-DRIFT.md#december-sef1-review)
leaves the first reading plan inactive. The earlier runs cannot establish
readiness for the revised course.

[WS-I21 PR #39](https://github.com/0xbuffdev/oee-workspace/pull/39) merged at
[`76bdf78019546f3d538e8265dcf24188777fb855`](https://github.com/0xbuffdev/oee-workspace/commit/76bdf78019546f3d538e8265dcf24188777fb855).
GitHub reports the merge signature valid; main matched that revision when
inspected. It is the trial starting point, not a new release. The protocol
and any corrections have their own revision and require exact final-merge
verification.

| Identity | Value |
| --- | --- |
| Workspace baseline | `76bdf78019546f3d538e8265dcf24188777fb855` |
| OEE Toolkit | `0.3.0`, export v2, navigation v1, context v1 |
| Curriculum | `2026.11.1`, specification `v0.2.0` |
| Manifest SHA-256 | `57441494eb69c2ff9cb3f6029c8adc3c6a56f8c6ecabc43196c9b686e5959a6c` |
| SEF1 course SHA-256 | `87f557cac53f6d3aebfe0c808858b620acae7b3a8d50ea5ea468a0e2c2b953bb` |
| Resource map and evidence | v3 and v2 respectively |

See the [software lock](../oee-toolkit.lock.json),
[curriculum lock](../oee-curriculum.lock.json) and
[approved release trust reference](OEE-RELEASE-TRUST.md) for wheel,
archive and steward fingerprint identities. The released curriculum is
not replaced by the moving OEE main branch. WS-I24 separately owns any
default source repin after OE-I14; WS-I22 remains deferred.

## Exact WS-I21 merge checks

GitHub Actions push runs were queried by the full merge SHA. Job and step
conclusions were inspected on 2026-12-13. All nine jobs across four
workflows succeeded.

| Workflow | Result |
| --- | --- |
| [Workspace quality](https://github.com/0xbuffdev/oee-workspace/actions/runs/49083132330) | Pass; Markdown lint and Python syntax |
| [Release contracts](https://github.com/0xbuffdev/oee-workspace/actions/runs/49083132310) | Pass; Ubuntu, resource/guide checks, 170 tests run with 3 skipped, command surface |
| [Independent readiness](https://github.com/0xbuffdev/oee-workspace/actions/runs/49083132284) | Pass; disposable signed release and Git-free CLI on Ubuntu, macOS and Windows |
| [Official published-release smoke](https://github.com/0xbuffdev/oee-workspace/actions/runs/49083132377) | Pass; actual steward-signed archive, offline installation, prototype and 16 local transport/learner tests on each of Ubuntu, macOS and Windows; cross-platform canonical digest comparison passed |

These are observed hosted workflow results, not a new local test run or
human usability study. The official smoke used CPython 3.11, acquired the
reviewed assets and installed offline from the cache, exercised creation
and reopening, tested transport and local learner flows, verified the
signed published source, and compared export, assessment and navigation
digests. The disposable run uses a test signing key and is not evidence of
a newly published curriculum.

### Reproduction and remaining technical checks

Run on a reviewed candidate with the approved assets and runtime; use
disposable folders for destructive cases. Do not use a real learner folder.
The [verified setup guide](VERIFIED-SETUP.md) supplies OS-specific commands
and supported architectures. These are the baseline workflow commands or
equivalent local commands; they have not been rerun for this protocol PR.

For the current smoke, [download the November test files](../scripts/README.md#verify-the-published-oee-release)
to `../previous` during acquisition. From the application folder on Linux/macOS:

```sh
python -I scripts/setup-workspace.py --runtime ../oee-runtime --mode acquire
python -I scripts/setup-workspace.py --runtime ../oee-runtime --mode install
../oee-runtime/venv/bin/python -m oee_workspace open --prototype --runtime ../oee-runtime --dest ../trial-study --create
../oee-runtime/venv/bin/python -m oee_workspace open --prototype --runtime ../oee-runtime --dest ../trial-study
OEE_BROWSER_TEST_RUNTIME="$(cd ../oee-runtime && pwd)" ../oee-runtime/venv/bin/python -m unittest discover -s tests -p 'test_local_transport.py' -v
../oee-runtime/venv/bin/python scripts/verify-official-workspace.py --artifacts ../oee-runtime/assets --previous ../previous --report ../official-report.json
```

On Windows PowerShell use `py -3.11` for setup, the runtime interpreter
`..\oee-runtime\venv\Scripts\python.exe` for subsequent commands, and
set `$env:OEE_BROWSER_TEST_RUNTIME = (Resolve-Path ../oee-runtime).Path` before transport
tests. Use fresh directory names for each independent run. Remove
`--prototype` for interactive launch; it is not a substitute for opening
and using the browser. Disconnect external networking after acquisition to
check offline install and actual restart/resume, retaining localhost access.

The [release contracts workflow](../.github/workflows/resources.yml) installs
the approved signed source and test-only JSON Schema dependency before
running:

```sh
python scripts/check-resources.py
python scripts/render-resource-guides.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
python -m oee_workspace --help
python -m oee_workspace doctor --help
python -m oee_workspace evidence init --help
```

The [disposable readiness workflow](../.github/workflows/release-readiness.yml)
uses an OEE source checkout solely as a maintainer fixture and an installed
approved Toolkit and signature verifier:

```sh
python scripts/verify-external-workspace.py --workspace-source . --oee-source ../open-engineering-education --report ../disposable-report.json
```

Review the full logs including skipped cases; do not turn a skip into a pass.
On the final reviewed merged candidate, record full commit SHA, signature,
exact run URLs and job/step outcomes on all three systems, local commands
and outcomes (including skips), selected lock and any architecture or
browser limitations. Supplement CI with real interactive installation,
offline launch, browser-failure fallback, shutdown, manual Markdown/CLI
checks and accessibility inspection. No earlier PR-head or baseline merge
result substitutes for a new final merge.

| Acceptance area | Baseline automated evidence | Remaining on final candidate |
| --- | --- | --- |
| Trust and setup | Official smoke, [setup/launcher tests](../tests/test_verified_setup_launcher.py), [release install tests](../tests/test_official_release_install.py) | Interactive clean setup, wrong source/tampered asset rejection, offline install and launched session on supported machines; report exact architecture |
| Study and recovery | [Study tests](../tests/test_study.py), [transport tests](../tests/test_local_transport.py), [safe publication tests](../tests/test_safe_publication.py) | Observe note creation, resource gap, exact topic resume, external edits, interrupted save recovery, no-clobber, manual fallback and shutdown |
| Assessment/export | [Assessment context tests](../tests/test_assessment_context.py), [evidence tests](../tests/test_evidence_operations.py), official transport flow | Observe exact requirements, unevaluated attempt, selected-only export and privacy comprehension; verify unindexed source warning and historical preservation |
| Security | Transport/launcher negative tests for Host, Origin, authentication, request limits, path safety, wrong lock and independent session credentials | Re-run applicable negatives on exact final source; no public binding, background downloads, third-party resources loaded implicitly, or unsafe write |
| Accessibility | PR #39 describes Chromium keyboard/focus/accessibility-tree, theme, narrow viewport, zoom and reduced-motion inspection; CI exercises HTTP, not human accessibility | Independent keyboard and screen-reader status/error inspection, both themes, 360px/narrow layout, 200% zoom and reduced motion; actual assistive-technology observation where available |
| Packaging/runtime | Approved source ZIP and local stylesheet, setup/lock verification | Inspect final source ZIP for Python module, stylesheet, licenses/notices; check installed inventory and no remote UI dependencies |

### Dependency and scope review

The baseline [verified setup guide](VERIFIED-SETUP.md), [software lock](../oee-toolkit.lock.json),
[requirements](../oee-release-requirements.txt) and workflow definitions
select CPython 3.11 with venv/pip, a browser, Toolkit 0.3.0, cryptography
46.0.5, cffi 2.0.0 and pycparser 2.23. The local listener and browser launch
use the Python standard library. Git and JSON Schema validation belong to
maintainer fixture/contract checks, not the learner runtime. Node and
Markdown lint are contributor tooling only. No paid account, hosted service,
LMS, AI/agent, external stylesheet, database or artifact bundle is needed.
Confirm with `python -I -m pip list --format=json` and
`python -I -m pip check` in the final isolated runtime, inspect the source ZIP
and loaded browser requests, and document any unexpected dependency.
Do not claim support for musl Linux, Windows ARM64 or other CPython
versions; the documented wheel coverage and actual runner OS coverage are
different. Accessibility and low-bandwidth usability are not established
by the pipeline.

## Independent and human gates

| Gate | Current disposition |
| --- | --- |
| Protocol approval | [Proposed protocol](WS-I23-NOVICE-PROTOCOL.md); independent review before recruitment |
| Actual novice observations | Not started; zero observed sessions, no timing metrics, no participant evidence, no independent beginner-readiness claim |
| Independent SEF1 resource editorial review | Open [issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18); [maintainer acceptance](https://github.com/0xbuffdev/oee-workspace/issues/18#issuecomment-7344048004) records 40 free references and eight partial-coverage gaps, not independent approval. Review exact edition/locator, lawful access, free first route, known differences and accessibility. |
| Final merged technical candidate | Baseline passed; final candidate SHA and fresh checks pending |
| Independent accessibility/usability review | Pending; PR #39's developer inspection is not a substitute |
| Academic readiness | Existing [SEF trials #253](https://github.com/0xbuffdev/open-engineering-education/issues/253) and [curriculum validation #280](https://github.com/0xbuffdev/open-engineering-education/issues/280) retain authority; no course status change |
| Steward distribution decision | Not authorized; no version, tag or publication decision |

Use the existing resource tracker for editorial work and the existing OEE
pilot owners for academic evidence. Record sanitized findings, corrective
PRs and independent re-observation results against the exact candidate.
Keep only approved aggregate trial data in public records. No actual
learner notes, exported attempts, consent records or private session data
belong in the repository.

## Decision process

This checkpoint is a **HOLD**, not independent release acceptance. After
the protocol PR is reviewed and signed, conduct the observations, address
demonstrated blockers and retest with fresh beginners. Complete the
independent resource and accessibility reviews and verify all exact-final
merge workflows. Have an independent reviewer record scope, observed
results, limitations and a go/hold decision in a subsequent reviewed
report or linked PR. Cite the final merged SHA and run results in the
acceptance record without making another source commit merely to record
the latest SHA; if a new commit is introduced, recheck it.

A go recommendation requires independent core task completion without
developer intervention, resolved blockers with actual re-observation,
independent resource acceptance, current technical and accessibility
evidence and explicit limitations. A recommendation is not publication:
the steward separately authorizes a version, signed tag and distribution.
Workspace usability does not certify academic readiness, mastery, course
status or universal resource availability.
