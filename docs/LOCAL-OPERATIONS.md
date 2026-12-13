# Shared local application operations

The [command handlers](../oee_workspace/cli.py) and browser use the same [file and assessment operations](../oee_workspace/operations.py). The installed command supplies the application lock and runtime store. The [launcher](../oee_workspace/launcher.py) checks the study folder and starts the browser session. Operations return structured values without printing or starting a server.

| Operation | Result |
| --- | --- |
| `read_course` | Verified Toolkit course export projection |
| `read_course_resources` | Course projection, optional guide and availability notice |
| `plan_course` | Read-only plan with selected root, source and file dispositions |
| `publish_course_plan` | Created relative paths from a fresh trusted local plan |
| `create_note` | Relative Markdown path; preview writes nothing |
| `check_resource_map` | Verified map and warning count |
| `read_assessment_context` | Verified original requirements and source context |
| `read_assessment_requirements` | Work, criteria, evidence, outcome IDs and applicable signed-source excerpts for one assessment |
| `create_attempt` | New unevaluated attempt path and source identity |
| `read_attempt` | Learner attempt, actual outcome scope, reported evaluation and current revision |
| `update_attempt` | Explicit revision-checked change to an existing attempt |
| `check_attempt` | Existing record diagnostic, including invalid/incomplete states |
| `evidence_status` | Existing read-only evidence projection and counts |
| `export_attempts` | Selected JSON export path and record count |

Pass an existing study directory as a `Path`. The operations resolve relative paths inside that directory. The installed command keeps writes out of the application and runtime and checks the folder's release lock. Only the internal test harness accepts disposable lock and store arguments. Templates, scripts and approved maps stay in the application directory.

Keep course plans inside trusted Python code. Publish the original plan only after confirmation. Do not deserialize a
plan from a request. Explicit lock and store paths are fixed at preview time.
Before writing any files, publication builds a fresh plan using the same root,
selection and options. It verifies the current source and compares source
identity, generated content and destination dispositions. A missing or changed
selection, a changed generated plan or a newly created or removed destination
requires a fresh preview. Existing learner files that remain in place are
preserved even if their contents were edited. Each course-plan write rechecks
path safety and requires a new destination. On interruption or conflict,
generate a fresh plan to finish any remaining work.

Domain rejection and unavailable-source errors retain `EvidenceIssue.code`
and `kind`. File publication failures may raise
`PublicationError`. The CLI maps these to its established diagnostics and
exit codes. Unexpected I/O or implementation errors still propagate to the
caller. Evidence check and status return diagnostic projections even when
individual records are invalid or incomplete. Check the individual outcomes and counts before summarizing the results.

## Assessment and attempt operations

`read_assessment_requirements(root, code, assessment_id)` exposes the original
work, criteria and evidence fields from the verified Toolkit export. The
`reviewedRequirements` and `optionalPractice` lists carry original Markdown
and permanent source links. When the assessment needs manual interpretation,
`documents` supplies the full applicable course and briefs with an
`interpretationNotice`.

`create_attempt` generates the attempt identity and source provenance. An
optional `outcome_ids` list narrows the attempt to the outcomes it addresses.
Call `read_attempt(root, path)` before editing. Pass the returned `revision` as
`expected_revision` to `update_attempt` with the edits to apply. Use
`artifact_paths` for existing POSIX-relative learner paths and `observations`
for pairs of observation kind and summary. Use `ReportedEvaluation` for a
decision supplied by a learner or reviewer. Use `clear_evaluation=True` to
explicitly return the attempt to an unevaluated state. When changing the
outcomes addressed by a reviewed attempt, supply a new report or clear the
prior evaluation.

The update path preserves the attempt ID, recorded date, pinned source and
optional assistance. It verifies all referenced files and any recorded hashes
and records hashes for new attachments. A revision conflict raises
`EvidenceIssue` with kind `conflict`. Reopen the attempt to get its latest
revision before retrying. The revision check detects changes from ordinary
manual edits and serializes Workspace updates to the same attempt. If an
interrupted process leaves `.<attempt filename>.lock` beside the attempt,
confirm that no edit is active before removing the lock and reopening the
record.

An attempt view shows the reported decision, evaluator label, limitations,
and the actual outcome IDs addressed. Course completion stays independent
of these reports. The selected JSON export uses an explicit destination
and the CLI presents `EXPORT_PRIVACY_NOTICE` for review before sharing.
