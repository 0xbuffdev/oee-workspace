# Review changes between signed curriculum releases

Workspace uses a reviewed `releaseId` and `manifestSha256` from its project lock. The first-party OEE Toolkit verifies the locally installed curriculum before Workspace reads any course data. Normal learner commands do not select Git `main`, fetch a new archive or repin existing work.

An active map must match the exact signed release and course source. Missing, malformed or changed source data fails validation. A map approved for one release cannot be reused on another without review.

The comparison script checks a second, independently reviewed lock and installed release. Toolkit export v2 provides the course hashes, outcomes, assessments and module/lesson locators. The report identifies changes that may affect resource recommendations. Even when visible course structure is unchanged, a different `courseSha256` needs editorial review.

This maintainer check needs two installed releases and an active reviewed map. The December SEF1 proposal is still a draft. Once a map is active, run the comparison from the application directory with the Toolkit installed.

```sh
python scripts/report-oee-drift.py --lock ./oee-curriculum.lock.json --target-lock ./reviewed-next-release.lock.json --course SEF1
```

Optional `--store` and `--target-store` select existing verified stores. The tool reports source identities, changed references, `reviewRequired` and `autoRemapped: false`. A missing target is incomplete rather than unchanged. It never writes a new map or edits learner evidence.

## December SEF1 review

On 13 December 2026 we compared installed Toolkit 0.3.0 exports from the signed [November lock](../tests/fixtures/2026.11.1/oee-curriculum.lock.json) and [December lock](../oee-curriculum.lock.json). The [November map](../tests/fixtures/2026.11.1/SEF1.json) matches only its original release, manifest and course. Its generated guide remains a test fixture. The new SEF1 course SHA-256 is `ca984b21b8ba080323dbd1cfa58e2ef891412d7867aea21fb4cc56fb7ca1bb25`.

The eight module titles stayed the same. The course grew from 41 to 42 lessons. The comparison flagged 24 of the 40 optional references for review.

| Location | What changed | Decision |
| --- | --- | --- |
| Module 1 | Lesson 1.2 now separates signal conventions from electrical limits. Its exact lesson text changed. | Recheck R92's signal and voltage sections. R95's historical examples alone cannot cover O8. Lesson 1.6 still needs the course text. |
| Modules 2–4 | Lesson locators and AS1 and AS2 references still match. | Keep the earlier limits on Hack circuit examples and simulator access. Recheck the references against the December identity before reuse. |
| Modules 5–8 | AS4 replaces AS3 for O5 through O7. Lesson 8.5 adds historical and societal analysis for O8. | The 19 references to AS3 cannot establish AS4 coverage. Use the course for invalid instructions in 6.6 and the historical comparison in 8.5. |

Read the full [December course](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md). Toolkit 0.3.0 supplies no reviewed ranges for this version. Leave the map inactive until [issue #18](https://github.com/0xbuffdev/oee-workspace/issues/18) records independent review of the exact references, access conditions and coverage gaps. See the [current proposal](../resources/editorial/SEF1-2026.12.1-REVIEW.md) for the lesson decisions. The [November review](../resources/editorial/SEF1-ACTIVATION-REVIEW.md) records the earlier limits. This comparison did not retest external sites or accessibility.

Any new release selection or resource-guide publication requires explicit approval. Workspace does not fetch updates automatically or convert existing learner files.
