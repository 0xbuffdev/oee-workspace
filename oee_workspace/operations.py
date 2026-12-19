"""Shared offline local application operations for trusted presentation callers.

All learner operations select an explicit existing root. The existing Toolkit
consumer, evidence validator and local no-clobber publisher remain authoritative.
No argument parsing, console output, HTTP, or new runtime dependencies here.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
from urllib.parse import quote
from uuid import uuid4

from .evidence import (
    COURSE, HASH, MAX_RECORD_BYTES, EvidenceIssue, EvidenceService, artifact_digest,
    incomplete, invalid, load_reader, load_record_snapshot, record_shape,
    relative_artifact, resolve_lock, review_state, safe_file, uuid4 as require_uuid,
)
from .local import (
    PublicationConflict, PublicationError, exists, inspect_destination, publish_file_new,
    replace_file_at_revision, workspace_root,
)

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
# Resource maps activate course by course after independent review
# (issue #18 covers SEF1 first); mapping for the other courses continues.
MAPS = ROOT / "resources" / "mappings"
EXPORT_PRIVACY_NOTICE = "Review user-authored text for private data before sharing."


def source(service: EvidenceService, code: str) -> dict:
    if not isinstance(code, str) or not COURSE.fullmatch(code):
        invalid(f"unsupported canonical course code: {code}", "WSC001")
    return service.source(code)


def canonical_source(code: str, origin_commit: str) -> str:
    program = COURSE.fullmatch(code).group(1)
    return ("https://github.com/0xbuffdev/open-engineering-education/blob/"
            f"{origin_commit}/curriculum/{program}/{code}.md")


def learner_root(dest: Path) -> Path:
    try:
        return workspace_root(dest)
    except PublicationError as exc:
        invalid(str(exc), "WSC004")


def render(template: Path, values: dict[str, str]) -> str:
    if template.is_symlink() or not template.is_file():
        invalid(f"missing or symlinked generator template: {template}", "WSC004")
    contents = template.read_text(encoding="utf-8")
    for key, value in values.items():
        contents = contents.replace(f"<{key}>", value)
    return contents


def _check_resources(args: list[str]) -> str:
    script = "check-resources.py"
    result = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / script), *args],
        capture_output=True, text=True, timeout=120, check=False,
    )
    if result.returncode:
        if result.returncode == 3:
            incomplete(f"{script} cannot resolve the selected source: "
                       + result.stderr.strip()[:350], "WSC003")
        invalid(f"{script} rejected source/map: {result.stderr.strip()[:350]}", "WSC005")
    return result.stdout


def reviewed_resource_map(code: str, checked: dict, lock: Path,
                          store: Path | None) -> tuple[dict | None, str]:
    """Resolve the release-bound optional resource map with the v3 validator."""
    path = MAPS / COURSE.fullmatch(code).group(1) / f"{code}.json"
    if path.is_symlink():
        invalid("symlinked resource mapping cannot be published", "WSC005")
    if not path.exists():
        return None, "This course has no reading plan yet. You can still study and save your work."
    if not path.is_file():
        invalid("resource map is not a file", "WSC005")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        invalid("resource map could not be read as JSON", "WSC005")
    if (type(data) is not dict or data.get("schemaVersion") != 3 or
            type(data.get("curriculum")) is not dict or
            data["curriculum"].get("specification") != "v0.2.0"):
        invalid("only the current OEE v0.2.0 resource-map v3 is supported", "WSC005")
    canon = data["curriculum"]
    if canon.get("course") != code:
        invalid("resource map is attached to a different course", "WSC005")
    if data.get("status") not in ("draft", "reviewed"):
        invalid("unsupported resource map review status", "WSC005")
    if data["status"] == "draft":
        return None, "The reading plan is not reviewed yet. You can still use the course text."
    ident = checked["source"]
    if (canon.get("releaseId") != ident["releaseId"] or
            canon.get("manifestSha256") != ident["manifestSha256"] or
            canon.get("courseSha256") != ident["courseSha256"]):
        return None, "The reading plan is for a different course version. Use the course text for this version."

    _check_resources(
        ["--lock", str(lock), "--course", code] +
        (["--store", str(store)] if store is not None else []))
    return data, "Reviewed optional resources match this curriculum release."


def guide_renderer():
    name = "oee_workspace_current_guide_renderer"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "scripts" / "render-resource-guides.py"
    )
    if spec is None or spec.loader is None:
        invalid("canonical guide renderer is unavailable", "WSC005")
    renderer = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(renderer)
    except OSError:
        invalid("canonical guide renderer could not be read", "WSC005")
    return renderer


def study_guide(code: str, checked: dict, lock: Path, store: Path | None) -> tuple[str | None, str]:
    data, notice = reviewed_resource_map(code, checked, lock, store)
    if data is None:
        return None, notice
    renderer = guide_renderer()
    try:
        guide = renderer.render(data, renderer.load_catalog(), checked["source"])
    except (KeyError, ValueError, UnicodeError, OSError) as exc:
        invalid("canonical guide renderer rejected the validated map: "
                + str(exc)[:350], "WSC005")
    if not isinstance(guide, str) or not guide.startswith(f"# {code}"):
        invalid("renderer did not produce the expected canonical guide", "WSC005")
    return guide, "Reviewed, pinned optional study guide generated."


def topic_resources(code: str, identity: dict, module: int, lesson: int, *,
                    lock: Path, store: Path | None) -> dict:
    """Project reviewed recommendations for a lesson and its whole module."""
    mapping, notice = reviewed_resource_map(code, {"source": identity}, lock, store)
    view = {"notice": notice, "resources": []}
    if mapping is None:
        return view
    section = next((row for row in mapping["modules"] if row["number"] == module), None)
    if section is None:
        return {**view, "notice": "This module has no suggested reading yet. You can continue with the course text."}
    renderer = guide_renderer()
    try:
        view["resources"] = renderer.readings(section, renderer.load_catalog(), lesson)
    except (KeyError, ValueError, UnicodeError, OSError) as exc:
        invalid("canonical resource catalogue could not be read: " + str(exc)[:350], "WSC005")
    rows = view["resources"]
    if not rows:
        notice = "Use the course text for this topic. You need no extra reading to continue."
    elif rows[0]["cue"] != "Start here":
        notice = renderer.SUPPLEMENT
    else:
        notice = "You can start with the free reading on the topic page."
    return {**view, "notice": notice, "coverage": section["coverage"], "gap": section.get("gap")}


def reading_preview_path(code: str, release: str) -> Path | None:
    """Look only in application data. A study folder cannot supply a proposal."""
    if not re.fullmatch(r"SEF(?:[1-9]|1[01])", code) or not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]+", release):
        return None
    path = ROOT / "resources" / "editorial" / f"{code}-{release}-DRAFT.json"
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        return None
    return path


def course_readings(root: Path, code: str, identity: dict, *, preview: bool,
                    lock: Path, store: Path | None) -> dict:
    """Project one validated map per request. Never attach a preview to study state."""
    if preview:
        path = reading_preview_path(code, identity["releaseId"])
        if path is None:
            return {}
        mapping = check_resource_map(root, path, lock=lock, store=store)["mapping"]
        if mapping["status"] != "draft":
            invalid("preview requires a draft", "WSC005")
    else:
        mapping, _ = reviewed_resource_map(code, {"source": identity}, lock, store)
        if mapping is None:
            return {}
    canon = mapping["curriculum"]
    if canon["course"] != code or any(canon[k] != identity[k] for k in (
            "releaseId", "manifestSha256", "courseSha256")):
        invalid("readings belong to a different course version", "WSC005")
    renderer = guide_renderer()
    try:
        catalog = renderer.load_catalog()
        return {module["number"]: {
            "coverage": module["coverage"], "gap": module.get("gap"),
            "rows": renderer.readings(module, catalog),
        } for module in mapping["modules"]}
    except (KeyError, ValueError, UnicodeError, OSError) as exc:
        invalid("could not read the resource catalogue: " + str(exc)[:350], "WSC005")


def read_course(root: Path, code: str, *, lock: Path | None = None,
                store: Path | None = None) -> dict:
    """Read verified course data without requiring an optional resource map."""
    return source(EvidenceService(learner_root(root), lock, store), code)


def read_course_resources(root: Path, code: str, *, lock: Path | None = None,
                          store: Path | None = None) -> dict:
    """Return verified course data and the optional release-keyed guide."""
    service = EvidenceService(learner_root(root), lock, store)
    checked = source(service, code)
    guide, notice = study_guide(code, checked, service.lock, service.store)
    return {"course": checked, "guide": guide, "notice": notice}


def plan_course(root: Path, code: str, *, lock: Path | None = None,
                store: Path | None = None, labs: bool = False,
                exercises: bool = False) -> dict:
    """Read-only preflight; returned plan is for trusted in-process callers."""
    root = learner_root(root)
    # Freeze explicit selection paths, not the terminal's future cwd.
    lock = Path(lock).expanduser().absolute() if lock is not None else None
    store = Path(store).expanduser().absolute() if store is not None else None
    local_lock_present = exists(root / "oee-curriculum.lock.json")
    view = read_course_resources(root, code, lock=lock, store=store)
    checked = view['course']
    program = COURSE.fullmatch(code).group(1)
    url = canonical_source(code, checked["source"]["originCommit"])
    course_type = checked["courseType"]
    if course_type not in ("course", "project"):
        invalid("OEE source has unsupported course type", "WSC005")
    guide, notice = view['guide'], view['notice']
    values = {"course": code, "course_link": url}
    notes = Path("notes") / program / code
    material = {"resources.md": notes / "resources.md"}
    if labs:
        material["lab-README.md"] = Path("labs") / program / code / "README.md"
    if exercises:
        material["exercises-README.md"] = Path("exercises") / program / code / "README.md"
    planned = {
        rel: render(TEMPLATES / "course-workspace" / template, values)
        for template, rel in material.items()
    }
    if guide is not None:
        planned[notes / "reading-plan.md"] = guide
    if course_type == "project":
        planned[Path("projects") / code / "BRIEF.md"] = (
            f"# {code} project workspace\n\n"
            f"**Canonical OEE course:** [{code}]({url})\n\n"
            f"**OEE release:** {checked['source']['releaseId']} "
            f"(manifest: {checked['source']['manifestSha256']})\n\n"
            "Follow the published outcomes and required assessments. "
            "Create supporting files as needed; these folders establish no "
            "additional requirements or learner achievement.\n"
        )

    entries = tuple(
        (rel, content.encode("utf-8"), exists(inspect_destination(root, rel)))
        for rel, content in planned.items()
    )
    return {"root": root, "source": checked["source"], "code": code,
            "lock": lock, "store": store, "localLockPresent": local_lock_present,
            "labs": labs, "exercises": exercises,
            "url": url, "notice": notice, "entries": entries}


def publish_course_plan(plan: dict) -> list[Path]:
    """Publish a fresh trusted local plan, never an externally supplied plan.

    The root and content come from plan_course; callers must not construct or
    modify plans from untrusted presentation input. Revalidate the current
    selected source and all preview dispositions before the first write.
    Each individual write also rechecks paths.
    """
    root = plan["root"]
    current = plan_course(root, plan["code"], lock=plan["lock"],
                          store=plan["store"], labs=plan["labs"],
                          exercises=plan["exercises"])
    if plan["localLockPresent"] and not current["localLockPresent"]:
        incomplete("workspace curriculum lock removed since preview; preview again",
                   "WSE003")
    if (current["root"] != root or current["source"] != plan["source"] or
            current["localLockPresent"] != plan["localLockPresent"]):
        invalid("selected workspace or curriculum changed since preview; preview again",
                "WSE005")
    if (current["entries"] != plan["entries"] or current["url"] != plan["url"] or
            current["notice"] != plan["notice"]):
        invalid("course setup changed since preview; no files written; preview again",
                "WSC004")
    missing = [(rel, data) for rel, data, preserved in current["entries"] if not preserved]
    if not missing:
        raise EvidenceIssue("WSC011", "conflict",
                            "requested files already exist; no files replaced")
    created = []
    for rel, data in missing:
        try:
            publish_file_new(root, rel, data)
        except PublicationError as exc:
            invalid("course setup stopped; existing and completed files preserved; "
                    "preview and retry to create remaining files: " + str(exc), "WSC004")
        created.append(rel)
    return created


def create_note(root: Path, path: Path, *, preview: bool = False, text: str = "") -> Path:
    """Create or preview a new Markdown file without requiring a release."""
    root = learner_root(root)
    # Note-taking is independent of curriculum installation.
    rel = path
    if rel.suffix != ".md":
        invalid("note path must end in .md", "WSC004")
    target = inspect_destination(root, rel)
    if exists(target):
        raise EvidenceIssue("WSC011", "conflict", "note already exists; not replaced")
    if not preview:
        publish_file_new(root, rel, text.encode("utf-8"))
    return rel


def check_resource_map(root: Path, path: Path, *, lock: Path | None = None,
                       store: Path | None = None) -> dict:
    """Validate a map against the selected root's verified source."""
    reader = load_reader()
    findings = reader.Check()
    catalog = reader.validate_catalog(findings)
    if path.is_symlink() or not path.is_file():
        invalid(f"resource map must be an existing regular file: {path}", "WSC005")
    try:
        if path.stat().st_size > 2_000_000:
            invalid("resource map is too large", "WSC005")
        mapping = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError):
        invalid("resource map is not UTF-8 JSON", "WSC005")
    if not reader.validate_map_shape(mapping, catalog, findings, str(path)):
        invalid("resource mapping failed structural checks: "
                + "; ".join(findings.errors[:3]), "WSC005")
    if findings.errors:
        invalid("; ".join(findings.errors[:3]), "WSC005")
    try:
        reader.check_pinned_map(mapping, resolve_lock(learner_root(root), lock), store)
    except reader.PinnedSourceError as exc:
        if exc.category in ("source_missing", "store_missing",
                            "lock_digest_not_found", "unsupported_format"):
            incomplete("pinned source unavailable (" + exc.category
                       + "): " + str(exc), "WSC003")
        invalid("pinned source validation rejected: " + exc.category, "WSC005")
    except reader.load_consumer().ContractError as exc:
        if exc.category in ("missing_input", "unsupported_format"):
            incomplete("pinned export unavailable: " + exc.code, "WSC003")
        invalid("invalid resource mapping reference: " + exc.code, "WSC005")
    return {"mapping": mapping, "warningCount": len(findings.warnings)}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def create_attempt(root: Path, course: str, assessment_id: str, *,
                   outcome_ids: Sequence[str] | None = None,
                   assistance_declaration: dict | None = None,
                   lock: Path | None = None, store: Path | None = None) -> dict:
    """Create a new source-bound unevaluated attempt; never edit a prior one."""
    root = learner_root(root)
    service = EvidenceService(root, lock, store)
    checked = source(service, course)
    assessment = checked["assessments"].get(assessment_id)
    if assessment is None or not assessment["required"]:
        invalid("assessment is not a required summative assessment in this OEE course",
                "WSC005")
    code = course
    program = COURSE.fullmatch(code).group(1)
    ident = str(uuid4())
    if any(path.stem == ident for path in service.paths()):
        invalid("generated attempt UUID collides with an existing learner attempt",
                "WSC004")
    payload = {
        "schemaVersion": 2,
        "attemptId": ident,
        "recordedAt": utc_now(),
        "course": {
            "repository": checked["source"]["repository"],
            "releaseId": checked["source"]["releaseId"],
            "manifestSha256": checked["source"]["manifestSha256"],
            "courseSha256": checked["source"]["courseSha256"],
            "specification": checked["source"]["specification"],
            "path": checked["source"]["coursePath"], "code": code,
        },
        "assessmentId": assessment_id,
        "outcomeIds": list(assessment["outcomeIds"] if outcome_ids is None else outcome_ids),
        "artifacts": [], "observations": [], "evaluation": None,
    }
    if assistance_declaration is not None:
        payload["assistanceDeclaration"] = dict(assistance_declaration)
    record_shape(payload)
    relative = (Path("evidence") / program / code / assessment_id /
                f"{ident}.json")
    service.validate_source(payload, relative, check_duplicates=False)
    try:
        publish_file_new(root, relative,
                         (json.dumps(payload, sort_keys=True, indent=2)
                          + "\n").encode("utf-8"))
    except PublicationError as exc:
        invalid(str(exc), "WSC004")
    return {"path": relative, "course": code,
            "releaseId": checked["source"]["releaseId"], "assessmentId": assessment_id}


@dataclass(frozen=True)
class ReportedEvaluation:
    """Evaluation details explicitly supplied by the learner or a reviewer."""

    decision: str
    evaluator_kind: str
    reviewer_label: str
    criteria_summary: str
    limitations: str
    reviewed_at: str | None = None

    def record(self) -> dict:
        return {"decision": self.decision, "evaluatorKind": self.evaluator_kind,
                "reviewerLabel": self.reviewer_label, "criteriaSummary": self.criteria_summary,
                "limitations": self.limitations,
                "reviewedAt": utc_now() if self.reviewed_at is None else self.reviewed_at}


def attempt_view(record: dict, relative: Path, raw: bytes, assessment: dict) -> dict:
    decision = record["evaluation"]["decision"] if record["evaluation"] else None
    return {
        "path": relative, "revision": sha256(raw).hexdigest(),
        "attemptId": record["attemptId"], "recordedAt": record["recordedAt"],
        "source": record["course"], "assessmentId": record["assessmentId"],
        "outcomeIds": record["outcomeIds"], "assessmentOutcomeIds": assessment["outcomeIds"],
        "artifacts": record["artifacts"], "observations": record["observations"],
        "assistance": record.get("assistance"),
        "assistanceDeclaration": record.get("assistanceDeclaration"),
        "evaluation": record["evaluation"],
        "review": review_state(record),
        "evaluationState": f"reported-{decision}" if decision else "unevaluated",
    }


def read_attempt(root: Path, path: Path, *, lock: Path | None = None,
                 store: Path | None = None) -> dict:
    """Open a verified attempt for display or an explicit revision-checked edit."""
    service = EvidenceService(learner_root(root), lock, store)
    record, relative, raw = load_record_snapshot(service.workspace, path)
    assessment = service.validate_source(record, relative)
    service.validate_artifacts(record)
    return attempt_view(record, relative, raw, assessment)


def update_attempt(root: Path, path: Path, *, expected_revision: str,
                   artifact_paths: Sequence[str] = (),
                   observations: Sequence[tuple[str, str]] = (),
                   outcome_ids: Sequence[str] | None = None,
                   evaluation: ReportedEvaluation | None = None,
                   clear_evaluation: bool = False,
                   assistance_declaration: dict | None = None,
                   clear_assistance_declaration: bool = False,
                   lock: Path | None = None, store: Path | None = None) -> dict:
    """Apply an explicit edit to a single verified learner-owned attempt."""
    if type(expected_revision) is not str or not HASH.fullmatch(expected_revision):
        invalid("provide the revision shown when opening the attempt", "WSC011")
    if evaluation is not None and clear_evaluation:
        invalid("choose either a reported evaluation or clearing the evaluation", "WSC011")
    if assistance_declaration is not None and clear_assistance_declaration:
        invalid("choose either an assistance declaration or clearing the declaration", "WSC011")
    if not (artifact_paths or observations or outcome_ids is not None or evaluation
            or clear_evaluation or assistance_declaration is not None
            or clear_assistance_declaration):
        invalid("provide at least one attempt edit", "WSC011")

    service = EvidenceService(learner_root(root), lock, store)
    record, relative, previous = load_record_snapshot(service.workspace, path)
    if sha256(previous).hexdigest() != expected_revision:
        raise EvidenceIssue("WSC011", "conflict", "attempt changed; reopen it before saving")

    prior_scope = record["outcomeIds"]
    if outcome_ids is not None:
        record["outcomeIds"] = list(outcome_ids)
    if evaluation is not None:
        record["evaluation"] = evaluation.record()
    elif clear_evaluation:
        record["evaluation"] = None
    if assistance_declaration is not None:
        record["assistanceDeclaration"] = dict(assistance_declaration)
    elif clear_assistance_declaration:
        record.pop("assistanceDeclaration", None)

    record["observations"].extend({"kind": kind, "summary": summary}
                                  for kind, summary in observations)
    existing = {item["value"] for item in record["artifacts"] if item["kind"] == "relative-path"}
    for value in artifact_paths:
        artifact = relative_artifact(value)
        if artifact == relative:
            invalid("an attempt cannot reference itself as a work file", "WSE004")
        if value not in existing:
            filename, _ = safe_file(service.workspace, artifact)
            record["artifacts"].append({"kind": "relative-path", "value": value,
                                        "sha256": artifact_digest(filename)})
            existing.add(value)

    record_shape(record)
    if (record["evaluation"] is not None and evaluation is None
            and set(record["outcomeIds"]) != set(prior_scope)):
        invalid("report or clear the evaluation when changing its outcome scope", "WSC011")
    assessment = service.validate_source(record, relative)
    service.validate_artifacts(record)
    updated = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode("utf-8")
    if len(updated) > MAX_RECORD_BYTES:
        invalid("evidence record exceeds local size limit")
    try:
        replace_file_at_revision(service.workspace, relative, previous, updated)
    except PublicationConflict as exc:
        raise EvidenceIssue("WSC011", "conflict", str(exc)) from exc
    return attempt_view(record, relative, updated, assessment)


def check_attempt(root: Path, path: Path, *, lock: Path | None = None,
                  store: Path | None = None) -> dict:
    """Return the existing structured evidence diagnostic, including failures."""
    return EvidenceService(learner_root(root), lock, store).check(path)


def evidence_status(root: Path, course: str | None = None, *,
                    lock: Path | None = None, store: Path | None = None) -> dict:
    """Return the existing evidence projection without inferring achievement."""
    return EvidenceService(learner_root(root), lock, store).status(course)


def progress_summary(root: Path, *, lock: Path | None = None,
                     store: Path | None = None) -> dict:
    """Summarize learner-owned study activity and reported decisions.

    A reading aid for the learner, built from study state and valid evidence
    records only. It never grades work or determines completion.
    """
    # Imported here because study.py imports this module at load time.
    from .study import StudyWorkspace

    root = learner_root(root)
    study = StudyWorkspace(root, lock, store)
    state = study.resume(include_resource_notice=False)["state"]
    courses = study.courses()
    marked: dict[str, int] = {}
    for entry in state.get("activity") or []:
        if isinstance(entry, dict) and isinstance(entry.get("course"), str):
            marked[entry["course"]] = marked.get(entry["course"], 0) + 1
    evidence_by_course: dict[str, tuple[int, int]] = {}
    for row in EvidenceService(root, lock, store).status().get("courses", []):
        attempts = sum(item["attempts"] for item in row["assessments"])
        decisions = sum(1 for item in row["assessments"] if item["decisionRecorded"])
        evidence_by_course[row["course"]] = (attempts, decisions)
    selection = state.get("selection") if isinstance(state.get("selection"), dict) else None
    codes = set(marked) | set(evidence_by_course)
    if selection and isinstance(selection.get("course"), str):
        codes.add(selection["course"])
    rows = []
    for code in sorted(codes):
        outline = courses.get(code) if isinstance(courses, dict) else None
        if not isinstance(outline, dict):
            outline = {}
        total = sum(len(module.get("lessons", []))
                    for module in outline.get("modules", [])
                    if isinstance(module, dict))
        attempts, decisions = evidence_by_course.get(code, (0, 0))
        rows.append({"course": code, "title": outline.get("title") or code,
                     "topicsTotal": total, "topicsMarked": marked.get(code, 0),
                     "attempts": attempts, "decisionsRecorded": decisions})
    current = None
    if selection and isinstance(courses, dict):
        outline = courses.get(selection.get("course")) or {}
        for module in outline.get("modules", []) if isinstance(outline, dict) else []:
            if not isinstance(module, dict) or module.get("number") != selection.get("module"):
                continue
            for lesson in module.get("lessons", []):
                if isinstance(lesson, dict) and lesson.get("ordinal") == selection.get("lesson"):
                    current = {"course": selection["course"],
                               "module": selection["module"], "lesson": selection["lesson"],
                               "title": lesson.get("title") or ""}
    return {
        "releaseId": (state.get("source") or {}).get("releaseId"),
        "currentTopic": current,
        "courses": rows,
        "totalTopicsMarked": sum(row["topicsMarked"] for row in rows),
        "totalAttempts": sum(row["attempts"] for row in rows),
        "totalDecisionsRecorded": sum(row["decisionsRecorded"] for row in rows),
    }


def find_attempt(attempt: str, candidates: Sequence[Path]) -> Path:
    """Resolve an exact UUID only among canonical evidence records."""
    require_uuid(attempt)
    matches = [path for path in candidates if path.stem == attempt]
    if not matches:
        incomplete(f"selected attempt {attempt} does not exist", "WSC003")
    if len(matches) > 1:
        invalid(f"duplicate selected attempt ID {attempt}", "WSC009")
    return matches[0]


def export_attempts(root: Path, attempts: list[str], output: Path, *,
                    lock: Path | None = None, store: Path | None = None) -> dict:
    """Write only selected verified JSON records to a new confined file."""
    root = learner_root(root)
    service = EvidenceService(root, lock, store)
    if not attempts:
        invalid("select one or more attempt UUIDs", "WSC009")
    if len(attempts) != len(set(attempts)):
        invalid("the same attempt was selected more than once", "WSC009")
    candidates = service.paths()
    selected = [find_attempt(attempt, candidates) for attempt in attempts]
    package = service.export_selected(selected)
    # This is a local export of explicitly selected JSON only. The scanner
    # covers known credential patterns, not arbitrary personal information.
    raw = json.dumps(package, sort_keys=True, ensure_ascii=False, indent=2) + "\n"
    if re.search(r"(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
                 r"|\b(?:ghp_|github_pat_|xox[baprs]-|sk-proj-|AKIA[0-9A-Z]{16})"
                 r"|(?:password|api[_-]?key)\s*[:=]\s*\S+", raw):
        invalid("possible credential found in selected records; redact before export",
                "WSC010")
    output = output.expanduser()
    relative = output
    if output.is_absolute():
        try:
            relative = output.relative_to(root)
        except ValueError:
            invalid("export output must stay inside selected learner workspace",
                    "WSC004")
    if relative.suffix.lower() != ".json":
        invalid("local evidence export filename must end in .json", "WSC004")
    try:
        result = publish_file_new(root, relative, raw.encode("utf-8"))
    except PublicationError as exc:
        invalid(str(exc), "WSC004")
    return {"path": result.relative_to(root), "count": len(selected)}


def read_assessment_context(root: Path, code: str, *,
                            lock: Path | None = None, store: Path | None = None) -> dict:
    """Read original source-bound requirements; never grade or write records."""
    context, _ = verified_assessment_context(root, code, lock, store)
    return context


@lru_cache(maxsize=1)
def assessment_context_checker() -> dict:
    return runpy.run_path(str(ROOT / "scripts/verify-assessment-context.py"))


def verified_assessment_context(root: Path, code: str, lock: Path | None,
                                store: Path | None) -> tuple[dict, dict]:
    reader = load_reader()
    consumer = reader.load_consumer()
    lock = resolve_lock(learner_root(root), lock)
    try:
        expected = consumer.load_lock(lock)
        raw = reader.read_pinned_export(lock, store, code)
        checked = consumer.check_export(raw, expected)
        if raw["course"]["code"] != code:
            raise ValueError("wrong course returned")
        context = reader.read_pinned_artifact(lock, store, code, "assessment-context")
        checker = assessment_context_checker()
        manifest = reader.read_pinned_artifact(lock, store, code, "manifest")
        hashes = checker["manifest_hashes"](raw["source"], manifest)
        checker["check_context"](context, raw, hashes)
    except reader.PinnedSourceError as exc:
        incomplete("assessment context unavailable: " + str(exc), "WSC003")
    except (consumer.ContractError, ValueError, OSError, TypeError, KeyError) as exc:
        invalid("assessment context rejected: " + str(exc), "WSC005")
    return context, checked


def read_assessment_requirements(root: Path, code: str, assessment_id: str, *,
                                 lock: Path | None = None, store: Path | None = None) -> dict:
    """Project original assessment text and its reviewed applicability for one assessment."""
    context, checked = verified_assessment_context(root, code, lock, store)
    assessment = checked["assessments"].get(assessment_id)
    if assessment is None or not assessment["required"]:
        invalid("assessment is not a required summative assessment in this OEE course", "WSC005")
    ref = next(item for item in context["assessments"] if item["assessmentId"] == assessment_id)
    identity = context["source"]
    source_base = f"https://github.com/{identity['repository']}/blob/{identity['originCommit']}/"
    documents = {
        doc["path"]: {**doc, "sourceUrl": source_base + quote(doc["path"], safe="/")}
        for doc in context["documents"] if doc["path"] in ref["sourcePaths"]
    }
    requirements = []
    optional = []
    split_lines = assessment_context_checker()["lines"]
    for row in context["reviewedRanges"]:
        location = row["location"]
        path, start, end = (location[field] for field in ("path", "startLine", "endLine"))
        if path not in documents or (row["kind"] != "optional-practice"
                                     and assessment_id not in row["assessmentIds"]):
            continue
        document = documents[path]
        excerpt = {**row, "markdown": "".join(split_lines(document["markdown"])[start - 1:end]),
                   "sourceUrl": f"{document['sourceUrl']}#L{start}-L{end}"}
        (optional if row["kind"] == "optional-practice" else requirements).append(excerpt)

    indexed = any(row["kind"] == "assessment-definition" for row in requirements)
    return {
        "source": identity, "assessmentId": assessment_id,
        "work": assessment["work"], "criteria": assessment["criteria"],
        "evidence": assessment["evidence"], "outcomeIds": assessment["outcomeIds"],
        "applicability": "source-indexed" if indexed else "manual-resolution-required",
        "interpretationNotice": None if indexed else (
            "Review the full original course and linked briefs to determine which shared "
            "requirements apply. Separate required work from optional practice before evaluating."
        ),
        "sourceLinks": [doc["sourceUrl"] for doc in documents.values()],
        "reviewedRequirements": requirements if indexed else [],
        "optionalPractice": optional,
        "documents": [] if indexed else list(documents.values()),
    }
