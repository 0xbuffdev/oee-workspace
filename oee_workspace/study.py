"""Release-bound catalog and learner-owned study state for local callers."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import tempfile

from .evidence import COURSE, EvidenceIssue, incomplete, invalid, load_reader, resolve_lock, safe_file
from .local import inspect_destination, relative_destination
from .operations import ROOT, learner_root, study_guide

# Verified navigation results by (lock digest, store). The pinned release
# is immutable for a given lock, and the browser builds a fresh
# StudyWorkspace per request, so process-level memoization is what makes
# repeat renders avoid re-reading and re-verifying the release artifacts.
_NAVIGATION_CACHE: dict = {}

STATE = Path("oee-study-state.json")
WRITE_LOCK = Path(".oee-study-state.lock")
MAX_STATE_BYTES = 1_000_000


def require(condition: bool, message: str) -> None:
    if not condition:
        invalid(message, "WSS001")


def shape(value, required: str, optional: str = "") -> None:
    keys = set(required.split())
    require(type(value) is dict and keys <= value.keys() <= keys | set(optional.split()),
            "unsupported navigation or study-state fields")


def text_fields(value: dict, fields: str) -> None:
    for name in fields.split():
        require(type(value[name]) is str and bool(value[name].strip()),
                f"missing or invalid {name}")


def location(value, path: str) -> None:
    shape(value, "path line")
    require(value["path"] == path and type(value["line"]) is int and value["line"] > 0,
            "navigation locator disagrees with its signed source path")


def ordered(rows, key: str):
    """Validate nonempty ordered records and yield each unique typed locator."""
    require(type(rows) is list and bool(rows), f"missing {key} rows in navigation")
    seen = set()
    for row in rows:
        require(type(row) is dict and key in row, f"missing navigation {key}")
        value = row[key]
        if key == "code":
            require(type(value) is str, "invalid navigation code")
        else:
            require(type(value) is int and value > 0, f"invalid navigation {key}")
        require(value not in seen, f"duplicate navigation {key}")
        seen.add(value)
        yield row


def catalog_courses(document: dict, expected: dict, pin: dict, manifest: dict) -> dict:
    """Validate navigation v1 and bind its ordered projection to the manifest."""
    shape(document, "navigationVersion source toolkit programs validation")
    if type(document["navigationVersion"]) is not int or document["navigationVersion"] != 1:
        incomplete("the selected Toolkit navigation version is unsupported", "WSS002")
    source = document["source"]
    shape(source, "repository releaseId manifestSha256 specification originCommit")
    require(all(source[key] == expected[key] for key in ("releaseId", "manifestSha256")),
            "navigation does not match the selected release")
    require(source["repository"] == "0xbuffdev/open-engineering-education"
            and source["specification"] == "v0.2.0"
            and type(source["originCommit"]) is str
            and re.fullmatch(r"[a-f0-9]{40}", source["originCommit"]) is not None,
            "unsupported navigation source identity")
    require(document["toolkit"] == {key: pin[key] for key in ("toolVersion", "ruleSetVersion")},
            "navigation does not match the pinned Toolkit")
    require(document["validation"] == {"structural": "passed", "manualReviewRequired": True}
            and document["validation"]["manualReviewRequired"] is True,
            "unsupported navigation validation status")
    checker = runpy.run_path(str(ROOT / "scripts/verify-assessment-context.py"))
    hashes = checker["manifest_hashes"](source, manifest)
    require("curriculum/README.md" in hashes, "signed root catalog is missing")

    courses = {}
    for program in ordered(document["programs"], "code"):
        shape(program, "code title location courses")
        code = program["code"]
        require(re.fullmatch(r"[A-Z]{2,6}", code) is not None, "invalid navigation program code")
        text_fields(program, "title")
        location(program["location"], "curriculum/README.md")
        catalog = f"curriculum/{code}/README.md"
        require(catalog in hashes, "navigation program is absent from the signed manifest")
        for course in ordered(program["courses"], "code"):
            shape(course, "code title type membership status catalogLocation location courseSha256 "
                  "prerequisites prerequisiteText catalogPrerequisiteText modules", "duration workload")
            match = COURSE.fullmatch(course["code"])
            require(match is not None and match.group(1) == code and course["code"] not in courses,
                    "navigation contains a duplicate or foreign course")
            path = f"curriculum/{code}/{course['code']}.md"
            require(path in hashes and course["courseSha256"] == hashes[path],
                    "navigation course hash does not match the signed manifest")
            location(course["location"], path)
            location(course["catalogLocation"], catalog)
            text_fields(course, "title prerequisiteText catalogPrerequisiteText")
            text_fields(course, " ".join(field for field in ("duration", "workload") if field in course))
            require(course["type"] in ("course", "project")
                    and course["membership"] in ("core", "elective")
                    and course["status"] in ("draft", "tested", "verified"),
                    "unsupported published course metadata")
            prerequisites = course["prerequisites"]
            require(type(prerequisites) is list and all(type(item) is str for item in prerequisites)
                    and len(prerequisites) == len(set(prerequisites)), "invalid prerequisites")
            for module in ordered(course["modules"], "number"):
                shape(module, "number title location outcomeIds lessons")
                text_fields(module, "title")
                location(module["location"], path)
                ids = module["outcomeIds"]
                require(type(ids) is list and bool(ids)
                        and all(type(item) is str and re.fullmatch(
                            re.escape(course["code"]) + r"-O[1-9][0-9]*", item) for item in ids)
                        and len(ids) == len(set(ids)), "invalid module outcomes")
                for lesson in ordered(module["lessons"], "ordinal"):
                    shape(lesson, "ordinal title location", "objective")
                    text_fields(lesson, "title objective" if "objective" in lesson else "title")
                    location(lesson["location"], path)
            courses[course["code"]] = course

    manifest_paths = {
        path for path in hashes
        if re.fullmatch(r"curriculum/(SEF|APP|SYS|AI|SEC)/\1[1-9][0-9]*\.md", path)
    }
    require({course["location"]["path"] for course in courses.values()} == manifest_paths,
            "navigation omits a signed course")
    for code, course in courses.items():
        require(set(course["prerequisites"]) <= (courses.keys() - {code}),
                "navigation contains a foreign or self prerequisite")
    return courses


def topic(courses: dict, selection: dict) -> tuple[dict, dict, dict]:
    shape(selection, "course courseSha256 module lesson")
    require(type(selection["course"]) is str and type(selection["module"]) is int
            and type(selection["lesson"]) is int, "invalid study topic locator")
    course = courses.get(selection["course"])
    if course is not None and course["courseSha256"] == selection["courseSha256"]:
        for module in course["modules"]:
            if module["number"] == selection["module"]:
                for lesson in module["lessons"]:
                    if lesson["ordinal"] == selection["lesson"]:
                        return course, module, lesson
    incomplete("selected study topic or its original source is unavailable", "WSS002")


def topic_key(locator: dict) -> tuple:
    return locator["course"], locator["courseSha256"], locator["module"], locator["lesson"]


def next_lesson(course: dict, module: int, lesson: int) -> tuple[int, dict] | None:
    """Find the next entry in published order, including across module boundaries."""
    outline = ((row["number"], child) for row in course["modules"] for child in row["lessons"])
    for number, entry in outline:
        if (number, entry["ordinal"]) == (module, lesson):
            return next(outline, None)
    return None


_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(.*?)\s*#*\s*$")
_LIST_ITEM_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_HR_RE = re.compile(r"([-*_])(\s*\1){2,}")


def _table_cells(line: str) -> list:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _table_aligns(line: str):
    """Column alignments if line is a table separator row, else None."""
    aligns = []
    for cell in _table_cells(line):
        if not re.fullmatch(r":?-+:?", cell):
            return None
        aligns.append("c" if cell.startswith(":") and cell.endswith(":")
                      else "r" if cell.endswith(":") else "")
    return aligns or None


def markdown_blocks(lines) -> list[dict]:
    """Parse Markdown lines into typed blocks (the one block parser).

    Owner of block segmentation for the browser renderer, which renders
    these blocks to HTML. Inline markup stays raw here; the renderer
    decides how to present it. List items keep indent/order so nested
    lists survive for HTML; quotes carry parsed children.
    """
    blocks: list[dict] = []
    paragraph: list[str] = []
    lines = [str(line).rstrip("\n").rstrip("\r") for line in lines]
    i = 0

    def flush() -> None:
        if paragraph:
            blocks.append({"kind": "paragraph", "text": " ".join(paragraph)})
            paragraph.clear()

    while i < len(lines):
        line, stripped = lines[i], lines[i].strip()
        if not stripped:
            flush()
            i += 1
            continue
        if stripped.startswith("```"):
            flush()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i = min(i + 1, len(lines))
            blocks.append({"kind": "code", "text": "\n".join(code)})
            continue
        heading = _HEADING_RE.match(stripped)
        if heading:
            flush()
            blocks.append({"kind": "heading", "level": len(heading.group(1)),
                           "text": heading.group(2)})
            i += 1
            continue
        if _HR_RE.fullmatch(stripped):
            flush()
            blocks.append({"kind": "hr"})
            i += 1
            continue
        if stripped.startswith(">"):
            flush()
            quoted = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quoted.append(re.sub(r"^\s*>+\s?", "", lines[i]))
                i += 1
            blocks.append({"kind": "quote", "blocks": markdown_blocks(quoted)})
            continue
        aligns = _table_aligns(lines[i + 1]) \
            if "|" in line and i + 1 < len(lines) else None
        if aligns:
            flush()
            header, rows = _table_cells(line), []
            i += 2
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                rows.append(_table_cells(lines[i]))
                i += 1
            blocks.append({"kind": "table", "header": header, "rows": rows,
                           "aligns": aligns})
            continue
        if _LIST_ITEM_RE.match(line):
            flush()
            items = []
            while i < len(lines):
                match = _LIST_ITEM_RE.match(lines[i])
                if match:
                    marker = match.group(2)
                    items.append({
                        "indent": len(match.group(1).expandtabs(4)),
                        "ordered": marker[0].isdigit(),
                        "number": int(marker[:-1]) if marker[0].isdigit() else 0,
                        "text": match.group(3).strip(),
                    })
                    i += 1
                elif items and lines[i][:1] in (" ", "\t") and lines[i].strip():
                    items[-1]["text"] = (
                        items[-1]["text"] + " " + lines[i].strip()).strip()
                    i += 1
                else:
                    break
            blocks.append({"kind": "list", "items": items})
            continue
        paragraph.append(stripped)
        i += 1
    flush()
    return blocks


class StudyWorkspace:
    """One selected learner root and immutable curriculum release."""
    def __init__(self, root: Path, lock: Path | None = None, store: Path | None = None):
        self.root = learner_root(root)
        self.lock = resolve_lock(self.root, lock)
        self.store = Path(store).expanduser().absolute() if store is not None else None

    def _navigation_key(self):
        try:
            digest = sha256(self.lock.read_bytes()).hexdigest()
        except OSError:
            return None
        return (digest, str(self.store) if self.store is not None else "")

    def _navigation(self) -> tuple[dict, dict]:
        key = self._navigation_key()
        if key is not None and key in _NAVIGATION_CACHE:
            # Callers treat the navigation document and course maps as
            # read-only (verified across study/browser/operations), so the
            # cached objects are shared instead of deep-copied per render.
            return _NAVIGATION_CACHE[key]
        reader = load_reader()
        consumer = reader.load_consumer()
        try:
            expected = consumer.load_lock(self.lock)
            pin = runpy.run_path(str(ROOT / "scripts/run-pinned-toolkit.py"))["selection"]()
            document = reader.read_pinned_artifact(self.lock, self.store, None, "navigation")
            manifest = reader.read_pinned_artifact(self.lock, self.store, None, "manifest")
            result = (document, catalog_courses(document, expected, pin, manifest))
            if key is not None:
                if len(_NAVIGATION_CACHE) >= 4:
                    _NAVIGATION_CACHE.clear()
                _NAVIGATION_CACHE[key] = result
            return result
        except reader.PinnedSourceError as exc:
            unavailable = {"source_missing", "store_missing", "lock_digest_not_found", "unsupported_format"}
            if exc.category in unavailable:
                incomplete("pinned study source unavailable: " + str(exc), "WSS002")
            invalid("pinned navigation rejected: " + str(exc), "WSS001")
        except consumer.ContractError as exc:
            if exc.category in ("missing_input", "unsupported_format"):
                incomplete("study release lock unavailable: " + str(exc), "WSS002")
            invalid("study release lock rejected: " + str(exc), "WSS001")
        except (ValueError, OSError, TypeError, KeyError) as exc:
            invalid("navigation rejected: " + str(exc), "WSS001")

    def catalog(self) -> dict:
        """Return programs in canonical order, regardless of resource availability."""
        document, _ = self._navigation()
        return document

    def _read(self, identity: dict, courses: dict) -> tuple[dict, str]:
        path = inspect_destination(self.root, STATE)
        try:
            with path.open("rb") as stream:
                raw = stream.read(MAX_STATE_BYTES + 1)
        except FileNotFoundError:
            return {"formatVersion": 1, "source": identity, "selection": None,
                    "activity": [], "work": []}, "new"
        require(len(raw) <= MAX_STATE_BYTES, "study state is too large")
        try:
            state = json.loads(raw.decode("utf-8"),
                               object_pairs_hook=load_reader().load_consumer().unique_json_keys)
        except (ValueError, UnicodeError) as exc:
            invalid("study state is not valid JSON: " + str(exc), "WSS001")
        shape(state, "formatVersion source selection activity work")
        require(type(state["formatVersion"]) is int and state["formatVersion"] == 1,
                "unsupported study-state version")
        if state["source"] != identity:
            incomplete("study state belongs to another immutable release; restore its approved lock",
                       "WSS002")
        require(type(state["activity"]) is list and type(state["work"]) is list, "invalid study state")
        topic(courses, state["selection"])
        seen = set()
        for locator in state["activity"]:
            topic(courses, locator)
            key = topic_key(locator)
            require(key not in seen, "duplicate study activity")
            seen.add(key)
        seen.clear()
        for entry in state["work"]:
            shape(entry, "topic path")
            topic(courses, entry["topic"])
            text_fields(entry, "path")
            relative = Path(entry["path"])
            relative_destination(relative)
            key = topic_key(entry["topic"]), relative.as_posix()
            require(key not in seen, "duplicate study work link")
            seen.add(key)
        return state, sha256(raw).hexdigest()

    def _snapshot(self) -> tuple[dict, dict, str]:
        document, courses = self._navigation()
        state, revision = self._read(document["source"], courses)
        return courses, state, revision

    def resume(self, *, include_resource_notice: bool = True) -> dict:
        """Return the exact selected topic, with resource and prerequisite notices."""
        document, courses = self._navigation()
        state, revision = self._read(document["source"], courses)
        selection = state["selection"]
        view = {"state": state, "revision": revision, "topic": None}
        if selection is None:
            view["startingCourses"] = [
                {"program": program["code"], "programTitle": program["title"],
                 "course": program["courses"][0]["code"],
                 "courseTitle": program["courses"][0]["title"]}
                for program in document["programs"]
            ]
            return view
        course, module, lesson = topic(courses, selection)
        identity = {**state["source"], "courseSha256": course["courseSha256"]}
        notice = None
        if include_resource_notice:
            try:
                _, notice = study_guide(course["code"], {"source": identity}, self.lock, self.store)
            except EvidenceIssue as exc:
                notice = "Optional study guide unavailable: " + str(exc)
        recorded = {entry["course"] for entry in state["activity"]}
        view["topic"] = {
            "course": course["title"], "module": module["title"], "lesson": lesson,
            "resourceNotice": notice,
            "nextLesson": next_lesson(course, selection["module"], selection["lesson"]),
            "prerequisites": course["prerequisites"],
            "publishedPrerequisiteText": course["prerequisiteText"],
            "prerequisiteCoursesWithRecordedActivity": [
                code for code in course["prerequisites"] if code in recorded
            ],
        }
        return view

    def courses(self) -> dict:
        """Return every course outline projection from one navigation snapshot."""
        courses, _, _ = self._snapshot()
        return courses

    def outline(self, code: str, locator: tuple[int, int] | None = None) -> dict:
        """Read the canonical course outline and optional exact topic with its study state."""
        courses, state, revision = self._snapshot()
        course = courses.get(code)
        if course is None:
            incomplete("course is unavailable in the selected release", "WSS002")
        selected = None
        if locator is not None:
            _, module, lesson = topic(courses, {"course": code, "courseSha256": course["courseSha256"],
                                                "module": locator[0], "lesson": locator[1]})
            selected = (module, lesson)
        return {"course": course, "state": state, "revision": revision, "topic": selected}

    def _save(self, state: dict, revision: str, expected: str) -> str:
        if expected != revision:
            raise EvidenceIssue("WSS003", "conflict", "study state changed; read it again before saving")
        data = (json.dumps(state, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        require(len(data) <= MAX_STATE_BYTES, "study state is too large")
        guard = inspect_destination(self.root, WRITE_LOCK)
        try:
            guard.touch(exist_ok=False)
        except FileExistsError:
            raise EvidenceIssue("WSS003", "conflict", "another study-state write is in progress")
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.root, prefix=".oee-study-", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            target = inspect_destination(self.root, STATE)
            try:
                with target.open("rb") as stream:
                    current = sha256(stream.read(MAX_STATE_BYTES + 1)).hexdigest()
            except FileNotFoundError:
                current = "new"
            if current != revision:
                raise EvidenceIssue("WSS003", "conflict", "study state changed during the write")
            if current == "new":
                try:
                    os.link(temporary, target)
                except FileExistsError:
                    raise EvidenceIssue("WSS003", "conflict", "study state appeared during the write")
            else:
                os.replace(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            guard.unlink(missing_ok=True)
        return sha256(data).hexdigest()

    def select(self, course_code: str, module: int, lesson: int, *, expected: str) -> str:
        courses, state, revision = self._snapshot()
        course = courses.get(course_code)
        if course is None:
            incomplete("course is unavailable in the selected release", "WSS002")
        selection = {"course": course_code, "courseSha256": course["courseSha256"],
                     "module": module, "lesson": lesson}
        topic(courses, selection)
        state["selection"] = selection
        return self._save(state, revision, expected)

    def mark_activity(self, *, expected: str) -> str:
        _, state, revision = self._snapshot()
        selection = state["selection"]
        require(selection is not None, "select a study topic first")
        if selection not in state["activity"]:
            state["activity"].append(selection)
        return self._save(state, revision, expected)

    def link_work(self, path: Path, *, expected: str) -> str:
        _, state, revision = self._snapshot()
        selection = state["selection"]
        require(selection is not None, "select a study topic first")
        _, relative = safe_file(self.root, path)
        require(relative not in (STATE, WRITE_LOCK, Path("oee-curriculum.lock.json")),
                "select an existing learner note or work file")
        entry = {"topic": selection, "path": relative.as_posix()}
        if entry not in state["work"]:
            state["work"].append(entry)
        return self._save(state, revision, expected)
