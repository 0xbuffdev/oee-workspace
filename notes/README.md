# Notes and technical retrospectives

In **Notes**, create a short Markdown file such as `first.md`. Explain one idea in your own words and write down what still puzzles you. On the topic page, use **Link work** with `notes/first.md` to find it again when you resume.

The browser editor works with individual files directly under `notes/`. Use a text editor for the optional course folders below.

## Create your course notes

To create a course note, [install Workspace](../docs/VERIFIED-SETUP.md) and open a terminal inside your study folder. The dot in `--dest .` means that folder.

```sh
oee-workspace course add SEF1 --dest .
```

The command creates `notes/SEF/SEF1/resources.md` if missing. It preserves existing files and does not create lab or exercise folders unless requested. SEF1 has no approved reading plan yet. You can add your own references to the note.

## Suggested structure

```text
notes/<program>/<COURSE_CODE>/
  resources.md
  summary.md
  retrospective.md
  weekly.md
```

Use the files you need. Keep notes focused, and avoid duplicating material that is already maintained in the canonical course definition.

## Resource log

`resources.md` records the exact materials you used: book edition and section, URL and access date, paper or specification version, tool and runtime versions, and hardware where it affects a result. Record unavailable resources and the substitute you chose. Do not paste long copyrighted excerpts.

## Course summary

Write a summary when you have completed the course's required work. The summary should explain what you can now demonstrate and link to the artifacts supporting that claim.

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

Use a retrospective to answer these questions.

- The assumption or approach you started with.
- The result you observed.
- The evidence that contradicted or refined your understanding.
- The correction you made.
- What you would do differently next time.

Use concrete examples from your work rather than general statements such as "the project was challenging" or "I learned a lot".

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
