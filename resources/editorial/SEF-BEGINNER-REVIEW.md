# Choosing resources for Foundations, Systems Engineering and Application Engineering

Before recommending a reading, video or tool, try its first example. Can a beginner follow each step using only what the course has taught so far? Record the first step that needs another explanation.

Track Foundations reviews in [issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18), Systems Engineering reviews in [issue #91](https://github.com/0xbuffdev/oee-workspace/issues/91) and Application Engineering reviews in [issue #102](https://github.com/0xbuffdev/oee-workspace/issues/102). OEE sets the course requirements. Every Workspace recommendation is optional.

## Start with the learner

Use the [verified release](../../docs/OEE-UPSTREAM-DRIFT.md) and its program order. Check the actual prerequisites of this course and earlier lessons. A course that appears earlier in the list may be outside the prerequisite chain.

- At SEF1 entry, assume no programming, electronics, terminal experience or formal mathematics course. Look for an everyday example before technical vocabulary.
- At SEF2 entry, a learner can have traced a teaching computer without ever writing Python. Check that the introduction explains how to run its first example.
- SYS1 follows assessed SEF completion through SEF10. Build on C and POSIX practice. Explain the first machine trace without assuming prior assembly language, Rust or APP coursework. SYS2 introduces Rust.
- In SYS, try each exercise on one Linux computer or VM as a regular user. Use disposable local data. A first example must work without privileged counters, a cluster, a paid service or a public network experiment. Name the target and distinguish predictions on paper from measurements.
- APP1 follows SEF10. Trace one page with a browser and disposable static files on loopback. Label synthetic network evidence. Leave HTML and CSS authoring for APP17 and JavaScript programming for APP18.
- APP17 builds on APP1. Start with a local document and check each change in the browser. Keep the site static, use fictional form values and verify that practice sends nothing. Test narrow layout separately from text enlargement.
- APP18 follows SEF10 directly. Build on prior Python programming. Choose local ES modules and synthetic inputs that run offline after setup. Separate JavaScript guarantees from Node behavior and test promises without timing guesses.
- APP19 follows APP18. Start with a JavaScript function the learner can already test. Use a strict local TypeScript project and compare the diagnostics with a separate run of the emitted JavaScript. Include a bad input that reaches the running code.
- APP4 follows SEF10 directly. Start on paper and use local PostgreSQL with synthetic records. Calculate the expected rows before running a query. Check concurrency in two sessions, tenant access with separate restricted logins and recovery in a fresh target.
- APP2 builds on APP17 and APP19. Keep the interaction local and use native controls. Check keyboard focus, late replies and history in a browser. Label simulated responses and distinguish a reviewer walkthrough from a participant session.
- APP21 builds on APP18. Explain HTTP where the learner first needs it. Use Node built-ins, small disposable fixtures and a loopback listener on an assigned port. Check received bytes, partial failures and resource cleanup.
- APP20 builds on APP2. Use a local typed React project with synthetic replies. Trace state by row identity and request lifetime. Compare the HTML sent with the first working interaction. APP21 and a hosted backend are unnecessary.
- APP3 combines APP19, APP21 and APP4. Use a loopback Fastify service, synthetic sessions and a disposable PostgreSQL cluster. Check permissions, conflicts and replay through a separate HTTP client and a database observer. Keep probes local and record what survives restart.
- APP5 follows APP20 and APP3. Trace a user action through React, Fastify and PostgreSQL. Check a lost reply against a fresh read, distinguish a saved reservation from a queued receipt and repeat with another fictional member.
- APP6 builds on APP5. Predict the receipt counts by hand, then compare them with the program. Keep local checks separate from claims about hosted permissions, delivery or production reliability. Limit load experiments to a small disposable service on loopback.
- APP7 requires APP5 and APP6. Follow a saved booking across a local traffic switch. Compare the reply with a fresh read before retrying. Keep the exercise separate from the required deployment, verified HTTPS and restore into a clean PostgreSQL instance.
- APP8 builds on APP5, APP6 and APP7. Replay the same arrivals under both policies and check each tenant’s results. Label simulated time and lag. Keep the real write races in separate PostgreSQL sessions and limit load to a disposable local service.
- APP9 requires all thirteen earlier core decisions or assessed equivalents. Check those records separately from the eight capstone assessments. Label synthetic observations and reused work. Keep the unfamiliar challenge, independent repair and defense in the hands of the learner and evaluator.
- APP10 builds on APP20 and APP6. Time one working React task and verify the correct result, permissions and keyboard path. Separate load-only proxies, real interactions and synthetic visit distributions. Keep traces local. Reserve the unfamiliar regression for independent assessment.
- Later, name the earlier skill an example uses and where the learner encountered it. Keep the technical depth of the current course. If a source assumes another skill, find a short free introduction first or reserve that source for later.

## Choose the shortest useful route

Read the proposed section and try the example from the learner's starting point. Include setup steps in this check. Look for unfamiliar terms, symbols, tools and skipped steps. Record the first place a learner would have to guess.

For a new idea, prefer a plain explanation, a small worked example and a chance to predict or try something with feedback. An example should show how to get from the starting state to the result before asking for independent work. For an investigation, find a comparable example that leaves the assessed problem for the learner.

| Learner cue | When to use it | What the learner should know |
| --- | --- | --- |
| Start here | One free entry point for the lesson | Where to begin and stop, and which idea to look for |
| See it work | A diagram, demonstration or worked example adds clarity | What changes and what to watch |
| Try it yourself | A bounded practice activity follows the example | What to try and where to check the result |
| Go deeper | A learner wants more detail | Extra knowledge, time, purchase or setup involved |
| Reference | A precise fact, historical source or specification is useful | Which heading to consult and why |

One section can do several jobs. Skip redundant links. If the signed course already supplies the needed explanation or defines unique behavior, point to that passage in the review. If it only lists a learning objective, the explanation is still missing.

## Check the free route

1. Open the exact edition, heading, project or timestamp from a signed-out session. Follow the path through the example and any necessary practice. Note cost, account prompts, downloads, device and software requirements. A free preview can end before the example.
2. Check keyboard use, reading order and screen-reader access to essential information. Look for captions or transcripts and text equivalents for diagrams and interactions. Try the route without streaming media. Identify what needs a connection and what remains usable offline. Record which checks you actually ran.
3. If a step needs payment, registration, inaccessible controls or a large download, try a free, accessible, low-bandwidth alternative that teaches the same idea. A publisher homepage or free exercise sheet alone cannot replace the explanation. If the alternative works, make it the first route. Keep paid material optional. Record access uncertainty or a missing alternative as a gap.
4. Check the author's or publisher's terms, attribution and permission for the intended use. Link to legitimate copies. Do not reproduce restricted material. Link directly to the author, publisher, institution or project. Leave out affiliate links and sales prompts. Disclose any commercial relationship in the review.

## Write the recommendation

Use the existing [v3 map](../schemas/course-map.schema.json). Put the first recommendation before extra material for that lesson. Use the exact lesson locator and `part`. Begin `purpose` with the relevant cue, then give a short action, stopping point and any important limitation. Put timestamps and essential access warnings in `purpose` when the locator alone is insufficient. Keep `role` as `reference`, `practice` or `optional`. Write the cue exactly as it appears in the table, followed by a period and the instruction. The browser and Markdown guide use that opening phrase to label the reading. Keep the existing roles.

Give each lesson at most one **Start here** entry. It must point to a free source for that lesson. If a publisher offers a free chapter of a paid book, check the chapter directly and catalogue the freely accessible text on its own before using it as a start. A link to a sample or shop page cannot stand in for that check.

Here is a sample purpose for a two-state card demonstration. Verify the actual activity before using it.

> Start here. Look at the first pair of cards. Notice the two possible positions of each card. Stop before the number puzzles.

During activation review, compare the Markdown and browser views in a disposable installation. Open a fresh study folder with `oee-workspace`. Check the cue, instruction, section, access and order in both views. Keep the draft out of personal study folders. A module-wide recommendation can appear on every lesson, so make sure it never obscures the first step or appears on an unrelated topic.

## Review record

Copy this table into the course's editorial review. Repeat the lesson rows as needed. Account for every lesson, including those without recommendations. Group lessons only when the evidence applies to each named lesson. Keep drafts outside `resources/mappings/`.

| Record | Evidence to supply |
| --- | --- |
| Source and scope | Release ID, manifest and course SHA-256, course code and path, draft commit or file digest, author and review date |
| Lesson and goal | Module and lesson number and title, relevant outcome and any applicable assessment, assumed skill and its earlier source |
| Reading or activity | Catalogue ID, official URL or edition, precise start and stop, cue, action and reason for including it |
| Beginner check | First unexplained term or step, worked example inspected, practice and feedback available, or why these do not apply |
| Access and rights | Checks run and results, unchecked conditions, terms, equipment, cost and equivalent free fallback with locator |
| Limits and disposition | Model differences, specific gap, decision below, correction or next check and who will verify it |
| Independent decision | Reviewer distinct from the author, date, exact revision examined, reasons and link to the decision in the program issue above |

### Decide for each lesson

| Decision | Action |
| --- | --- |
| Ready for review | Identify one usable free start. Keep the proposal in draft until independent review. |
| Supplement only | Explain when to consult the item. If no suitable start exists, also record a gap for the lesson. |
| Course alone | Cite the exact course passage and justify why it suffices. Leave unrelated external resources out. |
| Gap | Name the missing explanation, example or access route. Exclude unsupported recommendations. Mark the module `partial` if it has other readings or `unmapped` if it has none. Describe the affected lesson in `gap`. |

Reconcile the review with the exported lesson list. Count each lesson once under free start, course alone or gap. Count a lesson with only supplementary material as a gap unless the course itself suffices. List remaining limitations even where the first step works. A link count cannot establish coverage.

A reviewer can approve a partial map with explicit later gaps. Verify each catalogue record and its lesson reference before publishing. Remove unchecked recommendations from the candidate and record what is missing. Keep the working draft available for review. For every SEF, SYS or APP course the first topic must include a free reading that a newcomer can open and follow. Hold activation if the first topic lacks a verified, accessible free starting point that works without an account, an included recommendation remains unverified, or the map and signed source disagree. A gap never prevents studying the course or recording evidence.

### Calibrate the review

- **SEF1, lesson 1.1.** A history of semiconductor amplification can support a historical claim. If it assumes knowledge of electric fields, move it to Reference. Look first for an explanation of two states using something familiar. Keep the historical comparison in scope.
- **SEF1, lesson 6.6.** A processor with different instruction and fault rules cannot settle a question about the course machine. Check the signed machine rules. If learners still lack a worked example, record that gap.
- **SEF2.** A language manual that assumes prior programming may help with syntax after the first runnable example. Reject it as the sole introduction even if the manual is free.

## Before activation

Have a second person check the proposed route, limitations and exclusions. Record approval, requested changes or a hold against the exact draft. Resolve changes and repeat affected checks before publishing. Revisit these decisions when the course, resource, access conditions or edition changes. Never carry an earlier approval onto a new release without comparison.

Run the [resource and guide checks](../README.md#reviewing-a-resource-map). They check structure and source alignment. Report beginner observations only from [consented sessions](../../tests/BEGINNER-SESSIONS.md). Finding a link in Workspace does not establish comprehension or academic readiness.
