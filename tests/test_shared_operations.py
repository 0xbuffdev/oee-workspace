"""Direct application operations use the same offline domain as the CLI."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oee_workspace import evidence as ev, operations as ops
from oee_workspace.local import PublicationError
from test_evidence_operations import FakeReader
from test_toolkit_consumer import PIN, valid_export


class SharedOperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "learner"
        self.root.mkdir()
        self.lock = self.root / "oee-curriculum.lock.json"
        self.lock.write_text(json.dumps(PIN), encoding="utf-8")
        patcher = patch.object(ev, "load_reader", return_value=FakeReader)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_course_views_and_preview_are_read_only(self):
        before = list(self.root.rglob("*"))
        out = StringIO()
        with redirect_stdout(out):
            view = ops.read_course_resources(self.root, "SEF1")
            plan = ops.plan_course(self.root, "SEF1")
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(view["course"]["source"]["releaseId"], PIN["releaseId"])
        self.assertIsNone(view["guide"])
        self.assertEqual(list(self.root.rglob("*")), before)
        self.assertEqual(ops.publish_course_plan(plan), [Path("notes/SEF/SEF1/resources.md")])
        note = self.root / "notes/SEF/SEF1/resources.md"
        note.write_bytes(b"learner work")
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.publish_course_plan(ops.plan_course(self.root, "SEF1"))
        self.assertEqual(raised.exception.code, "WSC011")
        self.assertEqual(note.read_bytes(), b"learner work")

    def test_note_preview_and_conflict_without_source(self):
        self.lock.unlink()
        rel = Path("notes/my-note.md")
        self.assertEqual(ops.create_note(self.root, rel, preview=True), rel)
        self.assertFalse((self.root / "notes").exists())
        ops.create_note(self.root, rel)
        (self.root / rel).write_bytes(b"mine")
        with self.assertRaises(ev.EvidenceIssue):
            ops.create_note(self.root, rel)
        with self.assertRaises(PublicationError):
            ops.create_note(self.root, Path("../outside.md"), preview=True)
        self.assertEqual((self.root / rel).read_bytes(), b"mine")

    def test_selected_root_and_mismatched_lock(self):
        other = self.root.parent / "other.json"
        other.write_text(json.dumps(dict(PIN, releaseId="2026.11.2",
                                         manifestSha256="a" * 64)), encoding="utf-8")
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.plan_course(self.root, "SEF1", lock=other)
        self.assertEqual(raised.exception.code, "WSE005")
        self.assertFalse((self.root / "notes").exists())
        self.lock.unlink()
        with self.assertRaises(ev.EvidenceIssue) as missing:
            ops.read_course(self.root, "SEF1")
        self.assertEqual(missing.exception.kind, "incomplete")

    def test_attempt_projection_and_selected_export(self):
        first = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")
        second = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")
        paths = [self.root / row["path"] for row in (first, second)]
        original = [path.read_bytes() for path in paths]
        report = ops.check_attempt(self.root, first["path"])
        self.assertEqual(report["outcome"], "valid", report)
        self.assertIsNone(report["review"]["decision"])
        projection = ops.evidence_status(self.root, "SEF1")
        self.assertEqual(projection["counts"]["valid"], 2)
        self.assertFalse(projection["educationalAchievementDetermined"])
        output = Path("selection.json")
        result = ops.export_attempts(self.root, [report["attemptId"]], output)
        self.assertEqual(result, {"path": output, "count": 1})
        package = json.loads((self.root / output).read_text(encoding="utf-8"))
        self.assertEqual(len(package["records"]), 1)
        self.assertFalse(package["artifactBytesIncluded"])
        self.assertEqual(package["records"][0]["attempt"]["attemptId"], report["attemptId"])
        with self.assertRaises(ev.EvidenceIssue):
            ops.export_attempts(self.root, [report["attemptId"]], output)
        self.assertEqual([path.read_bytes() for path in paths], original)

    def test_home_relative_store_is_expanded_and_frozen_across_cwd_change(self):
        import os

        # Patch home lookup portably rather than rely on CI's real home.
        home = self.root.parent / "home"
        home.mkdir()
        expected = home / "oee-store"
        expected.mkdir()
        seen = []

        def read(lock, store, code):
            seen.append(store)
            self.assertEqual(store, expected)
            return valid_export()

        original_cwd = Path.cwd()
        try:
            with (patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home)}),
                  patch.object(FakeReader, "read_pinned_export", side_effect=read)):
                plan = ops.plan_course(self.root, "SEF1", store=Path("~/oee-store"))
                self.assertEqual(plan["store"], expected)
                os.chdir(home)
                self.assertEqual(ops.publish_course_plan(plan),
                                 [Path("notes/SEF/SEF1/resources.md")])
        finally:
            os.chdir(original_cwd)
        self.assertEqual(seen, [expected, expected])

    def test_changed_selected_release_rejects_genuine_plan_before_writes(self):
        original = self.root / "progress.md"
        original.write_bytes(b"learner progress")
        plan = ops.plan_course(self.root, "SEF1", labs=True)
        selected = dict(PIN, releaseId="2026.11.2", manifestSha256="d" * 64)
        self.lock.write_text(json.dumps(selected), encoding="utf-8")
        updated = valid_export()
        updated["source"].update(releaseId=selected["releaseId"],
                                 manifestSha256=selected["manifestSha256"])
        with patch.object(FakeReader, "read_pinned_export", return_value=updated):
            with self.assertRaises(ev.EvidenceIssue) as raised:
                ops.publish_course_plan(plan)
        self.assertEqual(raised.exception.code, "WSE005")
        self.assertFalse((self.root / "notes").exists())
        self.assertFalse((self.root / "labs").exists())
        self.assertEqual(original.read_bytes(), b"learner progress")
        self.assertEqual(json.loads(self.lock.read_text(encoding="utf-8")), selected)

    def test_missing_selected_lock_rejects_genuine_plan_before_writes(self):
        original = self.root / "progress.md"
        original.write_bytes(b"learner progress")
        plan = ops.plan_course(self.root, "SEF1", exercises=True)
        self.lock.unlink()
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.publish_course_plan(plan)
        self.assertEqual(raised.exception.kind, "incomplete")
        self.assertFalse(self.lock.exists())
        self.assertFalse((self.root / "notes").exists())
        self.assertFalse((self.root / "exercises").exists())
        self.assertEqual(original.read_bytes(), b"learner progress")

    def test_removed_local_lock_rejects_plan_even_with_matching_override(self):
        override = self.root.parent / "approved.json"
        override.write_bytes(self.lock.read_bytes())
        plan = ops.plan_course(self.root, "SEF1", lock=override)
        self.lock.unlink()
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.publish_course_plan(plan)
        self.assertEqual(raised.exception.code, "WSE003")
        self.assertFalse((self.root / "notes").exists())
        self.assertEqual(json.loads(override.read_text(encoding="utf-8")), PIN)

    def test_removed_preserved_destination_rejects_before_any_write(self):
        preserved = self.root / "notes/SEF/SEF1/resources.md"
        preserved.parent.mkdir(parents=True)
        preserved.write_bytes(b"existing notes")
        other = preserved.parent / "personal.md"
        other.write_bytes(b"unrelated learner file")
        plan = ops.plan_course(self.root, "SEF1", labs=True)
        self.assertTrue(plan["entries"][0][2])
        preserved.unlink()
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.publish_course_plan(plan)
        self.assertEqual(raised.exception.code, "WSC004")
        self.assertFalse(preserved.exists())
        self.assertFalse((self.root / "labs").exists())
        self.assertEqual(other.read_bytes(), b"unrelated learner file")

    def test_late_collision_at_second_destination_blocks_first_write(self):
        plan = ops.plan_course(self.root, "SEF1", labs=True)
        target = self.root / "labs/SEF/SEF1/README.md"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"learner lab")
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.publish_course_plan(plan)
        self.assertEqual(raised.exception.code, "WSC004")
        self.assertFalse((self.root / "notes").exists())
        self.assertEqual(target.read_bytes(), b"learner lab")

    def test_edit_to_preserved_file_is_not_overwritten(self):
        preserved = self.root / "notes/SEF/SEF1/resources.md"
        preserved.parent.mkdir(parents=True)
        preserved.write_bytes(b"original notes")
        plan = ops.plan_course(self.root, "SEF1", labs=True)
        preserved.write_bytes(b"edited notes")
        self.assertEqual(ops.publish_course_plan(plan),
                         [Path("labs/SEF/SEF1/README.md")])
        self.assertEqual(preserved.read_bytes(), b"edited notes")

    def test_late_course_collision_preserves_new_learner_file(self):
        plan = ops.plan_course(self.root, "SEF1")
        target = self.root / plan["entries"][0][0]
        target.parent.mkdir(parents=True)
        target.write_bytes(b"late learner file")
        with self.assertRaises(ev.EvidenceIssue) as raised:
            ops.publish_course_plan(plan)
        self.assertEqual(raised.exception.code, "WSC004")
        self.assertEqual(target.read_bytes(), b"late learner file")


if __name__ == "__main__":
    unittest.main()
