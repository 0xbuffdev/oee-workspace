# Verify the curriculum and Toolkit

Workspace uses [Toolkit 0.3.0](../oee-toolkit.lock.json) to read [curriculum 2026.12.1](../oee-curriculum.lock.json). The two releases have separate checks. The Toolkit lock records the software version, rules, file sizes, hashes and steward key fingerprint. The curriculum lock identifies the signed content your study folder uses.

Follow [the installation guide](VERIFIED-SETUP.md) to set up Workspace. If the curriculum in a study folder differs from the installed release, Workspace stops before opening it. Keep the folder's original lock. Check the [release record for 2026.12.1](https://github.com/0xbuffdev/open-engineering-education/blob/main/tooling/RELEASE-2026.12.1.md) and compare the values below when investigating a mismatch.

## Approved versions and checksums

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

## How verification works

The steward recorded the public key fingerprint during the release. Compare the fingerprint of the downloaded public key with the approved value above. Use that key to verify the Ed25519 signature on the attestation, which lists the archive and manifest digests. A tag name alone can't authenticate a download.

The [offline installer](../scripts/install-official-curriculum.py) checks the hashes of all six published files, the trusted public-key fingerprint and the detached signature. It rejects altered files, missing locks and unexpected version changes. The installer leaves existing releases intact. Distribute only the public key. Never commit or upload the steward's private key.

Workspace invokes the Toolkit through `run-pinned-toolkit.py` with isolated Python. The runner checks the installed distribution and module identity against the reviewed software selection. Course exports must declare the approved software and rule set. Assessment context must also match the course export and the verified manifest, including document and range hashes. Use the pinned dependency requirements for both download and offline installation.

## If the signing key changes

If the steward revokes the signing key or suspects a compromise, stop using it for new installations. The OEE steward must publish an advisory, review affected releases and approve a replacement key. Do not silently update learner locks or replace existing files. The signature authenticates the source. Academic readiness and learner achievement require separate reviews.
