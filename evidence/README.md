# Assessment evidence in your workspace

You can use OEE Workspace to record what you submitted for each assessment attempt, the work it refers to and any evaluation you received. The [OEE Evidence Rules](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/spec/evidence-rules.md) determine what evidence is required.

Workspace records attempts. It does not grade them, establish achievement or issue certificates.

## Record format

The active format is [assessment-attempt schema v2](schemas/attempt-v2.schema.json). Each record has a UUIDv4, UTC timestamp, exact OEE release and course identity, one required assessment ID and its outcome references. Optional fields describe artifacts, observations, assistance and evaluation.

New attempts start with an empty artifacts list, an empty observations list and a null evaluation. An evaluation may be self-reported or attributed to a reviewer; the CLI does not authenticate that identity.

References to files inside your Workspace are relative paths. You can include SHA-256 hashes to detect changed bytes. External HTTP(S) references are display-only and are never fetched. Do not point a local artifact outside the learner directory or include private credentials.

## Read the assessment requirements

After [setting up the CLI](../docs/CLI-SETUP.md), run:

```sh
python -m oee_workspace assessment-context SEF1
```

Replace `SEF1` with your course code. The JSON includes the original course Markdown, required linked briefs and the source identity. You can read the same course using the release-specific link in your generated notes.

In [curriculum 2026.12.1](../docs/OEE-RELEASE-TRUST.md), SEF1 requires AS1, AS2 and AS4. Toolkit 0.3.0 returns empty `reviewedRanges` for this revision. Read the full course, including the shared rules. For AS4, outcome SEF1-O8 asks you to connect a historical change to your own diagram or trace. Check the original instructions for source requirements and how to distinguish documented effects from your own inferences.

```sh
python -m oee_workspace evidence requirements --course SEF1 --assessment SEF1-AS4 --dest .
```

[Keep November attempts](../docs/VERIFIED-SETUP.md#keep-studying-on-2026111) with their original SEF1-AS3 identifier and source. Only that course revision uses November's reviewed line ranges. Renaming a record cannot establish evidence for O8.

If `applicability` is `manual-resolution-required`, read the complete course and relevant briefs yourself, including any applicable OEE specification rules. Workspace has no reviewed range index for that source. The command only reads source data; it never creates an attempt or determines whether you passed.

## Create, check and export

After [installing the signed curriculum](../docs/CLI-SETUP.md), run from your Workspace root:

```sh
python -m oee_workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
```

The command prints the new attempt file, such as `evidence/SEF/SEF1/SEF1-AS1/ATTEMPT-UUID.json`. Open it, keep the canonical identifiers unchanged and add links to files you actually created. Replace the UUID placeholder in the following commands:

```sh
python -m oee_workspace evidence check --path evidence/SEF/SEF1/SEF1-AS1/ATTEMPT-UUID.json --dest .
python -m oee_workspace status --course SEF1 --dest .
python -m oee_workspace export --dest . --attempt ATTEMPT-UUID --output exports/selected.json
```

The validator checks record shape, release identity, required assessment references and local artifact paths and hashes. Missing files, incorrect hashes and invalid source references fail the check. It does not execute your programs.

`status` shows locally recorded attempts and evaluation decisions. `export` writes only the selected JSON records to a new local file; it never includes the referenced artifact bytes or overwrites an existing output file. Share supporting work separately when required.

Use the default `oee-curriculum.lock.json` from the selected `--dest` workspace, or select a reviewed `--lock` and already verified `--store` explicitly. An explicit lock must match the workspace lock if one exists. An absent release cannot be replaced with a Git checkout or automatically fetched.

## Privacy and assessment claims

Keep work you do not want public in a private repository. Review exports and attached files before sending them to an assessor. A structural check or a reviewer name written in JSON does not prove that the course was completed.

Status discovers only canonical attempt paths of the form
`evidence/PROGRAM/COURSE/ASSESSMENT/UUID.json` (lower-case UUIDv4).
Unrelated JSON and the schema directory are ignored. Malformed canonical
records remain visible with diagnostics, and duplicate UUID filenames
invalidate the affected records even when one cannot be parsed.

Status separates recorded preparation references from reported decisions:
unevaluated, met, not met and insufficient. A reported decision is scoped
to the attempt's actual outcome IDs. Each valid attempt shows its reported
decision, evaluator kind, unverified reviewer label, limitations and outcome
scope. Required decision coverage is recorded only when every required
assessment/outcome pair has a reported decision; conflicting or negative
decisions do not establish mastery. Study activity is not tracked by evidence
status.

The CLI preserves existing learner work. It does not repin evidence, convert attempt formats, revise old assessments, upload records or make academic decisions on your behalf.
