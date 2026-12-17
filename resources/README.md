# Optional learning resources

The Workspace catalogue collects books, free online explanations and tools you can use while studying the [OEE curriculum](https://github.com/0xbuffdev/open-engineering-education). OEE remains the source of the course order, learning outcomes and required assessments. You do not need a paid book or a 0xNAND account to study.

Browse the [books](catalog/books/) and [online resources](catalog/online/) directly. Check a resource's access conditions, edition and relevance to the lesson you are studying.

## Reading plans and review status

Workspace has no approved reading plan for this release. The [SEF1 proposal](editorial/SEF1-2026.12.1-REVIEW.md) suggests a free introduction for 37 lessons and the course itself for five. An independent reviewer still needs to check whether a beginner can follow each suggestion. A missing plan leaves the course and its assessments available.

Mapping resources for all courses is still in progress. SEF1 is the furthest along: its [proposal](editorial/SEF1-2026.12.1-REVIEW.md) is ready for the independent review tracked in [issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18). The other courses still need the same editorial work. The check and guide tools stay in use for that work. Learners see a reading plan for a course only after an independent reviewer approves that course's map.

Use the [SEF1 course in curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) for its 42 lessons and AS4 source requirements. [The comparison](../docs/OEE-UPSTREAM-DRIFT.md#sef1-release-comparison) explains the gaps. Use `notes/SEF/SEF1/resources.md` for your own reading notes after you [create the course folder](../docs/CLI-SETUP.md#create-course-folders).

Each reading plan needs a separately approved [schema v3](schemas/course-map.schema.json) map for the exact release and course content hash in use.

For SEF1, *Nand to Tetris* teaches a 16-bit Hack computer while the OEE reference machine is eight-bit. Course-specific instruction behavior, fault cases and assessment criteria must come from OEE itself. Supplementary materials cannot replace those requirements.

## Reviewing a resource map

For Software Engineering Foundations, use the [beginner resource standard](editorial/SEF-BEGINNER-REVIEW.md). Check what a learner already knows, where to begin for free and which example they can follow. Record a gap if you cannot find a suitable introduction.

A reviewer should confirm the cited edition and section against a publisher or the material itself, map recommendations to the released course's actual lessons and outcomes, and record gaps and access limits. Preserve free alternatives where possible. Mark recommendations as reviewed only after that work is complete.

If no approved map exists, Workspace leaves the course without a reading plan. The course generator still creates study folders.

From the application folder, use the [development checks](../CONTRIBUTING.md#run-checks-locally) to validate the catalogue and generated guides. With Workspace installed, check the current SEF1 draft against the signed course.

```sh
oee-workspace resources check --dest . --map resources/editorial/SEF1-2026.12.1-DRAFT.json
```

Expect `draft` and eight module warnings. The command checks the structure and course identifiers. It cannot approve the recommendations.

The [release-comparison guide](../docs/OEE-UPSTREAM-DRIFT.md) explains how to review curriculum changes. Publishing a new signed curriculum cannot approve a resource map or change anyone's notes, reading plans or evidence automatically.
