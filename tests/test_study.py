"""Local study revisions, conflict safety and confined learner references."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oee_workspace.evidence import EvidenceIssue
from oee_workspace.study import (
    STATE, WRITE_LOCK, StudyWorkspace, catalog_courses, markdown_blocks,
)


class StudyStateTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.course = {
            "code": "SEF1", "courseSha256": "a" * 64, "title": "Foundations",
            "prerequisites": [], "prerequisiteText": "None",
            "modules": [{"number": 1, "title": "Module", "lessons": [
                {"ordinal": 1, "title": "First"}, {"ordinal": 2, "title": "Second"},
            ]}],
        }
        self.source = {"releaseId": "2026.11.1", "manifestSha256": "b" * 64}
        self.workspace = StudyWorkspace(self.root)
        navigation = patch.object(StudyWorkspace, "_navigation", return_value=(
            {"source": self.source, "programs": [
                {"code": "SEF", "courses": [self.course]},
            ]}, {"SEF1": self.course},
        ))
        navigation.start()
        self.addCleanup(navigation.stop)

    def test_activity_and_existing_file_resume_across_instances(self):
        revision = self.workspace.select("SEF1", 1, 2, expected="new")
        note = self.root / "work.md"
        note.write_text("Learner work", encoding="utf-8")
        revision = self.workspace.link_work(Path("work.md"), expected=revision)
        revision = self.workspace.mark_activity(expected=revision)
        with patch("oee_workspace.study.study_guide", return_value=(None, "No resource map.")):
            resumed = StudyWorkspace(self.root).resume()
        state = resumed["state"]
        self.assertEqual(resumed["revision"], revision)
        self.assertEqual(resumed["topic"]["lesson"]["title"], "Second")
        self.assertEqual(state["activity"], [state["selection"]])
        self.assertEqual(state["work"], [{"topic": state["selection"], "path": "work.md"}])
        self.assertEqual(note.read_text(encoding="utf-8"), "Learner work")

    def test_stale_view_and_manual_edit_preserve_state(self):
        revision = self.workspace.select("SEF1", 1, 2, expected="new")
        state = self.root / STATE
        before = state.read_bytes()
        for newer_bytes, expected in ((before, "new"), (before + b"\n", revision)):
            state.write_bytes(newer_bytes)
            with self.assertRaisesRegex(EvidenceIssue, "changed"):
                self.workspace.select("SEF1", 1, 1, expected=expected)
            self.assertEqual(state.read_bytes(), newer_bytes)

    def test_active_writer_and_failed_replace_preserve_previous_bytes(self):
        revision = self.workspace.select("SEF1", 1, 2, expected="new")
        before = (self.root / STATE).read_bytes()
        guard = self.root / WRITE_LOCK
        guard.touch()
        with self.assertRaisesRegex(EvidenceIssue, "in progress"):
            self.workspace.mark_activity(expected=revision)
        guard.unlink()
        with patch("oee_workspace.study.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                self.workspace.mark_activity(expected=revision)
        self.assertEqual((self.root / STATE).read_bytes(), before)
        self.assertFalse(guard.exists())
        self.assertEqual(list(self.root.glob(".oee-study-*")), [])

    def test_release_change_fails_without_mutating_state(self):
        self.workspace.select("SEF1", 1, 2, expected="new")
        path = self.root / STATE
        state = json.loads(path.read_bytes())
        state["source"]["manifestSha256"] = "c" * 64
        path.write_text(json.dumps(state), encoding="utf-8")
        before = path.read_bytes()
        with self.assertRaisesRegex(EvidenceIssue, "belongs to another"):
            self.workspace.resume()
        self.assertEqual(path.read_bytes(), before)

    def test_missing_topic_and_link_escape_fail(self):
        with self.assertRaisesRegex(EvidenceIssue, "unavailable"):
            self.workspace.select("SEF1", 2, 1, expected="new")
        self.assertFalse((self.root / STATE).exists())
        revision = self.workspace.select("SEF1", 1, 1, expected="new")
        with self.assertRaises(EvidenceIssue):
            self.workspace.link_work(Path("../outside.md"), expected=revision)
        self.assertEqual(json.loads((self.root / STATE).read_bytes())["work"], [])


class MarkdownBlocksTests(unittest.TestCase):
    def test_markdown_blocks_kinds(self):
        lines = [
            "## Heading",
            "",
            "A paragraph with **bold** and a [link](https://example.invalid).",
            "",
            "- one",
            "- two",
            "",
            "```python",
            "x = 1",
            "```",
        ]
        # Rich parsed blocks: inline markup stays raw for the renderer.
        self.assertEqual(markdown_blocks(lines), [
            {"kind": "heading", "level": 2, "text": "Heading"},
            {"kind": "paragraph",
             "text": "A paragraph with **bold** and a [link](https://example.invalid)."},
            {"kind": "list", "items": [
                {"indent": 0, "ordered": False, "number": 0, "text": "one"},
                {"indent": 0, "ordered": False, "number": 0, "text": "two"},
            ]},
            {"kind": "code", "text": "x = 1"},
        ])

class NavigationContractTests(unittest.TestCase):
    def test_rejects_unknown_version_and_wrong_release(self):
        base = {"navigationVersion": 1, "source": {
            "releaseId": "2026.11.1", "manifestSha256": "a" * 64,
            "originCommit": "f" * 40, "repository": "0xbuffdev/open-engineering-education",
            "specification": "v0.2.0",
        }, "toolkit": {}, "programs": [], "validation": {}}
        expected = {"releaseId": "2026.11.1", "manifestSha256": "b" * 64}
        with self.assertRaisesRegex(EvidenceIssue, "version is unsupported"):
            catalog_courses({**base, "navigationVersion": 2}, expected, {}, {})
        with self.assertRaisesRegex(EvidenceIssue, "does not match the selected release"):
            catalog_courses(base, expected, {}, {})
