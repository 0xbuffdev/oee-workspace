"""Shared offline local application operations for trusted presentation callers.

All learner operations select an explicit existing root. The existing Toolkit
consumer, evidence validator and local no-clobber publisher remain authoritative.
No argument parsing, console output, HTTP, or new runtime dependencies here.
"""
from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

from .evidence import (
    COURSE, EvidenceIssue, EvidenceService, incomplete, invalid, load_reader,
    record_shape, resolve_lock,
)
from .local import PublicationError, exists, inspect_destination, publish_file_new, workspace_root

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
MAPS = ROOT / "resources" / "mappings"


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
        [sys.executable, str(ROOT / "scripts" / script), *args],
        capture_output=True, text=True, timeout=120, check=False,
    )
    if result.returncode:
        if result.returncode == 3:
            incomplete(f"{script} cannot resolve the selected source: "
                       + result.stderr.strip()[:350], "WSC003")
        invalid(f"{script} rejected source/map: {result.stderr.strip()[:350]}", "WSC005")
    return result.stdout


def study_guide(code: str, checked: dict, lock: Path | None, store: Path | None) -> tuple[str | None, str]:
    """Use the established v3 renderer/validator, not a new course parser."""
    path = MAPS / COURSE.fullmatch(code).group(1) / f"{code}.json"
    if path.is_symlink():
        invalid("symlinked resource mapping cannot be published", "WSC005")
    if not path.exists():
        return None, "No public resource map exists for this course."
    if not path.is_file():
        invalid("resource map is not a file", "WSC005")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, ValueError):
        invalid("resource map is not valid JSON", "WSC005")
    if (type(data) is not dict or data.get("schemaVersion") != 3 or
            data.get("curriculum", {}).get("specification") != "v0.2.0"):
        invalid("only the current OEE v0.2.0 resource-map v3 is supported", "WSC005")
    canon = data["curriculum"]
    if canon.get("course") != code:
        invalid("resource map is attached to a different course", "WSC005")
    if data.get("status") not in ("draft", "reviewed"):
        invalid("unsupported resource map review status", "WSC005")
    if data["status"] == "draft":
        return None, "The selected resource map is not reviewed; no reading plan was generated."
    ident = checked["source"]
    if (canon.get("releaseId") != ident["releaseId"] or
            canon.get("manifestSha256") != ident["manifestSha256"] or
            canon.get("courseSha256") != ident["courseSha256"]):
        return None, "Reviewed map belongs to another immutable release; no reading plan was generated."

    # Perform the authoritative v3 and exact-OEE-commit validation once.
    # Reuse the repository-owned guide renderer in-process instead of parsing
    # output from a second subprocess. On Windows, a successful nested
    # subprocess can expose stdout=None even when the direct renderer works;
    # rendering from the same validated map avoids that failure mode and
    # remains byte-identical to scripts/render-resource-guides.py.
    _check_resources(
            ["--lock", str(lock), "--course", code] +
            (["--store", str(store)] if store is not None else []))
    name = "oee_workspace_current_guide_renderer"
    spec = importlib.util.spec_from_file_location(
        name, ROOT / "scripts" / "render-resource-guides.py"
    )
    if spec is None or spec.loader is None:
        invalid("canonical guide renderer is unavailable", "WSC005")
    renderer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(renderer)
    try:
        guide = renderer.render(data, renderer.load_catalog(), ident)
    except (KeyError, ValueError, UnicodeError, OSError) as exc:
        invalid("canonical guide renderer rejected the validated map: "
                + str(exc)[:350], "WSC005")
    if not isinstance(guide, str) or not guide.startswith(f"# {code}"):
        invalid("renderer did not produce the expected canonical guide", "WSC005")
    return guide, "Reviewed, pinned optional study guide generated."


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


def create_note(root: Path, path: Path, *, preview: bool = False) -> Path:
    """Create or preview a new empty Markdown file without requiring a release."""
    root = learner_root(root)
    # Note-taking is independent of curriculum installation.
    rel = path
    if rel.suffix != ".md":
        invalid("note path must end in .md", "WSC004")
    target = inspect_destination(root, rel)
    if exists(target):
        raise EvidenceIssue("WSC011", "conflict", "note already exists; not replaced")
    if not preview:
        publish_file_new(root, rel, b"")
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


def create_attempt(root: Path, course: str, assessment_id: str, *,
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
        "recordedAt": datetime.now(timezone.utc).replace(microsecond=0)
        .isoformat().replace("+00:00", "Z"),
        "course": {
            "repository": checked["source"]["repository"],
            "releaseId": checked["source"]["releaseId"],
            "manifestSha256": checked["source"]["manifestSha256"],
            "courseSha256": checked["source"]["courseSha256"],
            "specification": "v0.2.0",
            "path": checked["source"]["coursePath"], "code": code,
        },
        "assessmentId": assessment_id,
        "outcomeIds": list(assessment["outcomeIds"]),
        "artifacts": [], "observations": [], "evaluation": None,
    }
    record_shape(payload)
    relative = (Path("evidence") / program / code / assessment_id /
                f"{ident}.json")
    try:
        publish_file_new(root, relative,
                         (json.dumps(payload, sort_keys=True, indent=2)
                          + "\n").encode("utf-8"))
    except PublicationError as exc:
        invalid(str(exc), "WSC004")
    return {"path": relative, "course": code,
            "releaseId": checked["source"]["releaseId"], "assessmentId": assessment_id}


def check_attempt(root: Path, path: Path, *, lock: Path | None = None,
                  store: Path | None = None) -> dict:
    """Return the existing structured evidence diagnostic, including failures."""
    return EvidenceService(learner_root(root), lock, store).check(path)


def evidence_status(root: Path, course: str | None = None, *,
                    lock: Path | None = None, store: Path | None = None) -> dict:
    """Return the existing evidence projection without inferring achievement."""
    return EvidenceService(learner_root(root), lock, store).status(course)


def export_attempts(root: Path, attempts: list[str], output: Path, *,
                    lock: Path | None = None, store: Path | None = None) -> dict:
    """Write only selected verified JSON records to a new confined file."""
    root = learner_root(root)
    service = EvidenceService(root, lock, store)
    if not attempts:
        invalid("select one or more attempt UUIDs", "WSC009")
    if len(attempts) != len(set(attempts)):
        invalid("the same attempt was selected more than once", "WSC009")
    selected = []
    candidates = service.paths()
    for attempt in attempts:
        from .evidence import uuid4 as require_uuid
        require_uuid(attempt)
        matches = [p for p in candidates if p.stem == attempt]
        if not matches:
            incomplete(f"selected attempt {attempt} does not exist", "WSC003")
        if len(matches) > 1:
            invalid(f"duplicate selected attempt ID {attempt}", "WSC009")
        selected.append(matches[0])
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
    from .evidence import load_reader
    reader = load_reader()
    consumer = reader.load_consumer()
    lock = resolve_lock(learner_root(root), lock)
    try:
        expected = consumer.load_lock(lock)
        raw = reader.read_pinned_export(lock, store, code)
        consumer.check_export(raw, expected)
        if raw["course"]["code"] != code:
            raise ValueError("wrong course returned")
        context = reader.read_pinned_artifact(lock, store, code, "assessment-context")
        import runpy
        checker = runpy.run_path(str(ROOT / "scripts/verify-assessment-context.py"))
        manifest = reader.read_pinned_artifact(lock, store, code, "manifest")
        hashes = checker["manifest_hashes"](raw["source"], manifest)
        checker["check_context"](context, raw, hashes)
    except reader.PinnedSourceError as exc:
        incomplete("assessment context unavailable: " + str(exc), "WSC003")
    except (consumer.ContractError, ValueError, OSError, TypeError, KeyError) as exc:
        invalid("assessment context rejected: " + str(exc), "WSC005")
    return context
