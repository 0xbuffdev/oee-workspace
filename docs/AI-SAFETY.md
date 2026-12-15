# What Workspace can access

You can study offline after [setup](VERIFIED-SETUP.md). Workspace doesn't need an AI account or an API key. It has no built-in assistant and doesn't run your code or grade your work.

## When Workspace connects to the internet

[Check the installer](VERIFIED-SETUP.md#check-the-installer) before you run it. Setup downloads the [signed curriculum and software](OEE-RELEASE-TRUST.md) and checks them against the approved hashes, public key and signature. You can also request a download during an update or online repair. During study, Workspace uses the files on your computer. Your browser visits outside sites only when you follow a link.

Collaboration is the one exception during study, and only when you start it yourself (`oee-workspace share` or **Start collaboration** in the panel): Workspace then opens one outbound connection to the relay named in the panel, and invited guests connect to that relay — never to your local server, notes or evidence. The relay operator can read chat and shared lessons in this phase; the panel and guest page say so. Studies that never start a session make no such connection.

## Who can open a session

Workspace starts a local web server at `127.0.0.1`. Enter the one-time code only at the address in your terminal. Keep both private. When you're done, choose **Stop Workspace** or press Ctrl+C in the terminal. Closing the tab can leave the session running.

Use a browser and computer account you trust. Other programs with access to your account may read your files directly. See [how the browser session works](VERIFIED-SETUP.md#local-http-boundary). You can also [study from the terminal](CLI-SETUP.md) without running the server.

## What stays on your computer

| Input | What Workspace does | What to watch for |
| --- | --- | --- |
| Course text, notes and resource descriptions | Displays content as data. It never runs learner code or follows instructions embedded in a file. | Another assistant you start may interpret that text as commands. |
| Resource maps and website links | Checks local data against the selected curriculum. External pages open only when you follow their links. | Review the destination and its privacy terms before visiting. A link can point to the right lesson and still be unsuitable for a beginner. |
| Study folder and file paths | Checks paths, rejects unsafe links and protects existing files. Edits use the version you saw. | A program with access to your account can read or change files directly. |
| Assessment attempts | Creates a fresh ID and records any review you supply. | Workspace cannot verify a reviewer's identity or infer mastery from test results. |
| Exports | Writes selected records to a new local JSON file. Referenced file contents stay separate. | The credential check catches only some patterns. Read the text yourself before sharing. |
| Collaboration sessions | Only after you start one: connects to the relay shown in the panel and exchanges join requests, roles, presence and ephemeral chat through it (shared lessons arrive in a later phase). Guests hold no local session credential and cannot open your server, notes or evidence. | The relay operator can read chat and shared lesson content in this phase. Chat is kept only in memory while the room is live and discarded when it ends. Share invitation links privately; revoke a link to cut everyone admitted under it. |

## Using an outside assistant

An editor extension or chat service may read files, send data or run commands independently. Workspace cannot limit another program's permissions. Check what it can access before opening a study folder with it. Keep pairing codes, credentials, private datasets, transcripts and personal work out of prompts and public reports.

Read the [OEE Evidence Rules](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/spec/evidence-rules.md) and your assessment's instructions before asking for help. Check what help you may use and what you need to disclose. Workspace itself doesn't require a transcript or the name of a provider.

The optional `assistance.declaredMode` field accepts `not-recorded`, `independent`, `collaborative` or `delegated`. It records what you declare. It cannot prove authorship or enforce assessment rules. Passing tests or favorable model comments never set an evaluation to `met`.

## Protect your files

If you use Git, check your own ignore rules. The application's [ignore file](../.gitignore) covers common secrets and generated files in this repository. A separate study folder has its own rules. Git keeps tracking a file even if you later add an ignore pattern. Review staged changes before each commit.

```sh
git status --short
git diff --cached
git check-ignore -v .env .env.local .secrets/token.txt
```

If you exposed credentials, revoke or rotate them and remove the exposed copies. [Report security concerns privately](../SECURITY.md).

## For contributors considering an AI feature

Before adding an assistant, document the risks, review the design and test how permissions work on each supported system. Keep each capability disabled until reviewers approve its scope and controls. Only the user can grant permission. Text in a file, prompt or model response cannot do that.

| Capability | Default | Required before implementation |
| --- | --- | --- |
| Show offline explanations | Unavailable (no adapter installed) | User-selected provider, clear data-use/retention notice |
| Read learner files | Denied | Per-workspace/path consent, secret exclusions and tests |
| Create or edit learner files | Denied | Explicit target scope, collision handling, review of proposed diff |
| Run builds, tests, shell commands or scripts | Denied | Explicit user review and a credible platform-isolated execution environment |
| Access the network or call remote models | Denied, except the reviewed opt-in collaboration relay (ADR-0007) when the host starts a session | Separate opt-in, destination and data-exposure review, timeout and egress controls |
| Inspect credentials or private datasets | Denied | Necessity justification and enforceable secret protection. File access alone grants no such permission. |
| Edit OEE source, change reviewed evidence or award completion | Denied | Separate source-review and assessment governance |

## Test the safeguards

Run these checks from a development checkout. The [contribution guide](../CONTRIBUTING.md) lists test dependencies.

```sh
python -m unittest discover -s tests -p 'test_ai_safety.py' -v
python -m unittest discover -s tests -p 'test_local_transport.py' -v
```

The first suite checks unsupported commands, provider options, untrusted text, external references, assistance declarations and sensitive filenames. The second checks local requests and session controls. Set `OEE_BROWSER_TEST_RUNTIME` to the absolute path of a verified runtime to include installed browser and command tests. These checks cover Workspace's behavior. They cannot establish that another program is safe.
