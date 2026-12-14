# How Workspace reads and saves files

The [command line](../oee_workspace/cli.py) and browser call the same [Python functions](../oee_workspace/operations.py). Use these functions when you need to read course data or save work without starting a browser session. They return data to the caller without printing it.

Pass an existing study directory as a `Path`. Workspace resolves relative paths inside that directory. The [launcher](../oee_workspace/launcher.py) checks the curriculum lock before starting a session. The installed command keeps study files separate from the application and runtime. Only the test harness accepts a temporary lock and store.

## Choose an operation

| Operation | Result |
| --- | --- |
| `read_course` | Course data from the verified Toolkit export |
| `read_course_resources` | Course data, any available guide and a notice about missing resources |
| `plan_course` | Preview of the study directory, course source and files to create or keep |
| `publish_course_plan` | Relative paths of the files created after a second check |
| `create_note` | Relative path of the Markdown note. A preview writes nothing. |
| `check_resource_map` | Verified map and warning count |
| `read_assessment_context` | Verified original requirements and source context |
| `read_assessment_requirements` | Work, criteria, evidence, outcome IDs and applicable signed-source excerpts for one assessment |
| `create_attempt` | New unevaluated attempt path and source identity |
| `read_attempt` | Learner attempt, actual outcome scope, reported evaluation and current revision |
| `update_attempt` | Explicit revision-checked change to an existing attempt |
| `check_attempt` | Problems with an invalid or incomplete attempt |
| `evidence_status` | Evidence summary and counts without changing any records |
| `export_attempts` | Selected JSON export path and record count |

## Preview course files before writing

Keep the plan returned by `plan_course` in trusted Python code. After the user confirms the preview, pass that original plan to `publish_course_plan`. Never reconstruct a plan from a browser request.

The preview fixes the lock and store paths. Before creating files, Workspace checks the source again and builds a second plan with the same directory, selections and options. Request a new preview if the source, proposed content or set of existing files changes.

Workspace checks each destination before writing and creates only missing files. It keeps existing files even if the learner edited them. If a conflict or interruption stops the operation, preview the course again to see what remains.

## Handle errors

Read `EvidenceIssue.code` and `kind` to distinguish invalid input from an unavailable source. File creation can raise `PublicationError`. The command line converts these errors to messages and exit codes. Callers still need to handle unexpected I/O errors.

`check_attempt` and `evidence_status` can return results that include invalid or incomplete records. Check the individual results and counts before reporting success.

## Read requirements and edit an attempt

`read_assessment_requirements(root, code, assessment_id)` exposes the original
work, criteria and evidence fields from the verified Toolkit export. The
`reviewedRequirements` and `optionalPractice` lists carry original Markdown
and permanent source links. When the assessment needs manual interpretation,
`documents` supplies the full applicable course and briefs with an
`interpretationNotice`.

`create_attempt` assigns an ID and records the source of the requirements. An
optional `outcome_ids` list narrows the attempt to the outcomes it addresses.
Call `read_attempt(root, path)` before editing. Pass the returned `revision` as
`expected_revision` to `update_attempt` with the edits to apply. Use
`artifact_paths` for existing POSIX-relative learner paths and `observations`
for pairs of observation kind and summary. Use `ReportedEvaluation` for a
decision supplied by a learner or reviewer. Use `clear_evaluation=True` to
explicitly return the attempt to an unevaluated state. When changing the
outcomes addressed by a reviewed attempt, supply a new report or clear the
prior evaluation.

An edit preserves the attempt ID, recorded date, pinned source and
optional assistance. It verifies all referenced files and any recorded hashes
and records hashes for new attachments. A revision conflict raises
`EvidenceIssue` with kind `conflict`. Reopen the attempt to get its latest
revision before retrying. The revision check detects changes from ordinary
manual edits and serializes Workspace updates to the same attempt. If an
interrupted process leaves `.<attempt filename>.lock` beside the attempt,
confirm that no edit is active before removing the lock and reopening the
record.

## Export selected attempts

Each attempt shows the reported decision, evaluator label, limitations and outcome IDs. A reported decision doesn't change course completion. Pass the selected attempts and a new destination to `export_attempts`. The command line displays `EXPORT_PRIVACY_NOTICE` so the learner can review the contents before sharing the JSON file.
