# Review changes between signed curriculum releases

Before reusing a reading plan, compare the course it covers with the new signed course. A change in `courseSha256` calls for editorial review even when the lesson titles look identical. A recommendation can still point to the right heading after the material underneath it has changed.

Workspace reads the release ID and manifest hash from its [curriculum lock](../oee-curriculum.lock.json). The OEE Toolkit verifies the installed files before returning course data. Each active resource map must match that release and course. Workspace rejects missing, malformed or changed source data.

## Compare two installed releases

You need two independently reviewed locks, both verified releases installed locally, and an active map for the starting course. The SEF1 map for curriculum 2026.12.1 still needs independent review. Once a map is active, run this command from the source directory with the Toolkit installed. Replace the target path with the lock you want to check.

```sh
python scripts/report-oee-drift.py --lock ./oee-curriculum.lock.json --target-lock ./reviewed-next-release.lock.json --course SEF1
```

Use `--store` and `--target-store` if the two releases live in different stores. The script compares course hashes, outcomes, assessments and lesson locations from Toolkit export v2. Check the source versions, changed references and `reviewRequired` in the report. A missing target leaves the comparison incomplete.

The report returns `autoRemapped: false`. The script leaves the resource map and learner evidence untouched.

## SEF1 release comparison

On 2026-12-13, we compared the SEF1 exports that Toolkit 0.3.0 produced for signed curriculum releases [2026.11.1](../tests/fixtures/2026.11.1/oee-curriculum.lock.json) and [2026.12.1](../oee-curriculum.lock.json). The [2026.11.1 resource map](../tests/fixtures/2026.11.1/SEF1.json) applies only to its original release, manifest and course. We keep its generated guide for tests. The SHA-256 for SEF1 in 2026.12.1 is `ca984b21b8ba080323dbd1cfa58e2ef891412d7867aea21fb4cc56fb7ca1bb25`.

The eight module titles stayed the same. The course grew from 41 to 42 lessons. The comparison flagged 24 of the 40 optional references for review.

| Location | What changed | Decision |
| --- | --- | --- |
| Module 1 | Lesson 1.2 now separates signal conventions from electrical limits. Its exact lesson text changed. | Recheck R92's signal and voltage sections. R95's historical examples alone cannot cover O8. Lesson 1.6 still needs the course text. |
| Modules 2 to 4 | Lesson locations and references to AS1 and AS2 still match. | Keep the earlier limits on Hack circuit examples and simulator access. Check each reference against SEF1 in 2026.12.1 before reusing it. |
| Modules 5 to 8 | AS4 replaces AS3 for O5 through O7. Lesson 8.5 adds historical and societal analysis for O8. | The 19 references to AS3 cannot establish AS4 coverage. Use the course for invalid instructions in 6.6 and the historical comparison in 8.5. |

Read the full [SEF1 course for 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md). Toolkit 0.3.0 supplies no reviewed ranges for this version. Leave the map inactive until [issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18) records independent review of the exact references, access conditions and coverage gaps. See the [current proposal](../resources/editorial/SEF1-2026.12.1-REVIEW.md) for the lesson decisions. The [review for 2026.11.1](../resources/editorial/SEF1-ACTIVATION-REVIEW.md) records the earlier limits. This comparison did not retest external sites or accessibility.

Any new release selection or resource-guide publication requires explicit approval. Workspace does not fetch updates automatically or convert existing learner files.
