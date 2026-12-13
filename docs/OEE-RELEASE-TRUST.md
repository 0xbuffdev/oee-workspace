# Approved OEE software and curriculum selection

This Workspace pairs Toolkit `0.3.0` with [curriculum `2026.12.1`](../oee-curriculum.lock.json). The software lock records the Toolkit version, rule set, file sizes and hashes, and the steward key fingerprint. The installer checks the curriculum files separately. Maintainers review each selection independently.

The [December release record](https://github.com/0xbuffdev/open-engineering-education/blob/main/tooling/RELEASE-2026.12.1.md) identifies the signed archive and its source. The same steward key signed November's release. Each release has its own manifest and archive. Keep [existing November work](VERIFIED-SETUP.md#keep-studying-on-2026111) on its original lock.

| Property | Approved value |
| --- | --- |
| Curriculum CalVer | `2026.12.1` |
| Specification | OEE `v0.2.0` |
| Toolkit Python distribution | `oee-toolkit 0.3.0` |
| Publisher-source commit | `527dbe6a96fa407d493c369d218e06d7906bbc3d` |
| Signed manifest SHA-256 | `50f8483571894cfb296778d75f1a59acbf1c598826168716ffb8ded7d90c4a23` |
| Curriculum archive SHA-256 | `79eceb82b706a0ace14ff16e1f010187eb47e7d86cc19738a248280f6665bda0` |
| Detached attestation SHA-256 | `e16cc969b4a2948f5ed659f2331bcb5f85365f96f2eaeeed7cf2f19911d14df0` |
| Signature SHA-256 | `6959b879199194ca5e35cfae9a1c9d78deceeba68ad814f921d7cd5f1eb0ac19` |
| Approved steward Ed25519 public-key fingerprint (DER SHA-256) | `0cbd8335bf39fab19b17a7bfaa33502d121d007fca4bddd5df0f43a9c814e2ef` |
| Official release assets | [Curriculum 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/releases/tag/curriculum-2026.12.1) and [Toolkit 0.3.0](https://github.com/0xbuffdev/open-engineering-education/releases/tag/toolkit-v0.3.0) |
| Three-platform unsigned candidate comparison | [Four successful jobs](https://github.com/0xbuffdev/open-engineering-education/actions/runs/49083334453) |
| Toolkit 0.3.0 wheel SHA-256 | `964aeeec506195ec01c4394a47846fea868a6a51a1d199fb7bb3a018ad5544f8` |
| Software selection | [Toolkit lock](../oee-toolkit.lock.json), export v2, context v1 |
| Verification dependency wheels | [Hash-locked requirements](../oee-release-requirements.txt) |

The steward's local release-script output reported the fingerprint recorded above. Check the downloaded public PEM against that independently approved value. Then verify its Ed25519 signature over the canonical attestation, which includes the archive and manifest digests. A matching tag name alone cannot establish authenticity.

The [offline installer](../scripts/install-official-curriculum.py) checks the hashes of all six published files, the trusted public-key fingerprint and the detached signature. It rejects altered files, missing locks and unexpected version changes. The installer leaves existing releases intact. Only the public key belongs in the download set; never commit or upload the steward's private key.

Normal source commands invoke the Toolkit through `run-pinned-toolkit.py` with isolated Python. The runner checks the installed distribution and module identity against the reviewed software selection. Course exports must declare the approved software and rule set. Assessment context must also match the course export and the verified manifest, including document and range hashes. Use the pinned dependency requirements for both download and offline installation.

If the signing key is compromised or revoked, stop using it for new installations. The OEE steward must publish an advisory, review affected releases and approve a replacement key. Do not silently update learner locks or replace existing files. A verified signature authenticates the source; it does not establish a course's academic readiness or a learner's achievement.
