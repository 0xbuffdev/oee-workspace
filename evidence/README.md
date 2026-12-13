# Keep evidence of an assessment

Open a course outline and select an assessment. Read the work, criteria and evidence it calls for. Choose **Start a new attempt** when you're ready to record your work. Each attempt has its own ID, so you can keep several tries at the same assessment.

**Evidence** lists your attempts. Select the ones you want to share, give the export a new filename and choose **Write local JSON export**. Open the file in `exports/` and review it before sharing. It contains the records you selected, including text you wrote. Send supporting files separately if the reviewer needs them. Workspace uploads nothing.

## Read the assessment requirements

The [OEE Evidence Rules](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/spec/evidence-rules.md) and the signed course define the requirements. The **Manual review required** notice means you need to read the full course, its shared rules and any linked briefs. Toolkit 0.3.0 supplies no reviewed line ranges for this release.

For example, SEF1 requires AS1, AS2 and AS4. For AS4, outcome SEF1-O8 asks you to connect a historical change to your own diagram or trace. Check which sources you need and explain which effects they document and which you inferred.

You can read the same requirements offline in a terminal. After [setup](../docs/VERIFIED-SETUP.md), run these commands inside your study folder.

```sh
oee-workspace evidence requirements --course SEF1 --assessment SEF1-AS4 --dest .
oee-workspace assessment-context SEF1 --dest .
```

The second command returns JSON with the original Markdown and source details. Reading either view leaves your attempts unchanged.

## Create, check and export

To start an attempt from the terminal, run the following command once for each new attempt.

```sh
oee-workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
```

Copy the ID from the filename. [Attach your work](../docs/CLI-SETUP.md#read-requirements-and-save-an-attempt), then replace `ATTEMPT-UUID` below with that ID. Choose a fresh output name for each export.

```sh
oee-workspace evidence check --path evidence/SEF/SEF1/SEF1-AS1/ATTEMPT-UUID.json --dest .
oee-workspace status --course SEF1 --dest .
oee-workspace export --dest . --attempt ATTEMPT-UUID --output exports/selected.json
```

Repeat `--attempt` to include another record. The checker verifies the record, course identity, assessment references, file paths and any recorded hashes. Missing files and changed hashes fail the check. Workspace never runs the attached programs.

## Record format

Each [version 2 record](schemas/attempt-v2.schema.json) stores a UUIDv4, UTC timestamp, release and course identifiers, one required assessment and the outcomes addressed. It starts with no artifacts, observations or evaluation. You can add references to files inside the study folder, web addresses, observations, assistance and an evaluation. Workspace displays web addresses without fetching them.

Status looks for `evidence/PROGRAM/COURSE/ASSESSMENT/UUID.json` with a lowercase UUIDv4. It skips unrelated JSON and reports malformed records. A duplicate ID invalidates the affected records even when one file cannot be parsed.

## Interpret status

An attempt can be unevaluated or carry a reported decision of `met`, `not-met` or `insufficient`. Each report applies only to its listed outcomes. Check who supplied the decision, its scope and any limitations. Workspace cannot verify a reviewer's identity.

Decision coverage means every required assessment and outcome pair has a reported decision. Some decisions may conflict or describe work that still needs revision. Workspace tracks study activity separately and doesn't award grades or certificates.
