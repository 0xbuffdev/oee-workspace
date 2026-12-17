"""Direct application operations use the same offline domain as the CLI."""
from contextlib import redirect_stdout
from hashlib import sha256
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

    def test_attempt_update_preserves_provenance_and_optional_fields(self):
        relative = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")["path"]
        filename = self.root / relative
        original = json.loads(filename.read_bytes())
        original["assistance"] = {"declaredMode": "collaborative", "summary": "Peer discussion"}
        original["artifacts"] = [{"kind": "external-url", "value": "https://example.org/report"}]
        filename.write_text(json.dumps(original), encoding="utf-8")
        work = self.root / "report.md"
        work.write_bytes(b"Original learner work")

        opened = ops.read_attempt(self.root, relative)
        self.assertEqual(opened["evaluationState"], "unevaluated")
        saved = ops.update_attempt(self.root, relative, expected_revision=opened["revision"],
                                   artifact_paths=["report.md"], observations=[("self-note", "Tested")])
        self.assertEqual(saved["artifacts"][1]["sha256"], sha256(work.read_bytes()).hexdigest())
        self.assertEqual(saved["artifacts"][0], original["artifacts"][0])
        self.assertEqual(saved["observations"], [{"kind": "self-note", "summary": "Tested"}])
        self.assertEqual(saved["evaluationState"], "unevaluated")
        after = json.loads(filename.read_bytes())
        for key in ("attemptId", "recordedAt", "course", "assessmentId", "assistance"):
            self.assertEqual(after[key], original[key])

    def test_assistance_declaration_round_trips_and_exports_selectively(self):
        # Absence is not declared, never "none" (WSD-004).
        relative = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")["path"]
        filename = self.root / relative
        view = ops.read_attempt(self.root, relative)
        self.assertIsNone(view["assistanceDeclaration"])
        report = ops.check_attempt(self.root, relative)
        self.assertEqual(report["assistanceDeclaration"],
                         {"declared": False, "assistanceClass": None, "summary": None})

        # Declaring connects no authority effect: review projection is unchanged (WSD-005).
        view = ops.update_attempt(
            self.root, relative, expected_revision=view["revision"],
            assistance_declaration={"assistanceClass": "ai-assistant",
                                    "summary": "Used a chat assistant for the trace."})
        self.assertEqual(view["assistanceDeclaration"],
                         {"assistanceClass": "ai-assistant",
                          "summary": "Used a chat assistant for the trace."})
        self.assertEqual(view["evaluationState"], "unevaluated")
        self.assertEqual(view["review"], report["review"])
        report = ops.check_attempt(self.root, relative)
        self.assertTrue(report["assistanceDeclaration"]["declared"])

        # Oversize text and class+clear together are rejected without a write (WSD-002/3).
        before = filename.read_bytes()
        with self.assertRaisesRegex(ev.EvidenceIssue, "280"):
            ops.update_attempt(self.root, relative, expected_revision=view["revision"],
                               assistance_declaration={"assistanceClass": "none",
                                                       "summary": "x" * 281})
        with self.assertRaisesRegex(ev.EvidenceIssue, "clearing"):
            ops.update_attempt(self.root, relative, expected_revision=view["revision"],
                               assistance_declaration={"assistanceClass": "none", "summary": ""},
                               clear_assistance_declaration=True)
        self.assertEqual(filename.read_bytes(), before)

        # Export travels only with the selected record (WSD-006).
        other = ops.create_attempt(
            self.root, "SEF1", "SEF1-AS1",
            assistance_declaration={"assistanceClass": "none", "summary": ""})["path"]
        plain = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")["path"]
        for ident, expect_declaration in ((relative.stem, True), (plain.stem, False)):
            output = Path(f"exports/{ident[:8]}.json")
            ops.export_attempts(self.root, [ident], output)
            package = json.loads((self.root / output).read_text(encoding="utf-8"))
            stored = package["records"][0]["attempt"]
            self.assertEqual("assistanceDeclaration" in stored, expect_declaration)
        declared_view = ops.read_attempt(self.root, other)
        self.assertEqual(declared_view["assistanceDeclaration"],
                         {"assistanceClass": "none", "summary": ""})

        # Clearing removes the object; the record stays valid (WSD-001).
        view = ops.update_attempt(self.root, relative, expected_revision=view["revision"],
                                  clear_assistance_declaration=True)
        self.assertIsNone(view["assistanceDeclaration"])
        self.assertNotIn("assistanceDeclaration", json.loads(filename.read_bytes()))

    def test_progress_summary_counts_activity_and_attempts(self):
        from oee_workspace.study import StudyWorkspace

        course = {
            "code": "SEF1", "courseSha256": "a" * 64, "title": "Foundations",
            "prerequisites": [], "prerequisiteText": "None",
            "modules": [{"number": 1, "title": "Module", "lessons": [
                {"ordinal": 1, "title": "First"}, {"ordinal": 2, "title": "Second"},
            ]}],
        }
        document = {"source": {"releaseId": "2026.11.1", "manifestSha256": "b" * 64},
                    "programs": [{"code": "SEF", "courses": [course]}]}
        with patch.object(StudyWorkspace, "_navigation",
                          return_value=(document, {"SEF1": course})):
            study = StudyWorkspace(self.root, self.lock)
            revision = study.select("SEF1", 1, 1, expected="new")
            study.mark_activity(expected=revision)
            ops.create_attempt(self.root, "SEF1", "SEF1-AS1", lock=self.lock)
            summary = ops.progress_summary(self.root, lock=self.lock)
        self.assertEqual(summary["currentTopic"],
                         {"course": "SEF1", "module": 1, "lesson": 1, "title": "First"})
        self.assertEqual(summary["courses"], [{
            "course": "SEF1", "title": "Foundations", "topicsTotal": 2,
            "topicsMarked": 1, "attempts": 1, "decisionsRecorded": 0}])
        self.assertEqual(summary["totalTopicsMarked"], 1)
        self.assertEqual(summary["totalAttempts"], 1)
        self.assertEqual(summary["totalDecisionsRecorded"], 0)

    def test_attempt_evaluation_declares_scope_and_remains_explicit(self):
        export = valid_export()
        second = {**export["outcomes"][0], "id": "SEF1-O2"}
        export["outcomes"].append(second)
        export["assessments"][0]["outcomeIds"].append(second["id"])
        export["coverage"][second["id"]] = ["SEF1-AS1"]
        def selected_export(*_):
            return export

        with patch.object(FakeReader, "read_pinned_export", side_effect=selected_export):
            relative = ops.create_attempt(self.root, "SEF1", "SEF1-AS1",
                                          outcome_ids=["SEF1-O1"])["path"]
            view = ops.read_attempt(self.root, relative)
            self.assertEqual(view["outcomeIds"], ["SEF1-O1"])
            self.assertEqual(view["assessmentOutcomeIds"], ["SEF1-O1", "SEF1-O2"])
            for decision in ("met", "not-met", "insufficient"):
                view = ops.update_attempt(
                    self.root, relative, expected_revision=view["revision"],
                    evaluation=ops.ReportedEvaluation(decision, "self", "Learner",
                                                      "Checked the stated criteria", "One outcome"),
                )
                self.assertEqual(view["evaluationState"], f"reported-{decision}")
                self.assertFalse(view["review"]["reviewerIdentityVerified"])
            with self.assertRaisesRegex(ev.EvidenceIssue, "outcome scope"):
                ops.update_attempt(self.root, relative, expected_revision=view["revision"],
                                   outcome_ids=["SEF1-O1", "SEF1-O2"])
            view = ops.update_attempt(self.root, relative, expected_revision=view["revision"],
                                      outcome_ids=["SEF1-O2"], clear_evaluation=True)
            self.assertEqual(view["evaluationState"], "unevaluated")
            self.assertEqual(view["outcomeIds"], ["SEF1-O2"])

    def test_invalid_attempt_updates_and_stale_writes_preserve_bytes(self):
        relative = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")["path"]
        filename = self.root / relative
        before = filename.read_bytes()
        revision = sha256(before).hexdigest()
        for edits, diagnostic in (
            ({"artifact_paths": ["../outside.md"]}, "traverse"),
            ({"artifact_paths": ["missing.md"]}, "does not exist"),
            ({"outcome_ids": ["SEF1-O9"]}, "not evaluated"),
            ({"evaluation": ops.ReportedEvaluation("met", "automated", "CI", "Passed", "")},
             "automated observations"),
        ):
            with self.subTest(edits=edits), self.assertRaisesRegex(ev.EvidenceIssue, diagnostic):
                ops.update_attempt(self.root, relative, expected_revision=revision, **edits)
            self.assertEqual(filename.read_bytes(), before)

        record = json.loads(before)
        work = self.root / "report.md"
        work.write_bytes(b"Modified work")
        record["artifacts"] = [{"kind": "relative-path", "value": "report.md", "sha256": "a" * 64}]
        altered = json.dumps(record).encode("utf-8")
        filename.write_bytes(altered)
        with self.assertRaisesRegex(ev.EvidenceIssue, "changed"):
            ops.update_attempt(self.root, relative, expected_revision=revision,
                               observations=[("self-note", "Stale")])
        with self.assertRaisesRegex(ev.EvidenceIssue, "sha256 does not match"):
            ops.update_attempt(self.root, relative, expected_revision=sha256(altered).hexdigest(),
                               observations=[("self-note", "Current")])
        self.assertEqual(filename.read_bytes(), altered)

    def test_attempt_conflicts_and_duplicate_ids_preserve_prior_bytes(self):
        relative = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")["path"]
        filename = self.root / relative
        before = filename.read_bytes()
        revision = sha256(before).hexdigest()
        guard = filename.with_name(f".{filename.name}.lock")
        guard.touch()
        with self.assertRaisesRegex(ev.EvidenceIssue, "in progress"):
            ops.update_attempt(self.root, relative, expected_revision=revision,
                               observations=[("self-note", "Conflicting write")])
        guard.unlink()
        with patch("oee_workspace.local.os.replace", side_effect=OSError("interrupted")):
            with self.assertRaisesRegex(OSError, "interrupted"):
                ops.update_attempt(self.root, relative, expected_revision=revision,
                                   observations=[("self-note", "Interrupted write")])
        self.assertEqual(list(filename.parent.iterdir()), [filename])
        duplicate = filename.parent.with_name("SEF1-AS2") / filename.name
        duplicate.parent.mkdir()
        duplicate.write_bytes(before)
        with self.assertRaisesRegex(ev.EvidenceIssue, "UUID exists"):
            ops.update_attempt(self.root, relative, expected_revision=revision,
                               observations=[("self-note", "Duplicate identity")])
        self.assertEqual(filename.read_bytes(), before)
        self.assertEqual(duplicate.read_bytes(), before)

    def test_manual_edit_during_staging_is_preserved(self):
        relative = ops.create_attempt(self.root, "SEF1", "SEF1-AS1")["path"]
        filename = self.root / relative
        before = filename.read_bytes()
        manually_edited = before + b"\n"
        with patch("oee_workspace.local.os.fsync", side_effect=lambda fd: filename.write_bytes(manually_edited)):
            with self.assertRaisesRegex(ev.EvidenceIssue, "changed during"):
                ops.update_attempt(self.root, relative, expected_revision=sha256(before).hexdigest(),
                                   observations=[("self-note", "Workspace update")])
        self.assertEqual(filename.read_bytes(), manually_edited)
        self.assertEqual(list(filename.parent.iterdir()), [filename])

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
