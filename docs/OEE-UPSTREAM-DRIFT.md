# Review changes between signed curriculum releases

Workspace uses a reviewed `releaseId` and `manifestSha256` from its project lock. The first-party OEE Toolkit verifies the locally installed curriculum before Workspace reads any course data. Normal learner commands do not select Git `main`, fetch a new archive or repin existing work.

Resource-map validation is blocking: an active reviewed map must match the exact signed release and course source. Missing, malformed or changed source data fails validation. A map approved for one release cannot be reused on another without review.

The advisory comparison checks a second, independently reviewed lock and installed release. Toolkit export v2 provides the course hashes, outcomes, assessments and module/lesson locators. The report identifies changes that may affect resource recommendations. Even when visible course structure is unchanged, a different `courseSha256` needs editorial review.

When **both** releases are installed and an active reviewed map exists, run:

```sh
python scripts/report-oee-drift.py --lock ./oee-curriculum.lock.json --target-lock ./reviewed-next-release.lock.json --course SEF1
```

Optional `--store` and `--target-store` select existing verified stores. The tool reports source identities, changed references, `reviewRequired` and `autoRemapped: false`. A missing target is incomplete rather than unchanged. It never writes a new map or edits learner evidence.

To compare `2026.11.1` with `2026.12.1`, check the target lock and separately installed archive against the [December release record](https://github.com/0xbuffdev/open-engineering-education/blob/main/tooling/RELEASE-2026.12.1.md). Leave the Workspace lock in place.

The [active SEF1 map](../resources/mappings/SEF/SEF1.json) covers November's course. December adds SEF1-O8 and replaces SEF1-AS3 with SEF1-AS4. Read the full [December course](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md). Toolkit 0.3.0 has no reviewed ranges for that revision. Use the [SEF1 editorial review](../resources/editorial/SEF1-REVIEW.md) and [41-lesson matrix](../resources/editorial/SEF1-LESSON-MAP.md) to recheck chapter references and free alternatives. Check whether each recommendation still fits the lesson and what the assessment asks learners to demonstrate.

Any new release selection or resource-guide publication requires explicit approval. Workspace does not fetch updates automatically or convert existing learner files.
