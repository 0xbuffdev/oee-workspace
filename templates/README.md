# Workspace templates

Use these files to organize your study. The course tells you what to submit.

## Template directories

| Path | Purpose |
| --- | --- |
| `course-workspace/` | CLI templates for course labs, exercises and notes |
| `project-workspace/` | Optional files to copy for project design, evaluation, reflection and authorization |
| [`../progress.md`](../progress.md) | Optional journal to copy into your study folder |

Run [`oee-workspace course add`](../docs/CLI-SETUP.md#create-course-folders) to create a course note and optional lab or exercise logs. For project courses it creates a source brief. Other templates can be copied manually when useful. Workspace saves your place separately from `progress.md`. For work requiring formal security-test authorization, copy `project-workspace/authorization.md` manually and keep confidential approvals outside the repository.

## Relationship to OEE

The canonical specification, curriculum, course requirements, and project briefs stay in the [OEE repository](https://github.com/0xbuffdev/open-engineering-education).

Templates may link to canonical OEE documents, but they must not become competing sources of course requirements.

## Generated files are independent copies

A generated workspace is a snapshot of its template at the time of generation. Changing a template does not update files that were generated earlier.

Check changes in a disposable study folder.

1. Make the change here.
2. Run the generator against a clean workspace.
3. Confirm the generated file contains the expected links and content.
4. Confirm the generator does not overwrite existing learner files.
5. Update the documentation if the generated layout or behavior changes.

## Learner ownership

Edit your own copies in your study folder. Keep personal work out of the application repository.

Never include credentials, secrets, or private learner data in a template.
