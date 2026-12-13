# Projects and portfolio work

An OEE project is where you apply what you have learned, make engineering decisions and show how you tested them. The requirements come from the [OEE curriculum](https://github.com/0xbuffdev/open-engineering-education/tree/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum), including its project brief, prerequisites, assessment criteria and evidence rules.

## Create a project workspace

To create the SEF10 project brief, [install Workspace](../docs/VERIFIED-SETUP.md) and open a terminal inside your study folder. The dot in `--dest .` means that folder.

```sh
oee-workspace course add SEF10 --dest .
```

Workspace creates a course note and `projects/SEF10/BRIEF.md`. The brief identifies the release and links to the original course. Read its entry conditions and assessment criteria before you begin. Add your code and tests alongside the brief. Copy any [project templates](../templates/README.md) you find useful.

The command accepts OEE course codes and leaves existing files intact. For a personal project outside the curriculum, create a separate directory yourself.

## Before implementation

Record the problem, intended users, expected behavior, constraints and acceptance criteria. Decide what evidence a reviewer will need. For authorized testing, document the permitted systems, scope and stop conditions first.

The project README should give the setup, build, test, demonstration, evaluation and teardown instructions needed to reproduce your work.

## What to document

| Area | What a reviewer should find |
| --- | --- |
| Correctness | Normal, boundary, invalid-input and failure tests with results |
| Design | Component responsibilities, interfaces, decisions and trade-offs |
| Reproducibility | Versions, fixtures and commands needed to repeat the work |
| Evaluation | Claim, criteria, method, results and limitations |
| Security and privacy | Trust boundaries, permissions, data handling and residual risks |
| Retrospective | Important mistakes and decisions revised after testing |

Use only systems you own or are explicitly authorized to assess when performing security testing. Keep sensitive authorization records, credentials, private data and exploit material out of public version control.

## Completion and portfolio

Complete the required OEE assessments and retain supporting artifacts. A project is not complete merely because it runs or has a generated folder. The CLI does not grade work, verify prerequisite completion or grant certification.

A portfolio case study can explain the problem, design, implementation, tests, evaluation, failures and remaining limits. Link to the evidence for each claim.
