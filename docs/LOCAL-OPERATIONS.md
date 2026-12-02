# Shared local application operations

The CLI formats output and maps errors to exit codes. The reusable functions
in `oee_workspace.operations` take explicit learner roots, validated paths and
optional reviewed release lock and installed store paths. They return structured
Python values and do not print, start a server or open a browser.

| Operation | Result |
| --- | --- |
| `read_course` | Verified Toolkit course export projection |
| `read_course_resources` | Course projection, optional guide and availability notice |
| `plan_course` | Read-only plan with selected root, source and file dispositions |
| `publish_course_plan` | Created relative paths from a fresh trusted local plan |
| `create_note` | Relative Markdown path; preview writes nothing |
| `check_resource_map` | Verified map and warning count |
| `read_assessment_context` | Verified original requirements and source context |
| `create_attempt` | New unevaluated attempt path and source identity |
| `check_attempt` | Existing record diagnostic, including invalid/incomplete states |
| `evidence_status` | Existing read-only evidence projection and counts |
| `export_attempts` | Selected JSON export path and record count |

Callers pass an existing learner directory as a `Path`; relative learner paths
are resolved against it, not against the current working directory. Explicit
lock and store overrides retain the CLI's trusted local selection semantics.
The application templates, scripts and reviewed maps stay in the installed
application tree. Note creation does not require a curriculum installation.

Use the returned course plan only within trusted local Python code and publish
it without modification after explicit confirmation. Do not deserialize a
plan from a request. Explicit lock and store paths are fixed at preview time.
Before writing any files, publication builds a fresh plan using the same root,
selection and options. It verifies the current source and compares source
identity, generated content and destination dispositions. A missing or changed
selection, a changed generated plan or a newly created or removed destination
requires a fresh preview. Existing learner files that remain in place are
preserved even if their contents were edited. Each write also rechecks path
safety and never replaces existing files; on interruption or conflict,
generate a fresh plan to finish any remaining work. Other writes likewise use
the existing no-clobber publisher. This is not a hostile-process sandbox.

Domain rejection and unavailable-source errors retain `EvidenceIssue.code`
and `kind`; low-level path publication failures may raise
`PublicationError`. The CLI maps these to its established diagnostics and
exit codes. Unexpected I/O or implementation errors still propagate to the
caller. Evidence check and status return diagnostic projections even when
individual records are invalid or incomplete; inspect their outcomes and
counts. These projections never establish achievement.

No new course parser, evidence schema, grading authority, study-state format,
artifact-link editing or attempt-update interface is introduced here. The
existing manual editing workflow remains available; conflict-checked editing
and navigation are separate work. The operations are local and offline after
verified source installation.
