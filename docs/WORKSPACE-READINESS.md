# Is Workspace ready to use?

You can try Workspace with the signed [December curriculum](OEE-RELEASE-TRUST.md). The single-file installer is still under review. The [published release](https://github.com/0xbuffdev/oee-workspace/releases) doesn't include it yet.

If you're taking part in a [first session](NOVICE-PROTOCOL.md), use the verified installer you received and a new study folder. For a list of supported systems and instructions for studying offline, see [Install and run Workspace](VERIFIED-SETUP.md).

## What we've checked

Automated tests cover installation, offline use, repair, updates and removal on Windows, macOS and Linux. They also compare the installer file, course list, navigation, assessment text and exported course data across those systems. See the [test results](https://github.com/0xbuffdev/oee-workspace/actions/workflows/official-release-smoke.yml) for the exact versions and systems tested.

These checks can't tell us how easily a beginner can install Workspace, find a lesson or recover a note. We haven't observed any first sessions yet. We also need an independent accessibility review.

## What you'll find in the first course

SEF1 has 42 lessons. You can read the lesson objectives, take notes and save practice attempts offline. Websites linked from a lesson need an internet connection.

The [proposed reading plan](../resources/editorial/SEF1-2026.12.1-REVIEW.md) suggests a free starting point for 37 lessons. The other five use the course text alone. The plan won't appear in Workspace until an independent reviewer checks the readings against the December course. If you see no reading for a topic, start with its objective and the course text.

Workspace records your attempts. Saving an attempt doesn't award a grade or certify that you've completed the course.

## Before we publish the installer

We'll check that beginners can complete the [practice tasks](NOVICE-PROTOCOL.md) on each supported system, including returning to their work offline and exporting only what they choose. We'll report where people needed help, fix problems that prevent them from continuing safely and repeat the affected tasks with new participants.

We'll also test the exact build we intend to publish, check keyboard and screen reader access, and document any remaining limitations. The release steward decides when to publish. Contributors can follow the [release checks](../CONTRIBUTING.md#releases).
