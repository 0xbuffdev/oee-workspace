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
from test_toolkit_consumer import PIN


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
