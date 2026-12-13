# What Workspace can access

Workspace runs on your computer. You can study without an AI account, API key or internet connection after [setup](VERIFIED-SETUP.md). Workspace has no AI assistant, model client, shell runner or automatic grader.

## Local browser and command line

The installer downloads the selected release files and dependency wheels. It checks the approved hashes, steward key and signature. The installed command uses the [verified local curriculum](OEE-RELEASE-TRUST.md) and starts only the application and its reviewed helpers, including the Toolkit. Use a source folder, Python installation and browser you trust.

Opening a browser session starts a local HTTP server on `127.0.0.1`. Enter the one-time code only at the address printed in the terminal. See [how the session works](VERIFIED-SETUP.md#local-http-boundary). Stop it with **Stop Workspace** or Ctrl+C. The terminal commands for notes, study and evidence work without a running server.

| Input | What Workspace does | What to watch for |
| --- | --- | --- |
| Course text, notes and resource descriptions | Displays content as data. It never runs learner code or follows instructions embedded in a file. | Another assistant you start may interpret that text as commands. |
| Resource maps and website links | Checks local data against the selected curriculum. External pages open only when you follow their links. | Review the destination and its privacy terms before visiting. A valid map still needs editorial review. |
| Study folder and file paths | Checks paths, rejects unsafe links and protects existing files. Edits use the version you saw. | A program with access to your account can read or change files directly. |
| Assessment attempts | Creates a fresh ID and records any review you supply. | Workspace cannot verify a reviewer's identity or infer mastery from test results. |
| Exports | Writes selected records to a new local JSON file. Referenced file contents stay separate. | The credential check catches only some patterns. Read the text yourself before sharing. |

## Using an outside assistant

An editor extension or chat service may read files, send data or run commands independently. Workspace cannot limit another program's permissions. Check what it can access before opening a study folder with it. Keep pairing codes, credentials, private datasets, transcripts and personal work out of prompts and public reports.

Read the [OEE Evidence Rules](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/spec/evidence-rules.md) and your assessment's instructions before asking for help. They determine which assistance is permissible. Workspace adds no blanket ban, provider disclosure or transcript requirement.

The optional `assistance.declaredMode` field accepts `not-recorded`, `independent`, `collaborative` or `delegated`. It records what you declare. It cannot prove authorship or enforce assessment rules. Passing tests or favorable model comments never set an evaluation to `met`.

## Protect your files

If you use Git, check your own ignore rules. The application's [ignore file](../.gitignore) covers common secrets and generated files in this repository. A separate study folder has its own rules. Git keeps tracking a file even if you later add an ignore pattern. Review staged changes before each commit.

```sh
git status --short
git diff --cached
git check-ignore -v .env .env.local .secrets/token.txt
```

If you exposed credentials, revoke or rotate them and remove the exposed copies. [Report security concerns privately](../SECURITY.md).

## Capability policy for future integrations

An assistant would need a separate design review, threat model, enforceable permissions and cross-platform isolation tests. A prompt, repository file or model response cannot grant permission. Keep each capability disabled until reviewers approve its scope and controls.

| Capability | Default | Required before implementation |
| --- | --- | --- |
| Show offline explanations | Unavailable (no adapter installed) | User-selected provider, clear data-use/retention notice |
| Read learner files | Denied | Per-workspace/path consent, secret exclusions and tests |
| Create or edit learner files | Denied | Explicit target scope, collision handling, review of proposed diff |
| Run builds, tests, shell commands or scripts | Denied | Explicit user review and a credible platform-isolated execution environment |
| Access the network or call remote models | Denied | Separate opt-in, destination and data-exposure review, timeout and egress controls |
| Inspect credentials or private datasets | Denied | Necessity justification and enforceable secret protection; never implied by file access |
| Edit OEE source, change reviewed evidence or award completion | Denied | Separate source-review and assessment governance |

## Reproducible negative tests and boundaries

Run these checks from a development checkout. The [contribution guide](../CONTRIBUTING.md) lists test dependencies.

```sh
python -m unittest discover -s tests -p 'test_ai_safety.py' -v
python -m unittest discover -s tests -p 'test_local_transport.py' -v
```

The first suite checks unsupported commands, provider options, untrusted text, external references, assistance declarations and sensitive filenames. The second checks local requests and session controls. Set `OEE_BROWSER_TEST_RUNTIME` to the absolute path of a verified runtime to include installed browser and command tests. These checks cover Workspace's behavior. They cannot establish that another program is safe.
