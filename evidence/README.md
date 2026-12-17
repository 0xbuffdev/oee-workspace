# Keep evidence of an assessment

An attempt is a record of one try at an assessment. You can save your work before anyone has reviewed it. Each attempt has its own ID, so a second try leaves the first one in place.

## Save a practice attempt

1. Open the course outline, choose an assessment such as **SEF1-AS1** and read what you need to make and how someone will review it.
2. Choose **Start a new attempt**. Check which outcomes this attempt covers.
3. Under **Add evidence**, enter the path to a file you already saved in your study folder, such as `notes/first.md`. Describe what you observed and choose **Add evidence**.
4. Check **Attached local files** and **Observations**. You can leave the attempt unevaluated.

## Export just the attempts you choose

1. Open **Evidence** and choose **All records**. Workspace starts with every valid attempt checked. Filtering the list doesn't limit the export.
2. For each attempt you want to leave out, clear its checkbox in **both** the list of records and **Export selected attempts**. Match the first eight characters of the ID to find the same attempt in both places.
3. Review the checkboxes before you export. A check in either place includes the attempt. The count above the boxes can stay the same when you clear them.
4. Enter a new filename such as `practice.json` and choose **Write local JSON export**. If that name is already in use, choose another. Workspace keeps the earlier file.
5. Open `exports/practice.json` in your study folder with a text editor. Check the attempt IDs and read the text before sharing it. If you wanted one attempt, confirm the file contains only that one.

The JSON file contains your selected records, including your observations and references to local files. Workspace uploads nothing. Share supporting files separately if a reviewer needs them.

## Say if you used help for an attempt

You can say whether you used help from another person or from a tool, including an AI assistant, to do the work in an attempt. This is optional. On the attempt page, use **Help you used**. Choose **No help used**, **AI assistant**, **Help from another person**, or **Another tool**, and add a short note if you want to. You may name a tool. You do not have to name a provider, model, or version. The note can be at most 280 characters.

In a terminal, add `--assistance-class` and `--assistance-summary` to `evidence init` or `evidence update`. Use `--clear-assistance-declaration` with `evidence update` to remove what you saved.

Workspace shows your declaration as your own report. It cannot check whether the help was used, and the declaration does not change the evaluation on the attempt. If you do not declare anything, the attempt reads **Not declared yet**. That does not mean no help was used. Only a declaration of **No help used** says that.

The declaration stays in your study folder. It travels in an export only when you select that attempt.

## Read the assessment requirements

The [OEE Evidence Rules](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/spec/evidence-rules.md) and the signed course define the requirements. The **Manual review required** notice means you need to read the full course, its shared rules and any linked briefs. For this release, Toolkit 0.3.0 provides the source documents without highlighting which lines apply.

For example, SEF1 requires AS1, AS2 and AS4. For AS4, outcome SEF1-O8 asks you to connect a historical change to your own diagram or trace. Check which sources you need and explain which effects they document and which you inferred.

You can read the same requirements offline in a terminal. After [setup](../docs/VERIFIED-SETUP.md), run these commands inside your study folder.

```sh
oee-workspace evidence requirements --course SEF1 --assessment SEF1-AS4 --dest .
oee-workspace assessment-context SEF1 --dest .
```

The second command returns JSON with the original Markdown and source details. Reading either view leaves your attempts unchanged.

## Create, check and export

If you prefer the terminal, run this command once for each new attempt.

```sh
oee-workspace evidence init --course SEF1 --assessment SEF1-AS1 --dest .
```

Copy the ID from the filename, leaving off `.json`. [Attach your work](../docs/CLI-SETUP.md#read-requirements-and-save-an-attempt), then replace `ATTEMPT-UUID` below with that ID. Choose a fresh output name for each export.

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

Decision coverage means every required assessment and outcome pair has a reported decision. Some decisions may conflict or describe work that still needs revision. Workspace tracks study activity separately and doesn't award grades or certificates. The Evidence page in the browser shows the same per-course coverage, read-only, under **Required decision coverage**.
