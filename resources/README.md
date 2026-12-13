# Optional learning resources

The Workspace catalogue collects books, free online explanations and tools you can use while studying the [OEE curriculum](https://github.com/0xbuffdev/open-engineering-education). OEE remains the source of the course order, learning outcomes and required assessments. You do not need a paid book or a 0xNAND account to study.

Browse the [books](catalog/books/) and [online resources](catalog/online/) directly. Check a resource's access conditions, edition and relevance to the lesson you are studying.

## Reading plans and review status

No reading plan is active for December. The [December proposal](editorial/SEF1-2026.12.1-REVIEW.md) distinguishes proposed introductions from course-only lessons and missing explanations. Independent review is still pending. The [November guide](../tests/fixtures/2026.11.1/SEF1.md) and [map](../tests/fixtures/2026.11.1/SEF1.json) are regression fixtures. The [activation review](editorial/SEF1-ACTIVATION-REVIEW.md) and [41-lesson study](editorial/SEF1-LESSON-MAP.md) explain the earlier selection.

Use the [December SEF1 course](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) for its 42 lessons and AS4 source requirements. [The comparison](../docs/OEE-UPSTREAM-DRIFT.md#december-sef1-review) explains the gaps. You can keep your own reading notes in `resources.md`.

Each reading plan needs a separately approved [schema v3](schemas/course-map.schema.json) map for the exact release and course content hash in use.

For SEF1, *Nand to Tetris* teaches a 16-bit Hack computer while the OEE reference machine is eight-bit. Course-specific instruction behavior, fault cases and assessment criteria must come from OEE itself. Supplementary materials cannot replace those requirements.

## Reviewing a resource map

For Software Engineering Foundations, use the [beginner resource standard](editorial/SEF-BEGINNER-REVIEW.md). Check what a learner already knows, where to begin for free and which example they can follow. Record a gap if you cannot find a suitable introduction.

A reviewer should confirm the cited edition and section against a publisher or the material itself, map recommendations to the released course's actual lessons and outcomes, and record gaps and access limits. Preserve free alternatives where possible. Mark recommendations as reviewed only after that work is complete.

Missing or stale maps cannot be silently attached. The course generator still creates study folders when no approved map exists.

Run repository checks from the root:

```sh
python scripts/check-resources.py
python scripts/render-resource-guides.py --check
python -m unittest discover -s tests -p 'test_*.py' -v
```

When a release-locked map exists, validate it against the installed and independently verified source:

```sh
python -m oee_workspace resources check --lock ./oee-curriculum.lock.json --map resources/mappings/SEF/SEF1.json
```

The example assumes a future approved map at that path. While no map exists, skip this command. Use `--store` to select another existing verified store.

The [release-comparison guide](../docs/OEE-UPSTREAM-DRIFT.md) explains how to review curriculum changes. Publishing a new signed curriculum cannot approve a resource map or change anyone's notes, reading plans or evidence automatically.
