# Labs

Labs turn course concepts into practical evidence. Each lab answers one concrete engineering question and produces an artifact, measurement, or diagnostic trace that another person can inspect.

## Create a course lab

After [installing and verifying the published OEE release](../docs/CLI-SETUP.md), run this from your Workspace root:

```sh
python -m oee_workspace course add SEF1 --dest . --labs
```

The command reads the selected OEE course from the verified Toolkit, then creates an optional lab log alongside course notes. It preserves existing files. The curriculum defines the lab requirements; your workspace holds the results.

## Suggested layout

```text
labs/<program>/<COURSE_CODE>/
  README.md
  01-<experiment>/
    README.md
    code/
    data/
  02-<experiment>/
    README.md
    code/
    data/
```

Use numbered directories to preserve the order of experiments. Keep one main question per experiment; split unrelated questions into separate experiments.

Keep data fixtures small. Where large datasets are needed, provide a documented method to obtain or generate them rather than committing large generated files.

## Experiment record

Use the following optional record as a starting point. Keep the sections relevant to the experiment and follow the selected course's actual assessment and evidence requirements:

````markdown
# <Experiment title>

## Question and prediction

What mechanism or hypothesis is being tested? State the expected result
before running the experiment.

## Setup

Record the operating system, relevant hardware, tool versions, dependency
versions, configuration, and input data.

## Procedure

List the commands, inputs, and steps needed to reproduce the result.

## Results

Record measurements, test output, relevant plots, and the location of
the supporting artifacts.

## Interpretation

Explain what happened, whether the prediction held, what the evidence
establishes, and what remains uncertain.

## Next step

Identify the next experiment or engineering change justified by the result.
````

## Suggested lab practices

- Predict before measuring when testing a hypothesis.
- Record the environment. Capture the details that materially affect the result.
- Preserve commands when reproducibility matters to the investigation.
- Repeat measurements where appropriate. Record repetitions, warm-up, variability, and outliers when they affect interpretation.
- Test failure cases when they are relevant to the investigation or required by the course.
- Interpret the evidence. Distinguish observation from explanation.
- Protect data. Use synthetic inputs where practical and redact secrets or private information.
- Isolate security work. Test only systems you own or are explicitly authorized to assess, within the agreed scope.

## What to retain

A useful lab record usually contains:

- An experiment description and prediction.
- The minimal code or commands required to reproduce the result.
- Tests and small fixtures, where applicable.
- Measurements, results, and interpretation.
- Known limitations and the next step.

Before committing, review `git status` and confirm that credentials, sensitive captures, private data, large generated outputs, and unnecessary build artifacts are excluded.
