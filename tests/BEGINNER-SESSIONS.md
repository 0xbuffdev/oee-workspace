# Run a first session with a beginner

Ask an independent reviewer to check the [participant instructions](../docs/NOVICE-PROTOCOL.md), the consent process and the tasks below before inviting anyone. The aim is to find out where people need help using Workspace. Refer questions about course design to the [SEF trial team](https://github.com/0xbuffdev/open-engineering-education/issues/253) and [curriculum reviewers](https://github.com/0xbuffdev/open-engineering-education/issues/280). These sessions don't measure course completion.

## Who to invite

Invite adults who are new to programming and haven't used Workspace, its commands or the OEE curriculum. Start with at least one beginner on each of Windows x86-64, macOS and Linux with glibc. Each person should use a familiar browser and operating system. Record the architecture you actually tested. This small group can uncover problems but can't tell us how common they are.

Include people with different levels of terminal experience, installation permissions and internet access. Invite people who use a keyboard or assistive technology. Don't ask for medical information. Document any gaps in coverage. A developer's walkthrough can't fill a missing beginner session.

A facilitator keeps private notes. A second person who didn't implement the changes reviews the results. The developer can prepare sample files.

## Ask for consent

Explain the tasks, how long you expect them to take, what may be frustrating and who will see the notes. Make clear that participation has no effect on access to courses, employment, mentorship or assessment. Give the participant a random session code, a way to contact you and a withdrawal deadline before asking for permission.

> We're testing Workspace. We won't grade your work. You're free to skip any task, ask for help, take a break or stop without giving a reason.
>
> May I write down which tasks you complete, roughly how long they take, where you need help and any problems you run into? Only the facilitator and the independent reviewer will see those notes. We won't record your screen or voice or collect your files or answers.
>
> Separately, may we include your results in an anonymous public summary? You can withdraw either permission using your session code before we publish. Once we've combined the results, we may no longer be able to remove one person's observations.

Wait for a clear answer to each question. Without permission to observe, take no notes. Without permission to publish, omit that session from the public results. Wait until the withdrawal deadline has passed before publishing. Remove withdrawn observations from the relevant evidence and counts.

Keep contact and consent information separate from observations. Store notes privately outside study folders, repositories, workflow artifacts and issue comments. Don't send them to analytics services, AI tools or other third parties. Delete private observations and facilitator copies within 30 days of review, or earlier if the participant withdraws. Participants keep their own files.

Never collect screenshots, recordings, raw logs, local addresses, codes used to open Workspace, names, email addresses, device IDs, home paths, personal notes, assessment answers or exports.

## Prepare the session

1. Record the exact reviewed commit, installer SHA-256, protocol revision, Toolkit version and signed [curriculum identity](../docs/OEE-RELEASE-TRUST.md) once for the group. Use a verified build with the approved signing key. Stop if you can't confirm its identity.
2. Start with an ordinary account on a clean computer or a fresh account. Record whether CPython 3.11 was present. Give the participant the [practice tasks](../docs/NOVICE-PROTOCOL.md), [README](../README.md) and [setup guide](../docs/VERIFIED-SETUP.md). Keep the observation criteria below to yourself.
3. Prepare sample text and a disposable study folder location. Use only sample work. Never ask for account access or open someone's personal folders. Make a separate disposable copy for recovery exercises.
4. Observe the tasks in order. Start timing at the first setup action, including any Python installation. Record download time separately. Pause for breaks, consent or preparation. Stop if someone is distressed, files may be lost, an integrity check fails or a problem prevents safe recovery.

## What to observe

Read each goal from the participant page. Let the participant decide how to get there. Check the results on their screen without collecting the files.

| Task | What to check |
| --- | --- |
| T1. Install | The participant identifies a trusted download, keeps verification enabled, runs the installer without unpacking source and understands the PATH choice. Record prompts, warnings, terminal refreshes and help. Move the installer before the restart. |
| T2. Begin | They launch Workspace, create a study folder, enter the one-time code, identify the release and save the first SEF1 topic. |
| T3. Find a reading | They find a free optional reading, identify the title and starting section, explain its limits and open it when connected. |
| T4. Keep a note | They save a practice note and link an existing file to the lesson. They understand this records activity without awarding a grade. |
| T5. Resume offline | They stop Workspace and restart it from another directory without a connection. They recover the topic and note and identify which links need internet access. |
| T6. Record work | They find the signed assessment, distinguish work, criteria and evidence, and save an unevaluated attempt with a practice file and observation. |
| T7. Export | They select one of two attempts and check the local JSON file. Only the selected record appears. They understand the privacy notice, that file contents stay separate and that nothing was uploaded. |
| T8. Continue studying | They open the printed local address if the browser doesn't start, or read a saved note. Check that they can find the objective without a reading plan. |
| T9. Recover an edit | They recover both versions after a conflict or interruption without overwriting the original. |
| T10. Protect an export and stop | Workspace refuses a duplicate filename. The original stays intact, a new name works and stopping the session closes the listener and invalidates the session. |

If the first reading lacks an approved map, record T3 as blocked. Don't supply a draft link or count an explanation as discovery. Repeat the task after approval and activation. Record a broken or inaccessible resource as a problem.

For T8, arrange a browser launch failure without changing system security settings. Record what the participant actually tried. For T9, make a competing edit or interrupt a save in the disposable copy. Note which case you used. Keep damaged downloads, incompatible locks, hostile requests and injected faults in separate technical tests.

Where practical, repeat T2 through T10 using only the keyboard. Check essential actions with a screen reader. Look for visible focus, clear control names, status and error announcements, both themes, reduced motion, 200% zoom and a 360 px layout. Distinguish a facilitator's inspection from a participant's experience with assistive technology.

## Keep a private record

Use a fresh record for each participant. Keep completed records out of version control.

| Field | What to record |
| --- | --- |
| Session | Random code, separate permissions, withdrawal deadline and build reference |
| Environment | Operating system, architecture, browser family, Python initially present, broad terminal experience and optional interaction mode |
| Task | Task number, scenario, observed result, whether the participant met the criterion and why |
| Time | Approximate time per task, wait times and pauses. Record total time through first successful reading discovery including downloads. Leave it unmeasured if blocked. |
| Actions | Setup steps, documentation used, help requests, prompts, errors, retries and recovery |
| Follow-up | A way to reproduce the problem with sample data, severity, fix and retest result |

Classify each task as independent, assisted, failed, skipped or unobserved. Record a missing prerequisite as a blocker. Reading the normal instructions, hearing the goal again or receiving encouragement still counts as independent. Record requests for help before offering it. Mark the task assisted if you give procedural advice or perform a step. Leave missing observations unobserved. Don't set time targets.

## Review the findings

Treat data loss, unsafe behavior, a failed trust or access check and any core task that requires intervention as blockers. A confusing, recoverable obstacle that needs substantial help is major. Friction that allows independent completion is minor.

Record fixes and repeat affected tasks with new beginners on the corrected build. Keep previous failures in the history. Ask an independent reviewer to recommend whether to proceed or wait. Follow the [release checks](../CONTRIBUTING.md#releases).

Share only reviewed, consented totals and paraphrased problems. Omit small groups or combinations that could identify someone. Include the build and protocol versions, platforms tested and missing, group size, outcomes by task, setup steps, timing ranges, waits, help requests, errors and unresolved failures. Describe accessibility and offline findings, fixes, repeat observations and the reviewer's decision. Explain what the sample can't establish. Leave academic and distribution decisions to their respective owners.
