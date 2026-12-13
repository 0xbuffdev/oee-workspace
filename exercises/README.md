# Exercises

Exercises reinforce recall, reasoning, and implementation. They require you to produce an answer or artifact and explain the reasoning behind it, rather than follow a guided demonstration.

## Create an exercise folder

To create an exercise log, [install Workspace](../docs/VERIFIED-SETUP.md) and open a terminal inside your study folder. The dot in `--dest .` means that folder.

```sh
oee-workspace course add SEF1 --dest . --exercises
```

Workspace creates `exercises/SEF/SEF1/README.md` and a course note. It keeps existing files intact. Save your reasoning, tests and results here. Check the course for the required evidence.

## Suggested layout

```text
exercises/<program>/<COURSE_CODE>/
  README.md
  01-<topic>.py
  01-<topic>.test.py
  02-<topic>.md
  03-<larger-exercise>/
    README.md
```

Choose extensions appropriate to the language or format. Use descriptive names and numbering to preserve the intended order.

## Exercise types

These are examples of useful evidence, not additional course requirements. Follow the selected course's published assessment and evidence criteria.

| Type | Possible supporting evidence |
| --- | --- |
| Implementation | Working code, relevant tests, and a complexity or design note where appropriate |
| Derivation | Assumptions, reasoning steps, units, a sanity check, and a limiting case where applicable |
| Trace | Input, intermediate state, output, and a check against observed behavior |
| Debugging | Failing case, minimal reproduction, identified cause, and regression test |
| Security | Authorized scope, minimal reproduction, root cause, fix, and retest |
| Written explanation | Reasoning in the learner's own words, supported by a concrete example |

## Optional programming exercise techniques

For an implementation exercise, choose the techniques that fit the task:

1. Restate the problem in your own words.
2. Produce a complete solution.
3. Test normal, boundary, invalid-input, and relevant failure cases.
4. Explain complexity and trade-offs where applicable.
5. Record a meaningful mistake, failed attempt, or correction.
6. Provide a clear command or procedure for reproducing the result.

Reproducing a solution from memory can help you check your understanding. Follow the course's actual rules on independent work, attribution, assistance and evidence.

## Security exercise requirements

Security exercises must be conducted only against local training targets, systems you own, or systems you are explicitly authorized to test.

- Keep the target isolated and identify the permitted scope.
- Use minimal, non-destructive demonstrations.
- Do not publish credentials, personal data, or sensitive operational details.
- Record relevant authorization before testing.
- Test the correction and retain a regression test where applicable.

## Optional self-check

Use relevant prompts for your own review; this list does not define completion.

- The problem is understood and stated in my own words.
- The solution or implementation is complete.
- Tests or worked cases are recorded.
- Relevant complexity, assumptions, and trade-offs are explained.
- A meaningful failure or correction is documented.
- The work is reproducible.
- No secrets or private data are included.
