"""REL-I04 learner evidence semantics against a single verified synthetic v2 export."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from oee_workspace import evidence as ev
from test_toolkit_consumer import PIN, valid_export
from test_evidence_schema import valid_attempt, COURSE_SHA


class FakeReader:
    class PinnedSourceError(Exception):
        category = "source_missing"

    @staticmethod
    def load_consumer():
        return _consumer()

    @staticmethod
    def read_pinned_export(lock, store, code):
        if code != "SEF1":
            raise AssertionError("fixture exports only SEF1")
        return valid_export()


def _consumer():
    import importlib.util
    script = Path(__file__).resolve().parents[1] / "scripts/verify-oee-export.py"
    spec = importlib.util.spec_from_file_location("test_evidence_release_consumer", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReleaseEvidenceOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "learner"
        self.root.mkdir()
        self.lock = Path(self.temp.name) / "oee-curriculum.lock.json"
        self.lock.write_text(json.dumps(PIN), encoding="utf-8")
        self.patch_reader = patch.object(ev, "load_reader", return_value=FakeReader)
        self.patch_reader.start()
        self.addCleanup(self.patch_reader.stop)
        self.service = ev.EvidenceService(self.root, self.lock)

    def install(self, record=None):
        record = valid_attempt() if record is None else record
        folder = self.root / "evidence/SEF/SEF1/SEF1-AS1"
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / (record["attemptId"] + ".json")
        file.write_text(json.dumps(record), encoding="utf-8")
        return file

    def test_full_release_identification_and_valid_attempt(self):
        file = self.install()
        checked = self.service.check(file)
        self.assertEqual(checked["outcome"], "valid", checked)
        self.assertTrue(checked["sourceValidated"])
        self.assertEqual(checked["releaseId"], PIN["releaseId"])
        self.assertEqual(checked["manifestSha256"], PIN["manifestSha256"])
        self.assertEqual(checked["review"]["status"], "attempt-recorded")

    def test_wrong_digest_and_release_not_reinterpreted(self):
        for field, value in (("releaseId", "2026.11.2"),
                             ("manifestSha256", "f" * 64),
                             ("courseSha256", "e" * 64)):
            record = valid_attempt()
            record["course"][field] = value
            path = self.install(record)
            result = self.service.check(path)
            self.assertEqual(result["outcome"], "invalid", result)
            self.assertEqual(result["findings"][0]["code"], "WSE005")
            path.unlink()

    def test_unknown_assessment_and_outcome_not_auto_granted(self):
        record = valid_attempt()
        record["assessmentId"] = "SEF1-AS9"
        file = self.install(record)
        # Filename location must follow the submitted assessment ID.
        target = file.parent.parent / "SEF1-AS9" / file.name
        target.parent.mkdir(parents=True)
        file.rename(target)
        result = self.service.check(target)
        self.assertEqual(result["outcome"], "invalid", result)
        record = valid_attempt()
        record["outcomeIds"] = ["SEF1-O9"]
        file = self.install(record)
        self.assertEqual(self.service.check(file)["outcome"], "invalid")

    def test_missing_artifact_incomplete_without_file_mutation(self):
        record = valid_attempt()
        record["artifacts"] = [{"kind": "relative-path", "value": "notes/SEF/SEF1/missing.md"}]
        file = self.install(record)
        original = file.read_bytes()
        report = self.service.check(file)
        self.assertEqual(report["outcome"], "incomplete")
        self.assertEqual(file.read_bytes(), original)

    def test_stale_artifact_parent_preserves_per_record_diagnostics(self):
        good = self.install()
        parent = self.root / "notes/report"
        parent.parent.mkdir()
        parent.write_bytes(b"learner file")
        record = valid_attempt()
        record["artifacts"] = [{"kind": "relative-path",
                                "value": "notes/report/child.md"}]
        stale = self.install(record)
        before = {p: p.read_bytes() for p in (good, stale, parent)}
        result = self.service.status("SEF1")
        self.assertEqual(result["counts"],
                         {"valid": 1, "invalid": 0, "incomplete": 1})
        by_path = {item["record"]: item for item in result["records"]}
        finding = by_path[stale.relative_to(self.root).as_posix()]["findings"][0]
        self.assertEqual(finding["code"], "WSE003")
        self.assertIn("parent is not a directory", finding["message"])
        self.assertEqual(by_path[good.relative_to(self.root).as_posix()]["outcome"],
                         "valid")
        self.assertEqual(self.service.check(stale)["findings"], [finding])
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_inaccessible_artifact_remains_an_individual_diagnostic(self):
        good = self.install()
        artifact = self.root / "notes" / "private.md"
        artifact.parent.mkdir()
        artifact.write_bytes(b"learner work")
        record = valid_attempt()
        record["artifacts"] = [{"kind": "relative-path", "value": "notes/private.md"}]
        blocked = self.install(record)
        before = {p: p.read_bytes() for p in (good, blocked, artifact)}
        real_lstat = Path.lstat

        # Compare a pre-resolved path so the mock never recursively calls lstat.
        canonical_artifact = artifact.resolve()

        def inaccessible(path, *args, **kwargs):
            if path == canonical_artifact:
                raise PermissionError("simulated inaccessible artifact")
            return real_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", inaccessible):
            result = self.service.status("SEF1")
        self.assertEqual(result["counts"],
                         {"valid": 1, "invalid": 0, "incomplete": 1})
        item = next(item for item in result["records"]
                    if item["attemptId"] == record["attemptId"])
        self.assertEqual(item["findings"][0]["code"], "WSE003")
        self.assertIn("cannot inspect", item["findings"][0]["message"])
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_artifact_hash_and_symlink_rejected(self):
        path = self.root / "notes/SEF/SEF1/example.md"
        path.parent.mkdir(parents=True)
        path.write_text("evidence", encoding="utf-8")
        record = valid_attempt()
        record["artifacts"] = [{"kind": "relative-path", "value": "notes/SEF/SEF1/example.md",
                                "sha256": hashlib.sha256(b"other").hexdigest()}]
        file = self.install(record)
        self.assertEqual(self.service.check(file)["outcome"], "invalid")
        record["artifacts"][0]["sha256"] = hashlib.sha256(b"evidence").hexdigest()
        file.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(self.service.check(file)["outcome"], "valid")

    def test_no_evidence_projection_does_not_grant_completion(self):
        result = self.service.status("SEF1")
        self.assertEqual(result["counts"]["valid"], 0)
        self.assertEqual(result["courses"][0]["course"], "SEF1")
        self.assertEqual(result["courses"][0]["releaseId"], PIN["releaseId"])
        self.assertEqual(result["courses"][0]["completion"], "not-determined")
        self.assertEqual(result["courses"][0]["assessments"][0]["reportedStates"], ["no-evidence"])

    def test_immutable_selected_record_export_excludes_artifact_bytes(self):
        file = self.install()
        result = self.service.export_selected([file])
        self.assertEqual(result["exportVersion"], 2)
        self.assertEqual(len(result["records"]), 1)
        self.assertFalse(result["artifactBytesIncluded"])
        self.assertFalse(result["reviewerIdentityVerified"])
        with self.assertRaises(ev.EvidenceIssue):
            self.service.export_selected([file, file])

    def test_canonical_discovery_ignores_unrelated_json_and_keeps_bad_attempt(self):
        for name in ("evidence/schemas/attempt-v2.schema.json",
                     "evidence/notes.json", "evidence/SEF/SEF1/SEF1-AS1/notes.json",
                     "evidence/APP/SEF1/SEF1-AS1/" + str(uuid4()) + ".json"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("not JSON", encoding="utf-8")
        self.assertEqual(self.service.status()["counts"],
                         {"valid": 0, "invalid": 0, "incomplete": 0})
        path = self.install()
        path.write_text("{broken", encoding="utf-8")
        before = path.read_bytes()
        result = self.service.status()
        self.assertEqual(result["counts"]["invalid"], 1)
        self.assertEqual(result["records"][0]["record"],
                         path.relative_to(self.root).as_posix())
        self.assertEqual(result["records"][0]["findings"][0]["code"], "WSE001")
        self.assertEqual(path.read_bytes(), before)

    def test_deeply_nested_json_does_not_abort_neighboring_attempt(self):
        good = self.install()
        bad = self.install()
        bad.write_text("[" * 20000 + "]" * 20000, encoding="utf-8")
        before = good.read_bytes(), bad.read_bytes()
        result = self.service.status("SEF1")
        self.assertEqual(result["counts"],
                         {"valid": 1, "invalid": 1, "incomplete": 0})
        by_path = {item["record"]: item for item in result["records"]}
        malformed = by_path[bad.relative_to(self.root).as_posix()]
        self.assertEqual(malformed["findings"][0]["code"], "WSE001")
        # A decoder may reject nesting or successfully decode a non-object.
        # Both must remain invalid, with a diagnostic, across Python runtimes.
        self.assertIn(malformed["findings"][0]["message"], (
            "evidence record JSON nesting exceeds the decoder limit",
            "record must be an object",
        ))
        self.assertEqual(self.service.check(bad)["outcome"], "invalid")
        self.assertEqual(by_path[good.relative_to(self.root).as_posix()]["outcome"],
                         "valid")
        self.assertEqual((good.read_bytes(), bad.read_bytes()), before)

    def test_decoder_recursion_error_is_normalized_and_scan_continues(self):
        good = self.install()
        bad = self.install()
        nested = "[" * 20000 + "]" * 20000
        bad.write_text(nested, encoding="utf-8")
        before = good.read_bytes(), bad.read_bytes()
        real_loads = json.loads

        def decode(value, *args, **kwargs):
            if value == nested:
                raise RecursionError("simulated decoder limit")
            return real_loads(value, *args, **kwargs)

        # Force the decoder failure independently of the runtime's depth limit.
        with patch.object(ev.json, "loads", side_effect=decode):
            result = self.service.status("SEF1")
            checked = self.service.check(bad)
        self.assertEqual(result["counts"],
                         {"valid": 1, "invalid": 1, "incomplete": 0})
        by_path = {item["record"]: item for item in result["records"]}
        malformed = by_path[bad.relative_to(self.root).as_posix()]
        self.assertEqual(malformed["findings"], [{
            "code": "WSE001", "kind": "invalid",
            "message": "evidence record JSON nesting exceeds the decoder limit",
        }])
        self.assertEqual(checked["findings"], malformed["findings"])
        self.assertEqual(by_path[good.relative_to(self.root).as_posix()]["outcome"],
                         "valid")
        self.assertEqual((good.read_bytes(), bad.read_bytes()), before)

    def test_malformed_duplicate_uuid_blocks_valid_record_and_export(self):
        first = self.install()
        second = first.parent.parent / "SEF1-AS2" / first.name
        second.parent.mkdir()
        second.write_text("{broken", encoding="utf-8")
        before = first.read_bytes(), second.read_bytes()
        self.assertEqual(self.service.check(first)["findings"][0]["code"], "WSE008")
        result = self.service.status()
        self.assertEqual(result["counts"]["invalid"], 2)
        for item in result["records"]:
            self.assertIn("WSE008", [finding["code"] for finding in item["findings"]])
        with self.assertRaises(ev.EvidenceIssue):
            self.service.export_selected([first])
        self.assertEqual((first.read_bytes(), second.read_bytes()), before)

    def test_reported_decisions_preserve_partial_outcome_scope(self):
        # Extend the already validated synthetic export with a second outcome
        # on the same assessment; do not infer that the attempt addresses it.
        checked = self.service.source("SEF1")
        checked["outcomes"]["SEF1-O2"] = {}
        checked["assessments"]["SEF1-AS1"]["outcomeIds"].append("SEF1-O2")
        paths = [self.install()]
        for decision in ("met", "not-met", "insufficient"):
            record = valid_attempt()
            record["evaluation"] = {
                "decision": decision, "evaluatorKind": "human",
                "reviewerLabel": "reported reviewer",
                "reviewedAt": "2026-11-21T12:00:00Z",
                "criteriaSummary": "Only O1 was reviewed",
                "limitations": "Partial scope",
            }
            paths.append(self.install(record))
        before = [path.read_bytes() for path in paths]
        result = self.service.status("SEF1")
        self.assertEqual(result["counts"]["valid"], 4)
        course = result["courses"][0]
        row = course["assessments"][0]
        self.assertEqual(row["reportedStates"],
                         ["insufficient", "met", "not-met", "unevaluated"])
        self.assertEqual(row["evidencePreparation"]["attemptsWithArtifactReferences"], 0)
        outcomes = {item["outcomeId"]: item for item in course["outcomes"]}
        self.assertEqual(outcomes["SEF1-O1"]["decisionsRecordedFor"], ["SEF1-AS1"])
        self.assertEqual(outcomes["SEF1-O2"]["decisionsRecordedFor"], [])
        self.assertEqual(outcomes["SEF1-O2"]["outstandingAssessmentIds"], ["SEF1-AS1"])
        self.assertFalse(course["allRequiredAssessmentDecisionsRecorded"])
        self.assertEqual(course["studyActivity"], "not-tracked")
        self.assertEqual(course["completion"], "not-determined")
        self.assertFalse(result["educationalAchievementDetermined"])
        for item in result["records"]:
            self.assertFalse(item["review"]["reviewerIdentityVerified"])
            self.assertEqual(item["outcomeIds"], ["SEF1-O1"])
        self.assertEqual([path.read_bytes() for path in paths], before)
        self.assertEqual(len(self.service.export_selected([paths[0]])["records"]), 1)

        # A decision for the remaining outcome completes decision coverage,
        # even if it reports not-met. It never establishes course completion.
        remaining = valid_attempt()
        remaining["outcomeIds"] = ["SEF1-O2"]
        remaining["evaluation"] = {
            "decision": "not-met", "evaluatorKind": "self",
            "reviewerLabel": "learner",
            "reviewedAt": "2026-11-21T12:00:00Z",
            "criteriaSummary": "O2 checked",
            "limitations": "Self-assessment only",
        }
        last = self.install(remaining)
        last_before = last.read_bytes()
        complete = self.service.status("SEF1")["courses"][0]
        self.assertTrue(complete["allRequiredAssessmentDecisionsRecorded"])
        self.assertTrue(all(not item["outstandingAssessmentIds"]
                            for item in complete["outcomes"]))
        self.assertEqual(complete["completion"], "not-determined")
        self.assertEqual(last.read_bytes(), last_before)
        self.assertEqual([path.read_bytes() for path in paths], before)

    def test_missing_lock_blocks_source_without_guessing(self):
        self.lock.unlink()
        with self.assertRaises(ev.EvidenceIssue) as caught:
            ev.EvidenceService(self.root, self.lock).source("SEF1")
        self.assertEqual(caught.exception.kind, "incomplete")


if __name__ == "__main__":
    unittest.main()
