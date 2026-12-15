"""Local study revisions, conflict safety and confined learner references."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oee_workspace.evidence import EvidenceIssue
from oee_workspace.study import (
    STATE, WRITE_LOCK, StudyWorkspace, catalog_courses, markdown_blocks,
    snapshot_blocks,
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


class LessonSnapshotTests(unittest.TestCase):
    """WS-I29: verified-release lesson sections become snapshot blocks."""

    COURSE_MD = "\n".join([
        "# SEF1 — Foundations",                              # 1
        "",                                                  # 2
        "## Modules",                                        # 3
        "",                                                  # 4
        "### Module 1 — Bits",                               # 5
        "",                                                  # 6
        "#### Lessons",                                      # 7
        "",                                                  # 8
        "1. **First** — Do the first thing.",                # 9
        "2. **Second** — Explain the second thing.",         # 10
        "",                                                  # 11
        "### Module 2 — Gates",                              # 12
        "",                                                  # 13
        "1. **Third** — Build the third thing.",             # 14
        "",                                                  # 15
        "## Completion requirements",                        # 16
        "",                                                  # 17
        "Pass everything.",                                  # 18
    ])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.course_sha = "a" * 64
        self.course = {
            "code": "SEF1", "courseSha256": self.course_sha, "title": "Foundations",
            "prerequisites": [],
            "modules": [
                {"number": 1, "title": "Bits",
                 "location": {"path": "curriculum/SEF/SEF1.md", "line": 5},
                 "lessons": [
                     {"ordinal": 1, "title": "First",
                      "location": {"path": "curriculum/SEF/SEF1.md", "line": 9}},
                     {"ordinal": 2, "title": "Second",
                      "location": {"path": "curriculum/SEF/SEF1.md", "line": 10}},
                 ]},
                {"number": 2, "title": "Gates",
                 "location": {"path": "curriculum/SEF/SEF1.md", "line": 12},
                 "lessons": [
                     {"ordinal": 1, "title": "Third",
                      "location": {"path": "curriculum/SEF/SEF1.md", "line": 14}},
                 ]},
            ],
        }
        self.workspace = StudyWorkspace(self.root)
        document = {"source": {"releaseId": "2026.12.1",
                               "manifestSha256": "b" * 64}}
        navigation = patch.object(
            StudyWorkspace, "_navigation",
            return_value=(document, {"SEF1": self.course}))
        navigation.start()
        self.addCleanup(navigation.stop)

    def _reader(self, text=None, sha=None):
        payload = {"path": "curriculum/SEF/SEF1.md",
                   "sha256": self.course_sha if sha is None else sha,
                   "text": self.COURSE_MD if text is None else text}
        patcher = patch("oee_workspace.study.load_reader")
        reader = patcher.start()
        self.addCleanup(patcher.stop)
        reader.return_value.read_pinned_artifact.return_value = payload
        return reader.return_value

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
        # Rich parsed blocks: inline markup stays raw for each renderer;
        # the wire projection (snapshot_blocks) flattens it to text.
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
        wire = snapshot_blocks("\n".join(lines), "Heading", 1, [])
        self.assertIn({
            "kind": "paragraph", "text": "A paragraph with bold and a link."}, wire)
        self.assertIn({"kind": "list", "items": ["one", "two"]}, wire)

    def test_snapshot_blocks_strip_title_prefix_and_bound_section(self):
        blocks = snapshot_blocks(self.COURSE_MD, "First", 9, [5, 9, 10, 12, 14])
        self.assertEqual(blocks, [
            {"kind": "heading", "level": 3, "text": "First"},
            {"kind": "paragraph", "text": "Do the first thing."},
        ])
        # The last lesson stops at the top-level heading, not at EOF.
        blocks = snapshot_blocks(self.COURSE_MD, "Third", 14, [5, 9, 10, 12, 14])
        self.assertEqual(blocks, [
            {"kind": "heading", "level": 3, "text": "Third"},
            {"kind": "paragraph", "text": "Build the third thing."},
        ])

    def test_lesson_snapshot_identity_and_binding(self):
        reader = self._reader()
        result = self.workspace.lesson_snapshot("SEF1", 1, 1)
        self.assertIsNotNone(result)
        self.assertEqual(result["focus"], {
            "releaseId": "2026.12.1", "manifestSha256": "b" * 64,
            "course": "SEF1", "module": 1, "lesson": 1})
        self.assertNotIn("courseSha256", result["snapshot"])
        self.assertEqual(result["snapshot"]["resources"], [])
        self.assertEqual(result["snapshot"]["blocks"], [
            {"kind": "heading", "level": 3, "text": "First"},
            {"kind": "paragraph", "text": "Do the first thing."},
        ])
        reader.read_pinned_artifact.assert_called_once()
        self.assertEqual(
            reader.read_pinned_artifact.call_args.args[2:], ("SEF1", "lesson"))

    def test_lesson_snapshot_carries_reviewed_resource_metadata(self):
        self._reader()
        reviewed = patch("oee_workspace.study.topic_resources", return_value={
            "resources": [
                {"item": {"title": "Ref", "access": {
                    "mode": "free", "url": "https://example.invalid/r"}},
                 "locator": "Ch 1", "mapping": {}},
                {"item": {"title": "Book", "access": {
                    "mode": "paid", "notes": "no url"}},
                 "locator": "Ch 2", "mapping": {}},
                {"item": {"title": "Insecure", "access": {
                    "mode": "free", "url": "http://example.invalid/"}},
                 "locator": "Ch 3", "mapping": {}},
            ]})
        reviewed.start()
        self.addCleanup(reviewed.stop)
        result = self.workspace.lesson_snapshot("SEF1", 1, 1)
        self.assertEqual(result["snapshot"]["resources"], [
            {"title": "Ref", "locator": "Ch 1",
             "url": "https://example.invalid/r", "access": "free"},
            {"title": "Book", "locator": "Ch 2", "url": "", "access": "paid"},
            {"title": "Insecure", "locator": "Ch 3", "url": "", "access": "free"},
        ])

    def test_lesson_snapshot_unbound_or_missing_returns_none(self):
        self._reader(sha="f" * 64)
        self.assertIsNone(self.workspace.lesson_snapshot("SEF1", 1, 1))
        self._reader()
        self.assertIsNone(self.workspace.lesson_snapshot("SEF1", 9, 1))
        self.assertIsNone(self.workspace.lesson_snapshot("NOPE1", 1, 1))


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
