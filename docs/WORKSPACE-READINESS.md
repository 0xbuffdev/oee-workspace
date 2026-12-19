# Is Workspace ready to use?

The [signed curriculum](OEE-RELEASE-TRUST.md) is available, and public Workspace releases include `oee-workspace-setup.pyz` from [v0.2.0](https://github.com/0xbuffdev/oee-workspace/releases/tag/v0.2.0). The curriculum archive and the source ZIP can't install Workspace.

Download the installer from the release page. If you're joining a [practice session](NOVICE-PROTOCOL.md), the person running it may also give you a verified copy. Follow [Install once](../README.md#install-once) and create a new study folder. The [setup guide](VERIFIED-SETUP.md) lists [supported computers](VERIFIED-SETUP.md#supported-computers) and explains [offline installation](VERIFIED-SETUP.md#offline-acquisition-and-installation).

If you don't want to install Workspace yet, you can [read the first course online](https://github.com/0xbuffdev/open-engineering-education/blob/527dbe6a96fa407d493c369d218e06d7906bbc3d/curriculum/SEF/SEF1.md) and keep your own notes. Contributors can [build a copy for testing](../scripts/README.md#build-the-installer).

## What we've checked

Automated tests cover installation, offline use, repair, updates and removal on Windows, macOS and Linux. They also compare the installer file, course list, navigation, assessment text and exported course data across those systems. See the [test results](https://github.com/0xbuffdev/oee-workspace/actions/workflows/official-release-smoke.yml) for the exact versions and systems tested.

## What you'll find in the first course

SEF1 has 42 lessons. You can read the lesson objectives, take notes and save practice attempts offline. Websites linked from a lesson need an internet connection.

The [proposed reading plan](../resources/editorial/SEF1-2026.12.1-REVIEW.md) suggests a free starting point for 37 lessons. The other five use the course text alone. The plan won't appear in Workspace until an independent reviewer checks the readings against the lessons in SEF1. The [SEF review index](../resources/editorial/SEF-2026.12.1.md) lists the other ten drafts and their gaps. Each course needs a separate review before activation. If you see no reading for a topic, start with its objective and the course text.

Workspace records your attempts. Saving an attempt doesn't award a grade or certify that you've completed the course.

## Still being checked

v0.2.0 is published by the release steward's decision. Two checks are still in progress. Fixes will land in later releases.

First, we still need to watch beginners install Workspace, find a lesson, and recover a note on each supported system, including returning to their work offline and exporting only what they choose. We will report where people needed help, fix the problems that stopped them continuing safely, and repeat those tasks with new participants.

Second, an independent reviewer still needs to check keyboard and screen reader access and record any remaining limits.

Contributors can follow the [release checks](../CONTRIBUTING.md#releases).
