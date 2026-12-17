# Notes and technical retrospectives

A note can be a single question. A file ending in `.md` is a Markdown file. You can write ordinary text in it.

1. [Choose a lesson](../README.md#try-your-first-lesson) and select **Set as current topic**.
2. Go to **Notes → New note**. Enter a filename such as `first.md`. To keep notes together, enter a relative path such as `SEF/SEF1/resources.md`. Write your question and choose **Create note**.
3. Use **Link to SEF1 1.1** if you're on the first lesson. The button shows the topic you've selected. You can also return to the topic, enter `notes/first.md` under **Link existing local file path** and choose **Link work**.
4. To change the note, open it in **Notes**, edit the text and choose **Save note** before switching to **Preview** or leaving the page.

Workspace lists the note under **Files linked to this topic** on the lesson page. To record that you've studied the topic, choose **Mark as studied** separately. Linking a note and marking a topic as studied are two separate steps.

The browser editor opens `.md` files anywhere under `notes/`, including the course folders below. Use a text editor for very large notes. If a save fails, [keep your draft and recover the note](../docs/VERIFIED-SETUP.md#recover-a-note-after-an-interrupted-save).

## Create your course notes

To create a course note, [install Workspace](../docs/VERIFIED-SETUP.md) and open a terminal inside your study folder. The dot in `--dest .` means that folder.

```sh
oee-workspace course add SEF1 --dest .
```

The command creates `notes/SEF/SEF1/resources.md` if missing. It preserves existing files and does not create lab or exercise folders unless requested. SEF1 has no approved reading plan yet. You can add your own references to the note.

The course page in the browser offers the same preview and creation under **Course workspace files**.

## Suggested structure

```text
notes/<program>/<COURSE_CODE>/
  resources.md
  summary.md
  retrospective.md
  weekly.md
```

Use only the files that help you study. Link to the course for its requirements and use your notes to explain what you tried.

## Resource log

`resources.md` records the exact materials you used: book edition and section, URL and access date, paper or specification version, tool and runtime versions, and hardware where it affects a result. Record unavailable resources and the substitute you chose. Do not paste long copyrighted excerpts.

## Course summary

Write a summary when you have completed the course's required work. Explain what you can now demonstrate and link to the files that show how you did it.

Here is one way to organize a summary.

````markdown
# <Course code> — Summary

## Mental model

Explain the central mechanism in your own words.

## Concepts I can explain

List the key concepts and give an example for each.

## Evidence

Link to relevant labs, exercises, project work, tests, and reports.

## Failure or misconception corrected

Describe one prediction, assumption, or implementation decision that
changed after you examined the evidence.

## Optional reflection

- [ ] I can demonstrate the required outcomes.
- [ ] The required artifacts can be reproduced.
- [ ] I can explain the design decisions and limitations.
- [ ] The evidence links are complete.

## Remaining gaps

Identify what is still unclear and the next action that will address it.
````

## Technical retrospective

Think of a time when your result surprised you.

- What did you expect to happen?
- What happened when you tried it?
- Which observation changed your mind?
- What did you change, and how did you check the result?
- What would you try first next time?

For example, if a diagram didn't match your circuit's output, record the input you used and the first point where the result differed from your prediction.

## Optional weekly log

For longer projects, try a short weekly entry.

```markdown
### Week of YYYY-MM-DD

- Time spent:
- Work completed:
- Evidence produced:
- Current blocker:
- Key lesson:
- Next smallest deliverable:
```

## Review practices

- Write in your own words.
- Prefer diagrams, examples, traces, and failure analyses where they communicate the idea more clearly than long prose.
- Link to actual artifacts or commits.
- Separate observations from assumptions.
- Record uncertainty and limitations.
- Keep secrets, personal data, and sensitive logs out of public commits.
- Revisit a summary when you need to recover an idea rather than restarting the entire course.
