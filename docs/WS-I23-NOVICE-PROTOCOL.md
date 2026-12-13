# WS-I23 novice observation protocol

Obtain independent review before recruiting anyone. The sessions test how easily a beginner can use Workspace. The protocol follows
[WS-I23](https://github.com/0xbuffdev/context/blob/main/repos/oee-workspace/tickets.md#ws-i23--validate-novice-experience-and-release-readiness)
and [Specification 0006](https://github.com/0xbuffdev/context/blob/main/repos/oee-workspace/specs/0006-local-browser-workspace.md).
The [readiness record](WS-I23-READINESS.md) holds the engineering baseline
and release gates. No observations have been collected.

## Participants and coverage

Recruit consenting adults who are new to programming and have not used
Workspace, its CLI or the OEE curriculum. General computer literacy is
enough; do not recruit only developers, contributors or people already
familiar with terminals. Participation is voluntary, independent of access
to courses, employment, mentorship or assessment, and may stop at any time.

Use the participant's familiar supported operating system and browser.
Arrange at least one independent beginner on each of Windows x86-64,
macOS and glibc Linux with CPython 3.11. This is the proposed minimum
coverage, not a statistically representative sample or performance target.
Seek variation in terminal familiarity, installation permissions and
internet access. Invite users who rely on keyboard or assistive technology
without requesting medical information. Report unavailable coverage rather
than substituting a developer or extrapolating from another OS. For macOS
and Linux, report architecture tested; runner coverage is not proof of every
supported architecture. Repeat affected tasks with fresh beginners after
corrections to avoid learned-workflow bias.

A facilitator observes and keeps private notes; an independent reviewer
checks the sanitized evidence against the task criteria and recommends
go/hold. The implementer may prepare disposable fixtures but must not act
as a successful novice. Coordinate academic questions with the existing
[SEF learner-trial owner](https://github.com/0xbuffdev/open-engineering-education/issues/253)
and [curriculum validation tracker](https://github.com/0xbuffdev/open-engineering-education/issues/280).
Do not recruit a separate academic cohort or treat these short tasks as
course completion.

## Consent and data handling

Before each session, explain the purpose, approximate session scope,
voluntary participation, possible frustration, what will be recorded, who
can see it, deletion timing, and withdrawal. Read or supply the following:

> We are testing whether OEE Workspace is understandable and usable. We
> are not testing your engineering ability or grading you. You can skip
> any task, request help, take a break or stop without giving a reason.
> With your permission, we will record task outcomes, approximate elapsed
> times, help requests and non-identifying difficulties. We will not record
> your screen, voice, personal files or assessment contents. Only reviewed,
> non-identifying summaries may be shared publicly. You may withdraw your
> private observation record before the review summary is published; once
> combined into an anonymous public summary, individual observations may
> no longer be removable.

Obtain affirmative permission for observation and separately for publication
of a non-identifying summary. If permission is absent, do not record or
publish the corresponding evidence. Give each participant a random session
code so they can request withdrawal without providing a name. Keep any
recruitment/consent communications separate from observation notes.
Use a private access-controlled location outside all learner folders,
public repositories, CI artifacts and issue comments. Limit access to the
facilitator and designated independent reviewer. No screen/video/audio
recording, screenshots, raw logs, URLs containing session credentials,
names, emails, device IDs, actual home paths, personal notes, assessment
answers, or real exported evidence are required. Do not send observations
to analytics, AI tools or third-party services.

Use synthetic notes and artifacts in a disposable learner folder. Do not
open a participant's existing personal folders or request account access.
Record only the OS family, architecture, browser family, broad terminal
experience and optional interaction mode needed to interpret the results.
Avoid unique combinations in public reporting. Participants keep their
own work; delete facilitator copies and the private observation records
within 30 days of review (or earlier on withdrawal). Communicate the
withdrawal deadline before consent; defer publication until the participant
has had that opportunity. If observation or publication consent is withdrawn,
exclude that session from the respective evidence and do not count it as
acceptance. Report only aggregate counts, approximate timing ranges and
paraphrased, non-identifying problems that cannot reasonably identify an
individual. Small or distinctive cells must be suppressed.

## Session preparation

- Identify the exact reviewed Workspace commit/source ZIP, Toolkit version
  and curriculum release/manifest using [verified setup](VERIFIED-SETUP.md)
  and the [trust record](OEE-RELEASE-TRUST.md). Record the identity once per
  cohort. No unapproved release, test key or moving main is a substitute.
- Start with fresh application, runtime and study folders.
  Use a clean supported machine or account with ordinary permissions.
  Record whether CPython was already present. Include the download and installation in setup time if needed. Never bypass OS or integrity checks.
- Give only the normal learner [README](../README.md) and
  [verified setup guide](VERIFIED-SETUP.md). The table below is the
  facilitator's task script, not extra click-by-click instructions.
  A learner's own use of those docs counts as independent completion.
- Prepare harmless synthetic note text, a second unrelated attempt for
  selected-export verification, and a separate disposable copy of verified
  assets for controlled failure exercises. Never alter actual trusted assets.
- Follow the same task order and use a local elapsed-time clock. Pause
  timing for breaks, consent administration or facilitator setup; separately
  record acquisition/download waiting time. Stop if distress, data loss,
  security uncertainty or an unrecoverable failure occurs.

## Task script and observed success criteria

Read the goal, allow the learner to choose their route, and check the
observable results without collecting their work. Do not reveal the
success criteria as instructions during the unassisted attempt.

| Task | Goal to give the learner | Observable success |
| --- | --- | --- |
| T1 | Get Workspace ready on this computer using the normal instructions. | Verified setup finishes, application/runtime/learner folders are separate, no required Git/account/payment, no bypassed integrity check. Record actual setup steps. |
| T2 | Open a new local study folder and start studying Foundations. | Observe the learner run `oee-workspace`, create a study folder at the prompt, pair the browser, find SEF1 in the published order and identify the release. |
| T3 | Find something free to read for the first topic and explain where you would begin. | Select first topic, identify actual optional resource and exact title/locator, explicitly open it if connected, recognize free/optional and source limitations. Record inaccessible links rather than pretend reading occurred. |
| T4 | Keep a short practice note and link a piece of work. | Synthetic Markdown saved in the learner folder, existing safe file linked, activity is not described as passing an assessment. |
| T5 | Stop Workspace, disconnect from the internet, then come back to the same topic. | The learner stops the session and runs `oee-workspace` from another directory. The same topic and note return offline. The learner can tell which links need a connection. |
| T6 | Find what the first assessment actually asks for and save a practice attempt. | Signed SEF1 requirements/source located, work/criteria/evidence distinguished, attempt with synthetic local artifact and observation saved unevaluated; no grade or mastery implied. |
| T7 | Share only the practice attempt you choose, without sharing unrelated work. | Select one of two attempts, export to a new local JSON file; inspect locally that only selected record is present and no artifact bytes or upload. Understand the privacy notice. |
| T8 | Continue studying if the browser or an optional resource is unavailable. | The learner opens the local address manually or reads a saved Markdown note. A topic without a reading plan still shows its objective. |
| T9 | Recover after a conflicting note change or an interrupted save. | In a controlled disposable scenario, both versions remain recoverable, existing bytes are protected, actionable recovery is followed without blind overwrite. |
| T10 | Try to export to a filename that already exists, then finish the session. | Collision is refused, existing bytes unchanged, new destination works, explicit stop invalidates the listener/session. |

For T3, record a blocked task if the first reading has no approved map. The December proposal is still a draft. Do not supply a link from the draft or count an explanation from the facilitator as discovery. Repeat T3 after activation.

For T8, simulate failed default browser opening without altering system
security settings, or use a controlled facilitator-prepared launcher failure.
Record whether the learner actually used manual URL entry; merely telling
them it exists is not a pass. For T9, the facilitator may arrange a competing
edit or interrupted write in the disposable workspace between tasks, but
must not guide the learner's recovery steps. Record the scenario precisely
at a non-identifying level. Use separate technical checks for tampered
assets, wrong locks, hostile requests and injected faults; do not ask
beginners to execute attack tests or bypass security. Restore only the
disposable copy after controlled negative cases.

Run T2–T10 keyboard-only where practical; repeat essential controls with
a screen reader and verify visible focus, names, status/error announcements,
readable narrow layout, 200% zoom, both themes and reduced motion.
A facilitator's accessibility inspection is separately labeled from an
actual assistive-technology user's observation. Record any inaccessible
resource as a resource finding, not as successful access.

## Recording method

Start timing at the first setup action; record elapsed time to T3's first
successful study/resource discovery (including setup and download waiting,
with waiting also reported separately). Record per-task elapsed time and
number of setup actions, help requests, errors, retries and unrecovered
failures. Do not set or invent target times. For each task record:

| Private field | Allowed value or description |
| --- | --- |
| Session code | Random non-identifying code; no sign-in identity |
| Consent | Observation yes/no, summary publication yes/no, withdrawal deadline |
| Candidate | Exact source SHA, lock identity and protocol revision |
| Environment | Supported OS/architecture, browser family, Python initially present yes/no, general terminal familiarity, interaction mode |
| Task | T1–T10; scenario variant if relevant |
| Outcome | Independent / assisted / failed / skipped / not observed |
| Elapsed | Approximate duration; separate waits and pauses |
| Actions and help | Count setup actions and help requests; classify docs found, neutral prompt, or procedural help |
| Error or recovery | Paraphrased error category, retries, recovered yes/no/not applicable; omit raw data |
| Criterion | Met/not met/not observed and non-identifying reasoning |
| Follow-up | Reproducible synthetic issue, severity, proposed change, retest status |

Use a fresh private blank record per participant; do not commit filled
forms. Independent means the learner completed the criterion using normal
docs and their own actions with no action performed for them or procedural
prompt. Neutral encouragement or repeating the original goal does not
supply a solution. If they request help, first record the request, then
offer help if desired; mark that task assisted. Never silently turn a
failed or assisted attempt into independent success. A task with missing
data remains not observed. Report withdrawals and missing coverage only
in a privacy-safe aggregate, not by session code.

## Findings, retests and decision

Categorize findings as blocker (unsafe behavior, data loss, core task
uncompleted without intervention, trust or access failure), major
(recoverable but confusing barrier or substantial assistance), or minor
(friction that does not prevent independent completion). Record a minimal
synthetic reproduction without identity or work content. Prefer clearer
copy, fewer steps and existing recovery routes over extra features.
Link corrective PRs and repeat affected tasks on the corrected reviewed
candidate; maintain prior failures in the aggregate history.

No beginner-readiness claim until all core tasks have independent,
consented observations on each supported OS, no unresolved blocker, and
any accessibility limitations are explicit and independently reviewed.
A missing or inaccessible required path, failed integrity check, or unsafe
write is a hold, not an exception a facilitator may waive. The external
reading route must be independently reviewed and accessible; optional
resource gaps must be truthful. Report sample size and limitations without
statistical or academic claims. Use the [readiness record](WS-I23-READINESS.md)
for the separate engineering, resource, academic and distribution gates.

## Public summary template

Do not fill this template with hypothetical results. Publish only a reviewed,
consented, non-identifying summary when sessions actually occur.

- Candidate SHA, protocol revision, exact signed curriculum and Toolkit:
- Coverage: number of consenting beginners and OS families; missing coverage:
- Per-task counts (independent, assisted, failed, not observed), suppressed
  where disclosure risk exists:
- Setup-action counts/ranges, elapsed time to first study, waiting time,
  help requests, error categories and unrecovered failures:
- Accessibility and offline findings; coverage limitations:
- Corrective PRs and independent re-observation results:
- Independent reviewer decision and unresolved blockers:
- Release recommendation (go/hold), with academic and publication decisions
  separately identified:
