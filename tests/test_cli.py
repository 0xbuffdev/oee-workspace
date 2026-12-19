"""REL-I04: current-only, no-Git learner CLI against synthetic Toolkit v2 contracts."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oee_workspace import cli
from oee_workspace import evidence as ev
from test_evidence_operations import FakeReader
from test_toolkit_consumer import PIN, valid_export
from test_evidence_schema import valid_attempt


class ReleaseCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "learner"
        self.root.mkdir()
        self.lock = Path(self.temp.name) / "oee-curriculum.lock.json"
        self.lock.write_text(json.dumps(PIN), encoding="utf-8")
        self.reader_patch = patch.object(ev, "load_reader", return_value=FakeReader)
        self.reader_patch.start()
        self.addCleanup(self.reader_patch.stop)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main([*args])
        return code, out.getvalue(), err.getvalue()

    def selection(self):
        return ["--lock", str(self.lock)]

    def test_doctor_uses_release_identity_without_git_checkout(self):
        code, out, err = self.run_cli("doctor", *self.selection(), "--dest", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertIn(PIN["releaseId"], out)
        self.assertIn("offline", out.lower())

    def test_old_revision_and_oee_flags_not_supported(self):
        with self.assertRaises(SystemExit) as e:
            cli.parser().parse_args(["doctor", "--revision", "a" * 40])
        self.assertEqual(e.exception.code, 2)
        with self.assertRaises(SystemExit):
            cli.parser().parse_args(["doctor", "--oee", "../open-engineering-education"])

    def test_missing_reviewed_lock_is_incomplete(self):
        self.lock.unlink()
        code, _, err = self.run_cli("doctor", *self.selection(), "--dest", str(self.root))
        self.assertEqual(code, 3, err)
        self.assertIn("WSE003", err)

    def test_course_add_never_replaces_learner_files(self):
        args = ("course", "add", "SEF1", *self.selection(), "--dest", str(self.root))
        maps = Path(self.temp.name) / "mappings"
        (maps / "SEF").mkdir(parents=True)
        fixture = Path(__file__).parent / "fixtures/2026.11.1/SEF1.json"
        (maps / "SEF/SEF1.json").write_bytes(fixture.read_bytes())
        with patch("oee_workspace.operations.MAPS", maps):
            code, out, err = self.run_cli(*args)
        self.assertEqual(code, 0, err)
        self.assertIn("The reading plan is for a different course version", out)
        notes = self.root / "notes/SEF/SEF1"
        self.assertFalse((notes / "reading-plan.md").exists())
        resources = notes / "resources.md"
        resources.write_text("learner notes", encoding="utf-8")
        code, _, err = self.run_cli(*args)
        self.assertEqual(code, 1)
        self.assertIn("WSC011 [conflict]", err)
        self.assertEqual(resources.read_text(), "learner notes")

    def test_root_lock_not_cwd_and_override_mismatch(self):
        import os
        first = self.root
        second = Path(self.temp.name) / "second"
        second.mkdir()
        other = dict(PIN, releaseId="2026.11.2", manifestSha256="a" * 64)
        (first / "oee-curriculum.lock.json").write_text(json.dumps(PIN), encoding="utf-8")
        (second / "oee-curriculum.lock.json").write_text(json.dumps(other), encoding="utf-8")
        from test_toolkit_consumer import valid_export
        def read(lock, store, code):
            data = valid_export()
            selected = json.loads(lock.read_text(encoding="utf-8"))
            data["source"].update(releaseId=selected["releaseId"],
                                  manifestSha256=selected["manifestSha256"])
            return data
        old = Path.cwd()
        try:
            os.chdir(first)
            with patch.object(FakeReader, "read_pinned_export", side_effect=read):
                code, out, err = self.run_cli("course", "add", "SEF1", "--dest",
                                              str(second), "--preview")
                self.assertEqual(code, 0, err)
                self.assertIn(other["releaseId"], out)
                self.assertFalse((second / "notes").exists())
                code, _, err = self.run_cli("course", "add", "SEF1", "--dest",
                                            str(second), "--lock", str(self.lock))
                self.assertEqual(code, 1, err)
                self.assertIn("disagrees", err)
                self.assertFalse((second / "notes").exists())
                code, out, err = self.run_cli("course", "add", "SEF1", "--dest", str(second))
                self.assertEqual(code, 0, err)
                self.assertIn(other["releaseId"], out)
                self.assertTrue((second / "notes/SEF/SEF1/resources.md").is_file())
                self.assertFalse((first / "notes").exists())
        finally:
            os.chdir(old)

    def test_adoption_preview_preserves_work_and_optional_folders(self):
        notes = self.root / "notes/SEF/SEF1"
        notes.mkdir(parents=True)
        existing = notes / "my-notes.md"
        existing.write_bytes(b"my notes")
        progress = self.root / "progress.md"
        progress.write_bytes(b"my progress")
        code_file = self.root / "study.py"
        code_file.write_bytes(b"my code")
        evidence = self.root / "evidence/old.json"
        evidence.parent.mkdir()
        evidence.write_bytes(b"my evidence")
        files = [existing, progress, code_file, evidence]
        before = {p: p.read_bytes() for p in files}
        args = ("course", "add", "SEF1", *self.selection(), "--dest", str(self.root))
        before_paths = sorted(self.root.rglob("*"))
        code, out, err = self.run_cli(*args, "--preview")
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(self.root.rglob("*")), before_paths)
        code, _, err = self.run_cli(*args)
        self.assertEqual(code, 0, err)
        self.assertFalse((self.root / "labs").exists())
        self.assertFalse((self.root / "exercises").exists())
        code, out, err = self.run_cli(*args, "--labs", "--exercises")
        self.assertEqual(code, 0, err)
        self.assertIn("preserve notes/SEF/SEF1/resources.md", out)
        self.assertTrue((self.root / "labs/SEF/SEF1/README.md").is_file())
        self.assertTrue((self.root / "exercises/SEF/SEF1/README.md").is_file())
        self.assertEqual({p: p.read_bytes() for p in files}, before)

    def test_project_course_creates_only_source_brief_and_note(self):
        data = valid_export()
        data["course"]["type"] = "project"
        with patch.object(FakeReader, "read_pinned_export", return_value=data):
            code, _, err = self.run_cli("course", "add", "SEF1", *self.selection(),
                                         "--dest", str(self.root))
        self.assertEqual(code, 0, err)
        self.assertTrue((self.root / "projects/SEF1/BRIEF.md").is_file())
        self.assertFalse((self.root / "projects/SEF1/docs").exists())
        self.assertFalse((self.root / "labs").exists())
        self.assertFalse((self.root / "exercises").exists())

    def test_note_creation_without_source_and_no_clobber(self):
        args = ("note", "add", "--dest", str(self.root), "--path", "study/notes.md")
        code, _, err = self.run_cli(*args, "--preview")
        self.assertEqual(code, 0, err)
        self.assertFalse((self.root / "study").exists())
        code, _, err = self.run_cli(*args)
        self.assertEqual(code, 0, err)
        note = self.root / "study/notes.md"
        note.write_bytes(b"mine")
        self.assertEqual(self.run_cli(*args)[0], 1)
        self.assertEqual(note.read_bytes(), b"mine")
        self.assertEqual(self.run_cli("note", "add", "--dest", str(self.root),
                                      "--path", "../outside.md")[0], 1)

    def test_note_preview_and_creation_reject_windows_device_names(self):
        for name in ("COM¹.md", "LPT².md", "CON .md", "CONIN$.md", "CONOUT$.md"):
            args = ("note", "add", "--dest", str(self.root),
                    "--path", "notes/" + name)
            for options in (("--preview",), ()):
                with self.subTest(name=name, options=options):
                    code, _, err = self.run_cli(*args, *options)
                    self.assertEqual(code, 1, err)
                    self.assertIn("WSC004", err)
        self.assertFalse((self.root / "notes").exists())

    def test_unknown_course_code_rejected_before_writes(self):
        code, _, _ = self.run_cli("course", "add", "wrong-code", *self.selection(),
                                  "--dest", str(self.root))
        self.assertEqual(code, 1)
        self.assertFalse((self.root / "labs/SEF").exists())

    def test_evidence_init_check_status_and_export(self):
        args = ("evidence", "init", *self.selection(), "--dest", str(self.root),
                "--course", "SEF1", "--assessment", "SEF1-AS1")
        code, out, err = self.run_cli(*args)
        self.assertEqual(code, 0, err)
        attempts = sorted((self.root / "evidence/SEF/SEF1/SEF1-AS1").glob("*.json"))
        self.assertEqual(len(attempts), 1)
        attempt = json.loads(attempts[0].read_text())
        self.assertEqual(attempt["schemaVersion"], 2)
        self.assertEqual(attempt["course"]["releaseId"], PIN["releaseId"])
        self.assertIsNone(attempt["evaluation"])
        code, out, err = self.run_cli("evidence", "check", *self.selection(),
                                      "--dest", str(self.root), "--path", str(attempts[0]))
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("status", *self.selection(),
                                      "--dest", str(self.root), "--course", "SEF1")
        self.assertEqual(code, 0, err)
        self.assertIn("Completion: not determined", out)
        output = "evidence-export.json"
        code, out, err = self.run_cli("export", *self.selection(), "--dest", str(self.root),
                                      "--attempt", attempt["attemptId"], "--output", output)
        self.assertEqual(code, 0, err)
        bundle = json.loads((self.root / output).read_text())
        self.assertEqual(bundle["exportVersion"], 2)
        self.assertEqual(bundle["records"][0]["attempt"]["course"]["manifestSha256"],
                         PIN["manifestSha256"])
        code, _, _ = self.run_cli("export", *self.selection(), "--dest", str(self.root),
                                  "--attempt", attempt["attemptId"], "--output", output)
        self.assertEqual(code, 1)

    def run_cli_buffered(self, *args):
        # print_attempt writes bytes through sys.stdout.buffer, which a
        # plain StringIO capture does not provide.
        raw = io.BytesIO()
        text = io.TextIOWrapper(raw, encoding="utf-8")
        err = io.StringIO()
        with redirect_stdout(text), redirect_stderr(err):
            code = cli.main([*args])
        text.flush()
        text.detach()
        return code, raw.getvalue().decode("utf-8"), err.getvalue()

    def test_evidence_assistance_declaration_cli(self):
        args = ("evidence", "init", *self.selection(), "--dest", str(self.root),
                "--course", "SEF1", "--assessment", "SEF1-AS1",
                "--assistance-class", "other-tool",
                "--assistance-summary", "Used a spreadsheet for the trace.")
        code, out, err = self.run_cli(*args)
        self.assertEqual(code, 0, err)
        attempts = sorted((self.root / "evidence/SEF/SEF1/SEF1-AS1").glob("*.json"))
        attempt_path = attempts[0]
        attempt = json.loads(attempt_path.read_text())
        self.assertEqual(attempt["assistanceDeclaration"],
                         {"assistanceClass": "other-tool",
                          "summary": "Used a spreadsheet for the trace."})
        code, out, err = self.run_cli("evidence", "check", *self.selection(),
                                      "--dest", str(self.root), "--path", str(attempt_path))
        self.assertEqual(code, 0, err)
        self.assertIn("Assistance declaration: other-tool", out)
        code, out, err = self.run_cli_buffered("evidence", "show", *self.selection(),
                                               "--dest", str(self.root), "--path", str(attempt_path))
        self.assertEqual(code, 0, err)
        self.assertIn("Assistance declaration (other-tool): Used a spreadsheet", out)

        # A summary without a class is rejected; clearing removes the object.
        revision = sha256(attempt_path.read_bytes()).hexdigest()
        code, out, err = self.run_cli_buffered("evidence", "update", *self.selection(),
                                               "--dest", str(self.root), "--path", str(attempt_path),
                                               "--revision", revision,
                                               "--assistance-summary", "orphan note")
        self.assertEqual(code, 1)
        self.assertIn("assistance summary requires", err)
        code, out, err = self.run_cli_buffered("evidence", "update", *self.selection(),
                                      "--dest", str(self.root), "--path", str(attempt_path),
                                      "--revision", revision,
                                      "--clear-assistance-declaration")
        self.assertEqual(code, 0, err)
        self.assertIn("Assistance declaration: not declared", out)
        self.assertNotIn("assistanceDeclaration", json.loads(attempt_path.read_text()))

    def test_status_preserves_mixed_evaluators_conflicts_and_disjoint_outcomes(self):
        export = valid_export()
        second = dict(export["outcomes"][0], id="SEF1-O2")
        export["outcomes"].append(second)
        export["assessments"][0]["outcomeIds"].append("SEF1-O2")
        export["coverage"]["SEF1-O2"] = ["SEF1-AS1"]
        folder = self.root / "evidence/SEF/SEF1/SEF1-AS1"
        folder.mkdir(parents=True)
        records = []
        for kind, decision, outcome, label, limits in (
                ("self", "met", "SEF1-O1", "learner", "Self only"),
                ("human", "met", "SEF1-O2", "reviewer", "O2 only"),
                ("human", "not-met", "SEF1-O1", "other reviewer", "Conflicting O1"),
                (None, None, "SEF1-O2", None, None)):
            record = valid_attempt()
            record["outcomeIds"] = [outcome]
            if decision is not None:
                record["evaluation"] = {
                    "decision": decision, "evaluatorKind": kind,
                    "reviewerLabel": label, "limitations": limits,
                    "reviewedAt": "2026-11-21T12:00:00Z",
                    "criteriaSummary": "Reported observation",
                }
            path = folder / (record["attemptId"] + ".json")
            path.write_text(json.dumps(record), encoding="utf-8")
            records.append((record, path, path.read_bytes()))

        with patch.object(FakeReader, "read_pinned_export", return_value=export):
            code, out, err = self.run_cli("status", *self.selection(),
                                          "--dest", str(self.root), "--course", "SEF1")
        self.assertEqual(code, 0, err)
        for record, path, original in records:
            evaluation = record["evaluation"]
            decision = evaluation["decision"] if evaluation else "unevaluated"
            kind = evaluation["evaluatorKind"] if evaluation else "none"
            scope = ", ".join(record["outcomeIds"])
            self.assertIn(f"Attempt {record['attemptId']}: {decision}; "
                          f"evaluator: {kind}; outcomes: {scope}", out)
            if evaluation:
                self.assertIn("Reported reviewer (unverified): "
                              + json.dumps(evaluation["reviewerLabel"]), out)
                self.assertIn("Reported limitations: "
                              + json.dumps(evaluation["limitations"]), out)
            self.assertEqual(path.read_bytes(), original)
        self.assertIn("SEF1-O1 / SEF1-AS1 reported decisions: met, not-met", out)
        self.assertIn("SEF1-O2 / SEF1-AS1 reported decisions: met", out)
        self.assertIn("Required outcome/assessment decision coverage: recorded "
                      "(not mastery)", out)
        self.assertIn("Completion: not determined", out)

    def test_resources_check_rejects_non_release_map(self):
        path = self.root / "map.json"
        path.write_text('{"schemaVersion":2}', encoding="utf-8")
        code, _, err = self.run_cli("resources", "check", *self.selection(), "--map", str(path))
        self.assertEqual(code, 1, err)


if __name__ == "__main__":
    unittest.main()
