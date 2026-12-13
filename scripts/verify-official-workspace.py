#!/usr/bin/env python3
"""Independent Workspace acceptance against the REAL public OEE signed release.

No fixture signer, Git source checkout, learner files, secrets, hosted grading
or network fetch inside this test. GitHub Actions acquires audited release
assets first; this script requires those local assets and the official wheel.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile

RELEASE = "2026.12.1"
MANIFEST_SHA256 = "50f8483571894cfb296778d75f1a59acbf1c598826168716ffb8ded7d90c4a23"


def require(condition: bool, description: str) -> None:
    if not condition:
        raise AssertionError(description)


def execute(args: list[str], *, cwd: Path, env: dict, expected: int = 0) -> str:
    result = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180, check=False,
    )
    if result.returncode != expected:
        raise AssertionError(
            f"unexpected exit {result.returncode} (expected {expected}) "
            f"for {args}: {result.stderr[:800]}"
        )
    return result.stdout


def verify_study(cli, learner: Path, store: Path) -> str:
    selection_args = ("--dest", str(learner), "--store", str(store))
    catalog_text = cli("study", "catalog", *selection_args)
    navigation = json.loads(catalog_text)
    require([program["code"] for program in navigation["programs"]] ==
            ["SEF", "APP", "SYS", "AI", "SEC"], "program catalog order changed")
    courses = [course for program in navigation["programs"] for course in program["courses"]]
    require(len(courses) == 76 and sum(c["membership"] == "elective" for c in courses) == 11,
            "catalog membership or coverage changed")
    require([c["code"] for c in courses[:4]] == ["SEF1", "SEF2", "SEF11", "SEF3"],
            "authored SEF route was not preserved")
    before = json.loads(cli("study", "resume", *selection_args))
    require(before["revision"] == "new" and before["topic"] is None, "unexpected initial study state")
    revision = json.loads(cli("study", "select", "SEF2", "1", "1", *selection_args,
                              "--revision", before["revision"]))["revision"]
    note = Path("notes/ws-i18-smoke.md")
    cli("note", "add", "--dest", str(learner), "--path", note.as_posix())
    revision = json.loads(cli("study", "link", note.as_posix(), *selection_args,
                              "--revision", revision))["revision"]
    cli("study", "mark", *selection_args, "--revision", revision)
    resumed = json.loads(cli("study", "resume", *selection_args))
    require(resumed["state"]["selection"]["course"] == "SEF2"
            and resumed["state"]["selection"] in resumed["state"]["activity"]
            and resumed["state"]["work"][0]["path"] == note.as_posix(),
            "restart lost the exact topic, activity, or linked note")
    require("resource map" in resumed["topic"]["resourceNotice"].lower()
            and resumed["topic"]["lesson"]["ordinal"] == 1,
            "unmapped course could not resume a published lesson")
    state = (learner / "oee-study-state.json").read_bytes()
    cli("study", "select", "SEF1", "1", "1", *selection_args, "--revision", revision, expected=1)
    require((learner / "oee-study-state.json").read_bytes() == state,
            "stale selection replaced study state")
    return hashlib.sha256(catalog_text.encode("utf-8")).hexdigest()


def snapshot(folder: Path) -> dict:
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def verify_previous(cli, workspace: Path, root: Path, store: Path) -> dict:
    learner = root / "previous"
    learner.mkdir()
    name = "oee-curriculum.lock.json"
    fixture = workspace / "tests/fixtures/2026.11.1"
    (learner / name).write_bytes((fixture / name).read_bytes())
    shared = ["--store", str(store)]
    destination = [*shared, "--dest", str(learner)]
    context = json.loads(cli("assessment-context", "SEF1", *destination))
    require(context["applicability"] == "source-indexed", "SEF1 index missing")
    require(any(r["kind"] == "optional-practice" and not r["assessmentIds"]
                for r in context["reviewedRanges"]), "optional practice misclassified")
    # Published SEF1 acceptance fixture; no course-specific runtime policy.
    ranges = context["reviewedRanges"]
    all_ids = ["SEF1-AS1", "SEF1-AS2", "SEF1-AS3"]
    expected = [
        ("completion-rules", 172, 192, all_ids),
        ("shared-rules", 194, 212, all_ids),
        ("shared-rules", 214, 273, ["SEF1-AS3"]),
        ("assessment-definition", 277, 297, ["SEF1-AS1"]),
        ("assessment-definition", 299, 327, ["SEF1-AS2"]),
        ("assessment-definition", 329, 362, ["SEF1-AS3"]),
        ("optional-practice", 364, 388, []),
        ("completion-rules", 390, 398, all_ids),
    ]
    require([(r["kind"], r["location"]["startLine"], r["location"]["endLine"],
              r["assessmentIds"]) for r in ranges] == expected, "SEF1 applicability changed")
    require(context["source"]["courseSha256"] ==
            "87f557cac53f6d3aebfe0c808858b620acae7b3a8d50ea5ea468a0e2c2b953bb",
            "SEF1 acceptance fixture source changed")
    checker = runpy.run_path(str(workspace / "scripts/verify-assessment-context.py"))
    lines = checker["lines"](context["documents"][0]["markdown"])

    def excerpt(index):
        loc = ranges[index]["location"]
        return "".join(lines[loc["startLine"] - 1:loc["endLine"]])

    shared_rules = excerpt(1)
    require("For SEF1-AS1 and SEF1-AS2" in shared_rules and
            "inspectable simulator circuits" in shared_rules and
            "fully gate-implemented CPU is **not required**" in shared_rules,
            "conditional circuit requirements lost")
    require("inspectable simulator files" in excerpt(3) and
            "independently inspectable" in excerpt(4), "circuit evidence lost")
    machine = excerpt(2)
    for phrase in ("these three reset to zero", "reset `Z=0`", "**untaken** `JZ`",
                   "without changing `PC`, registers, RAM, or device latches",
                   "`STORE F0` sets the display latch", "`LOAD F1` before input"):
        require(phrase in machine, "AS3 reference machine constraint lost: " + phrase)
    require("without partial state commits" in excerpt(5) and
            "not additional summative submissions" in excerpt(6),
            "AS3 fault or optional-practice semantics lost")
    requirements = cli("evidence", "requirements", *destination,
                       "--course", "SEF1", "--assessment", "SEF1-AS1")
    required, optional = requirements.split("\n\nOptional practice\n\n", 1)
    require("#L277-L297" in required and "inspectable simulator files" in required,
            "reviewed requirements lost the selected assessment or its source link")
    require("#L214-L273" not in required and "#L364-L388" not in required
            and "#L364-L388" in optional, "requirements misclassified optional or unrelated work")
    cli("course", "add", "SEF1", *destination)
    notes = learner / "notes/SEF/SEF1"
    (notes / "resources.md").write_bytes(b"personal notes")
    (notes / "reading-plan.md").write_bytes((fixture / "SEF1.md").read_bytes())
    cli("study", "select", "SEF1", "1", "1", *destination, "--revision", "new")
    cli("evidence", "init", *destination, "--course", "SEF1", "--assessment", "SEF1-AS3")
    attempt, = (learner / "evidence/SEF/SEF1/SEF1-AS3").glob("*.json")
    before = snapshot(learner)
    cli("evidence", "check", *destination, "--path", str(attempt))
    cli("evidence", "init", *destination, "--course", "SEF1", "--assessment", "SEF1-AS4",
        "--lock", str(workspace / name), expected=1)
    cli("course", "add", "SEF2", *destination, "--lock", str(workspace / name), expected=1)
    require(snapshot(learner) == before, "conflicting lock modified November data")
    return before


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[1]
    python = sys.executable
    environment = {**os.environ, "PYTHONPATH": str(workspace)}
    lock = workspace / "oee-curriculum.lock.json"
    require(lock.is_file(), "reviewed official release lock is missing")
    pin = runpy.run_path(str(workspace / "scripts/run-pinned-toolkit.py"))["selection"]()

    with tempfile.TemporaryDirectory(prefix="oee-ws-official-") as folder:
        root = Path(folder)
        # Direct default-store lookup into the disposable test root on each OS.
        environment.update(HOME=str(root), USERPROFILE=str(root),
                           LOCALAPPDATA=str(root), XDG_CACHE_HOME=str(root))
        cache = root / "Library/Caches" if sys.platform == "darwin" else root
        store = cache / "oee/curriculum-releases"
        store.mkdir(parents=True)
        learner = root / "learner"
        learner.mkdir()

        verified = execute([
            python, "-I", str(workspace / "scripts/install-official-curriculum.py"),
            "--artifacts", str(args.artifacts.resolve(strict=True)),
            "--lock", str(lock), "--store", str(store),
        ], cwd=workspace, env=environment)
        require("signature" in verified and MANIFEST_SHA256 in verified,
                "official signature or release installation not confirmed")

        shared = ["--lock", str(lock), "--store", str(store)]

        def cli(*args: str, expected: int = 0) -> str:
            return execute([python, "-m", "oee_workspace", *args],
                           cwd=workspace, env=environment, expected=expected)

        doctor = cli("doctor", *shared, "--dest", str(learner))
        require(f"SEF1 @ {RELEASE}" in doctor, "doctor did not inspect official release")

        one = execute([python, "-I", str(workspace / "scripts/run-pinned-toolkit.py"), "export", "SEF1",
                       *shared, "--output", "-"], cwd=workspace, env=environment)
        two = execute([python, "-I", str(workspace / "scripts/run-pinned-toolkit.py"), "export", "SEF1",
                       *shared, "--output", "-"], cwd=workspace, env=environment)
        require(one == two, "official Toolkit v2 export changed between runs")
        payload = json.loads(one)
        require(payload["exportVersion"] == 2 and
                payload["source"]["releaseId"] == RELEASE and
                payload["source"]["manifestSha256"] == MANIFEST_SHA256 and
                payload["course"]["code"] == "SEF1",
                "actual release export identity mismatch")

        # A malicious cwd/PYTHONPATH package must never execute.
        shadow = root / "oee_toolkit"
        shadow.mkdir()
        (shadow / "__init__.py").write_text("raise RuntimeError('shadow imported')", encoding="utf-8")
        shadow_env = {**environment, "PYTHONPATH": str(root)}
        shadow_export = execute([python, "-I", str(workspace / "scripts/run-pinned-toolkit.py"),
                                 "export", "SEF1", *shared, "--output", "-"],
                                cwd=root, env=shadow_env)
        require(shadow_export == one, "shadowed Toolkit execution")
        context_one = cli("assessment-context", "SEF1", *shared)
        context_two = cli("assessment-context", "SEF1", *shared)
        require(context_one == context_two, "context changed between reads")
        context = json.loads(context_one)
        require(cli("assessment-context", "SEF1", "--lock", str(lock)) == context_one,
                "default Toolkit store disagrees with explicit store")
        relative_store = "~/" + store.relative_to(root).as_posix()
        require(cli("assessment-context", "SEF1", "--lock", str(lock), "--store", relative_store) == context_one,
                "home-relative Toolkit store disagrees with explicit store")
        require(context["applicability"] == "manual-resolution-required"
                and context["reviewedRanges"] == [], "unreviewed December ranges")
        ids = [item["id"] for item in payload["assessments"] if item["required"]]
        require(ids == ["SEF1-AS1", "SEF1-AS2", "SEF1-AS4"]
                and [item["id"] for item in payload["outcomes"]] ==
                [f"SEF1-O{i}" for i in range(1, 9)]
                and payload["coverage"]["SEF1-O8"] == ["SEF1-AS4"],
                "December SEF1 requirements changed")
        manual = json.loads(cli("assessment-context", "SEF10", *shared))
        require(manual["applicability"] == "manual-resolution-required" and
                not manual["reviewedRanges"], "unindexed course misclassified")
        destination = [*shared, "--dest", str(learner)]
        for entry in context["assessments"]:
            requirements = cli("evidence", "requirements", *destination,
                               "--course", "SEF1", "--assessment", entry["assessmentId"])
            require("Review the full original course and linked briefs" in requirements
                    and all(doc["markdown"].rstrip("\n") in requirements
                            for doc in context["documents"] if doc["path"] in entry["sourcePaths"]),
                    "December requirements omitted the warning or original documents")
        manual_requirements = cli("evidence", "requirements", *destination, "--course", "SEF10",
                                  "--assessment", manual["assessments"][0]["assessmentId"])
        require("Review the full original course and linked briefs" in manual_requirements,
                "manual interpretation notice missing")
        require(all(doc["markdown"].rstrip("\n") in manual_requirements
                    for doc in manual["documents"]
                    if doc["path"] in manual["assessments"][0]["sourcePaths"]),
                "manual requirements omitted an original document")

        cli("course", "add", "SEF1", *shared, "--dest", str(learner))
        note = learner / "notes/SEF/SEF1/resources.md"
        require(note.is_file(), "SEF1 notes file missing")
        guide = learner / "notes/SEF/SEF1/reading-plan.md"
        require(not guide.exists(), "unapproved December reading plan attached")
        execute([python, str(workspace / "scripts/check-resources.py"),
                 *shared], cwd=workspace, env=environment)
        execute([python, str(workspace / "scripts/render-resource-guides.py"),
                 *shared, "--check"], cwd=workspace, env=environment)
        guide.write_bytes(b"personal reading plan")
        guide_bytes = guide.read_bytes()
        note.write_text("learner work must survive", encoding="utf-8")
        cli("course", "add", "SEF1", *shared, "--dest", str(learner), expected=1)
        require(note.read_text(encoding="utf-8") == "learner work must survive",
                "duplicate course command overwrote learner work")
        require(guide.read_bytes() == guide_bytes,
                "duplicate course command overwrote reading plan")
        cli("course", "add", "SEF10", *shared, "--dest", str(learner))
        require((learner / "projects/SEF10/BRIEF.md").exists(),
                "SEF10 project scaffold absent")

        outcome = next(item["outcomeIds"][0] for item in payload["assessments"]
                       if item["id"] == "SEF1-AS1")
        cli("evidence", "init", *destination, "--course", "SEF1",
            "--assessment", "SEF1-AS1", "--outcome", outcome)
        attempts = list((learner / "evidence/SEF/SEF1/SEF1-AS1").glob("*.json"))
        require(len(attempts) == 1, "unexpected official evidence attempt count")
        attempt = json.loads(attempts[0].read_text(encoding="utf-8"))
        require(attempt["schemaVersion"] == 2 and
                attempt["course"]["manifestSha256"] == MANIFEST_SHA256 and
                attempt["outcomeIds"] == [outcome] and attempt["evaluation"] is None,
                "record inferred a grade or lost pin or outcome scope")
        edit = [*destination, "--path", str(attempts[0])]
        opened = cli("evidence", "show", *edit)
        before_revision = hashlib.sha256(attempts[0].read_bytes()).hexdigest()
        require(f"Revision: {before_revision}" in opened and "Evaluation: unevaluated" in opened,
                "attempt view lost its revision or evaluation state")
        note_reference = note.relative_to(learner).as_posix()
        saved = cli("evidence", "update", *edit, "--revision", before_revision,
                    "--artifact", note_reference, "--check-summary", "Measured expected output")
        require(note_reference in saved and "Evaluation: unevaluated" in saved,
                "evidence or observation incorrectly implied evaluation")
        saved_bytes = attempts[0].read_bytes()
        cli("evidence", "update", *edit, "--revision", before_revision, "--note", "Stale", expected=1)
        require(attempts[0].read_bytes() == saved_bytes, "stale update replaced the attempt")
        reported = cli("evidence", "update", *edit, "--revision", hashlib.sha256(saved_bytes).hexdigest(),
                       "--decision", "met", "--evaluator-kind", "self", "--reviewer", "Learner",
                       "--criteria-summary", "Observed the stated circuit behavior",
                       "--limitations", "One outcome only")
        require("Evaluation: reported-met" in reported and "One outcome only" in reported,
                "explicitly reported evaluation lost its status or limitation")
        cli("evidence", "check", *edit)
        status = cli("status", *shared, "--course", "SEF1", "--dest", str(learner))
        require("Completion: not determined" in status,
                "Workspace must not infer course completion")
        cli("evidence", "init", *destination, "--course", "SEF1", "--assessment", "SEF1-AS2")
        export_args = [*destination, "--attempt", attempt["attemptId"], "--output", "selected-attempts.json"]
        notice = cli("export", *export_args)
        exported = json.loads((learner / "selected-attempts.json").read_text())
        require(exported["exportVersion"] == 2 and len(exported["records"]) == 1
                and exported["artifactBytesIncluded"] is False
                and exported["records"][0]["attempt"] == json.loads(attempts[0].read_bytes())
                and "private data" in notice, "selected export lost evidence, provenance or privacy notice")
        bytes_before_collision = (learner / "selected-attempts.json").read_bytes()
        cli("export", *export_args, expected=1)
        require((learner / "selected-attempts.json").read_bytes() == bytes_before_collision,
                "selected export overwrote existing work")

        before = snapshot(learner)
        wrong = root / "wrong-lock.json"
        wrong.write_text(json.dumps({
            "formatVersion": 1, "releaseId": RELEASE,
            "manifestSha256": "f" * 64,
        }), encoding="utf-8")
        cli("doctor", "--lock", str(wrong), "--store", str(store),
            "--dest", str(learner), expected=3)
        cli("course", "add", "SEF2", "--lock", str(wrong),
            "--store", str(store), "--dest", str(learner), expected=3)
        require(not (learner / "notes/SEF/SEF2").exists(),
                "invalid lock generated learner files")

        require(snapshot(learner) == before, "invalid digest changed learner work")

        # Exercise the selected-root default against the repository cwd.
        (learner / "oee-curriculum.lock.json").write_bytes(lock.read_bytes())
        root_doctor = cli("doctor", "--dest", str(learner), "--store", str(store))
        require(RELEASE in root_doctor, "selected root lock not resolved")
        cli("course", "add", "SEF2", "--dest", str(learner),
            "--lock", str(wrong), "--store", str(store), expected=1)
        require(not (learner / "notes/SEF/SEF2").exists(),
                "conflicting override created notes")
        before = sorted(learner.rglob("*"))
        cli("course", "add", "SEF1", "--dest", str(learner),
            "--store", str(store), "--preview", "--labs")
        require(sorted(learner.rglob("*")) == before, "preview wrote files")
        navigation_digest = verify_study(cli, learner, store)

        before = snapshot(learner)
        cli("evidence", "init", *destination, "--course", "SEF1",
            "--assessment", "SEF1-AS3", expected=1)
        require(snapshot(learner) == before, "rejected AS3 modified learner work")
        cli("evidence", "init", *destination, "--course", "SEF1",
            "--assessment", "SEF1-AS4", "--outcome", "SEF1-O8")
        attempt4, = (learner / "evidence/SEF/SEF1/SEF1-AS4").glob("*.json")
        cli("evidence", "check", *destination, "--path", str(attempt4))
        record = json.loads(attempt4.read_bytes())
        require(record["outcomeIds"] == ["SEF1-O8"], "AS4 attempt lost historical outcome")
        cli("export", *destination, "--attempt", record["attemptId"], "--output", "as4.json")
        require(json.loads((learner / "as4.json").read_bytes())["records"][0]["attempt"] == record,
                "AS4 export changed the attempt")
        inventory = json.loads(execute([
            python, "-I", str(workspace / "scripts/verify-release-inventory.py"),
            "--artifacts", str(args.artifacts.resolve(strict=True)),
            "--previous", str(args.previous.resolve(strict=True)), "--store", str(store),
        ], cwd=workspace, env=environment))
        before = snapshot(learner)
        history = verify_previous(cli, workspace, root, store)
        cli("status", *destination, "--course", "SEF1")
        require(snapshot(learner) == before, "November checks changed December data")
        require(snapshot(root / "previous") == history, "unrelated checks changed November data")
        report = {
            "inventory": inventory,
            "officialRelease": True,
            "disposableFixture": False,
            "outcome": "passed",
            "releaseId": RELEASE,
            "manifestSha256": MANIFEST_SHA256,
            "publicKeyFingerprint": pin["stewardKeySha256"],
            "toolkit": "oee-toolkit " + pin["toolVersion"],
            "toolkitExportSha256": hashlib.sha256(one.encode("utf-8")).hexdigest(),
            "assessmentContextSha256": context["contextSha256"],
            "manualContextSha256": manual["contextSha256"],
            "workspaceNavigationSha256": navigation_digest,
            "checks": [
                "published-asset-byte-verification",
                "wrong-key-and-altered-archive-rejection",
                "all-course-exports-navigation-context-and-prerequisites",
                "november-as3-preservation-and-december-as4-o8-export",
                "approved-steward-public-key-fingerprint",
                "official-ed25519-attestation-and-offline-install",
                "real-signed-v2-export-determinism",
                "isolated-toolkit-shadow-rejection",
                "verified-context-v1-indexed-and-manual",
                "human-readable-requirements-and-revision-checked-evidence",
                "default-and-home-relative-store-resolution",
                "published-sef1-conditional-assessment-semantics",
                "workspace-doctor-course-generation-no-clobber",
                "evidence-v2-init-check-status-export",
                "corrupt-lock-refused-before-learner-writes",
                "historical-guide-match-and-personal-plan-preservation",
                "verified-study-catalog-resume-activity-and-note-link",
            ],
            "learnerGradeInferred": False,
            "privateKeyAvailable": False,
        }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n",
                           encoding="utf-8", newline="\n")
    print("Official OEE 2026.12.1 Workspace platform smoke: passed")
    print("Verified both signed releases in a temporary store with synthetic learner data.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
