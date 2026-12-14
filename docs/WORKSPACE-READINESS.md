# Is Workspace ready to use?

The [signed curriculum](OEE-RELEASE-TRUST.md) is available. The [public Workspace releases](https://github.com/0xbuffdev/oee-workspace/releases) don't include `oee-workspace-setup.pyz` yet. The curriculum archive and the source ZIP can't install Workspace.

If you're joining a [practice session](NOVICE-PROTOCOL.md), ask the person running it for a verified copy of the installer. Follow [Install once](../README.md#install-once) and create a new study folder. The [setup guide](VERIFIED-SETUP.md) lists [supported computers](VERIFIED-SETUP.md#supported-computers) and explains [offline installation](VERIFIED-SETUP.md#offline-acquisition-and-installation).

If you don't have the installer, you can [read the first course online](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) and keep your own notes. Contributors can [build a copy for testing](../scripts/README.md#build-the-installer).

## What we've checked

Automated tests cover installation, offline use, repair, updates and removal on Windows, macOS and Linux. They also compare the installer file, course list, navigation, assessment text and exported course data across those systems. See the [test results](https://github.com/0xbuffdev/oee-workspace/actions/workflows/official-release-smoke.yml) for the exact versions and systems tested.

We still need to observe beginners installing Workspace, finding a lesson and recovering a note on each supported system. We also need an independent accessibility review.

## What you'll find in the first course

SEF1 has 42 lessons. You can read the lesson objectives, take notes and save practice attempts offline. Websites linked from a lesson need an internet connection.

The [proposed reading plan](../resources/editorial/SEF1-2026.12.1-REVIEW.md) suggests a free starting point for 37 lessons. The other five use the course text alone. The plan won't appear in Workspace until an independent reviewer checks the readings against the lessons in SEF1. If you see no reading for a topic, start with its objective and the course text.

Workspace records your attempts. Saving an attempt doesn't award a grade or certify that you've completed the course.

## Before we publish the installer

We'll check that beginners can complete the [practice tasks](NOVICE-PROTOCOL.md) on each supported system, including returning to their work offline and exporting only what they choose. We'll report where people needed help, fix problems that prevent them from continuing safely and repeat the affected tasks with new participants.

We'll also test the exact build we intend to publish, check keyboard and screen reader access, and document any remaining limitations. The release steward decides when to publish. Contributors can follow the [release checks](../CONTRIBUTING.md#releases).
