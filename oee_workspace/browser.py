"""Server-rendered views for one verified, authenticated learner session."""
from hashlib import sha256
from html import escape
from http import HTTPStatus
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

from . import operations
from .evidence import COURSE, EvidenceIssue, EvidenceService, invalid, relative_artifact, safe_file
from .local import (
    NOTE_RECOVERY, NoteSaveConflict, PublicationConflict, PublicationError,
    exists, real_directory, save_note_at_revision,
)
from .study import StudyWorkspace, next_lesson

NOTE_BYTES = 4096
THEMES = {"system": "System", "light": "Light", "dark": "Dark"}
DECISIONS = {"met": "Reported met", "not-met": "Reported not met",
             "insufficient": "Reported insufficient", None: "Unevaluated"}
FORMS = {
    "select": ("course module lesson revision", None),
    "activity": ("revision", None),
    "link": ("revision artifact", None),
    "new-note": ("filename text", None),
    "edit-note": ("filename revision text", None),
    "start-attempt": ("course assessment", None),
    "add-evidence": ("attempt revision artifact kind observation", None),
    "scope-attempt": ("attempt revision", "outcome"),
    "evaluate": ("attempt revision decision evaluator reviewer criteria limits", None),
    "clear-evaluation": ("attempt revision", None),
    "export": ("filename", "attempt"),
    "theme": ("theme", None),
}
COURSE_SEGMENT = "(?P<course>" + COURSE.pattern.removesuffix(r"\Z") + ")"
ASSESSMENT = re.compile(COURSE_SEGMENT + r"-AS[1-9][0-9]*")
TOPIC = re.compile(r"topic/" + COURSE_SEGMENT + r"/(?P<module>[1-9][0-9]{0,5})/(?P<lesson>[1-9][0-9]{0,5})")
ATTEMPT = re.compile(r"attempt/([a-f0-9-]{36})")


def esc(value) -> str:
    return escape(str(value), quote=True)


def paragraph(value, style="") -> str:
    return f'<p class="{style}">{esc(value)}</p>' if value else ""


def text_list(values) -> str:
    return "<ul>" + "".join(f"<li>{esc(value)}</li>" for value in values) + "</ul>"


def external(url: str, label: str) -> str:
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or re.search(r"[\s\\\x00-\x1f\x7f]", url)):
            return ""
    except ValueError:
        return ""
    return (f'<a href="{esc(url)}" rel="noreferrer noopener external">'
            f'{esc(label)} <span class="muted">(online)</span></a>')


def hidden(name, value) -> str:
    return f'<input type="hidden" name="{name}" value="{esc(value)}">'


def field(name, label, *, value="", required=False, placeholder="", multiline=False) -> str:
    flags = " required" if required else ""
    attrs = f'name="{name}" placeholder="{esc(placeholder)}"{flags}'
    control = (f'<textarea {attrs} rows="8" maxlength="{NOTE_BYTES}">\n{esc(value)}</textarea>'
               if multiline else f'<input {attrs} value="{esc(value)}" maxlength="512">')
    return f'<label>{esc(label)}{control}</label>'


def choices(name, label, options, selected=None) -> str:
    entries = "".join(f'<option value="{esc(key)}"{" selected" if key == selected else ""}>'
                      f'{esc(text)}</option>' for key, text in options.items())
    return f'<label>{esc(label)}<select name="{name}">{entries}</select></label>'


def checkbox(name, value, label, *, checked=False) -> str:
    flags = " checked" if checked else ""
    return f'<label class="check"><input type="checkbox" name="{name}" value="{esc(value)}"{flags}> {esc(label)}</label>'


def topic_route(course, module, lesson) -> str:
    return f"topic/{course}/{module}/{lesson}"


def note_path(filename: str, suffix: str = ".md") -> Path:
    relative = relative_artifact(filename)
    if (len(relative.parts) != 1 or len(filename) > 120 or relative.suffix != suffix
            or re.search(r"%[a-fA-F0-9]{2}", filename)):
        invalid(f"Provide one {suffix} filename without a folder.", "WSC004")
    return Path("notes" if suffix == ".md" else "exports") / relative


def read_note(root: Path, relative: Path) -> tuple[bytes, str]:
    filename, _ = safe_file(root, relative)
    with filename.open("rb") as stream:
        raw = stream.read(NOTE_BYTES + 1)
    if len(raw) > NOTE_BYTES:
        invalid("This note exceeds the browser editor limit. Edit it in your local text editor.", "WSB001")
    if b"\x00" in raw:
        invalid("This is not a plain-text note. Open it in a local editor.", "WSB001")
    try:
        return raw, raw.decode("utf-8")
    except UnicodeError:
        invalid("This note uses a different text encoding. Edit it in your local text editor.", "WSB001")


def layout(title, body, *, scope="", theme="system", nav="", notice="") -> str:
    style = f'<link rel="stylesheet" href="{esc(scope)}workspace.css">' if scope else ""
    status = f'<p class="notice" role="status">{esc(notice)}</p>' if notice else ""
    return (
        f'<!doctype html><html lang="en" data-theme="{esc(theme)}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">{style}'
        f'<title>{esc(title)}</title></head><body><a class="skip" href="#main">Skip to content</a>'
        f'{nav}<main id="main" tabindex="-1"><h1>{esc(title)}</h1>{status}{body}</main></body></html>'
    )


class Browser:
    def __init__(self, server):
        self.server = server
        self.root = server.root
        self.options = {"lock": server.selection["lock"], "store": server.selection["store"]}

    def href(self, path, label) -> str:
        return f'<a href="{self.server.scope}{esc(path)}">{esc(label)}</a>'

    def form(self, action, contents, label, **fields) -> str:
        prefix = hidden("csrf", self.server.csrf) + "".join(hidden(k, v) for k, v in fields.items())
        return (f'<form method="post" action="{self.server.scope}{action}">'
                f'{prefix}{contents}<button>{esc(label)}</button></form>')

    def page(self, title, body, *, notice="") -> str:
        links = "".join(self.href(path, label) for path, label in (
            ("", "Home"), ("catalog", "Curriculum"), ("notes", "Notes"), ("evidence", "Evidence")))
        nav = f'<header><nav aria-label="Workspace"><strong>OEE Workspace</strong>{links}</nav></header>'
        return layout(title, body, scope=self.server.scope, theme=self.server.theme, nav=nav, notice=notice)

    def study(self) -> StudyWorkspace:
        return StudyWorkspace(self.root, **self.options)

    def source_link(self, identity, location, label) -> str:
        path = quote(location["path"], safe="/")
        url = f'https://github.com/{identity["repository"]}/blob/{identity["originCommit"]}/{path}'
        return external(f'{url}#L{location["line"]}', label)

    def home(self) -> tuple[str, str]:
        view = self.study().resume(include_resource_notice=False)
        selection = view["state"]["selection"]
        if selection is None:
            entries = "".join(
                f'<li>{esc(row["programTitle"])} · '
                f'{self.href("course/" + row["course"], row["course"] + " " + row["courseTitle"])}</li>'
                for row in view["startingCourses"]
            )
            resume = ("<h2>Where to start</h2><p>Each link opens the first published course "
                      "in a program.</p><ul>" + entries + "</ul>")
        else:
            topic = view["topic"]
            lesson = topic["lesson"]["title"]
            route = topic_route(selection["course"], selection["module"], selection["lesson"])
            source = view["state"]["source"]
            resources = self.topic_resource_view(selection, source)
            resume = (f'<h2>Resume study</h2><p>{esc(topic["course"])} · {esc(topic["module"])}</p>'
                      f'<p>{self.href(route, "Resume " + lesson)}</p>'
                      f'{paragraph(resources["notice"])}')
            if selection not in view["state"]["activity"]:
                resume += "<p>Study activity is still unrecorded for this topic.</p>"
            elif topic["nextLesson"] is not None:
                module, lesson = topic["nextLesson"]
                next_route = topic_route(selection["course"], module, lesson["ordinal"])
                resume += f'<p>Next in the outline {self.href(next_route, lesson["title"])}</p>'
            resume += f'<p>{self.href("course/" + selection["course"], "View course outline")}</p>'
            resume += self.assessment_next_action(selection["course"], source)
        settings = self.form("theme", choices("theme", "Color theme", THEMES, self.server.theme),
                             "Apply theme")
        return "Your Workspace", (
            resume + '<details><summary>Workspace settings</summary>'
            f'<p>Folder <code>{esc(self.root)}</code></p>'
            f'<p>Curriculum release <code>{esc(self.server.release)}</code></p>'
            f'<p>Manifest SHA-256 <code>{esc(self.server.selection["source"]["manifestSha256"])}</code></p>'
            f'{settings}'
            '<p>Return to the launcher to open or create another folder.</p>'
            f'{self.form("stop", "", "Stop Workspace")}</details>'
        )

    def assessment_next_action(self, code: str, source: dict) -> str:
        try:
            evidence = operations.evidence_status(self.root, code, **self.options)
        except (EvidenceIssue, OSError):
            return self.unavailable_assessment_status()
        active = next((row for row in evidence["courses"] if (
            row["course"], row["releaseId"], row["manifestSha256"]
        ) == (code, source["releaseId"], source["manifestSha256"])), None)
        if active is None:
            return self.unavailable_assessment_status()
        if not active["assessments"]:
            return "<h2>Assessment work</h2><p>No required assessments for this course.</p>"
        outstanding = {ident for outcome in active["outcomes"]
                       for ident in outcome["outstandingAssessmentIds"]}
        for row in active["assessments"]:
            ident = row["assessmentId"]
            route = "assessment/" + ident
            if not row["attempts"]:
                return ("<h2>Assessment work</h2><p>"
                        f'{self.href(route, f"Read {ident} requirements")}. '
                        "No valid attempt recorded for this release.</p>")
            if ident in outstanding:
                return ("<h2>Assessment work</h2><p>"
                        f'{self.href(route, f"Review {ident} attempts")}. '
                        "Some required outcomes still have no reported evaluation.</p>")
        return ("<h2>Assessment work</h2><p>"
                f'{self.href("course/" + code, "Review course assessments")}. '
                "The required outcome decisions have been recorded.</p>")

    def unavailable_assessment_status(self) -> str:
        return ("<h2>Assessment work</h2><p>Assessment status is unavailable. "
                f'{self.href("evidence", "Open evidence records")}.</p>')

    def catalog(self) -> tuple[str, str]:
        document = self.study().catalog()
        body = []
        for program in document["programs"]:
            courses = "".join(
                f'<li>{self.href("course/" + course["code"], course["code"] + " · " + course["title"])} '
                f'<span class="muted">{esc(course["membership"].capitalize())}</span></li>'
                for course in program["courses"]
            )
            body.append(f'<section><h2>{esc(program["title"])}</h2><ol>{courses}</ol></section>')
        return "Curriculum", "".join(body)

    def course(self, code: str) -> tuple[str, str]:
        view = self.study().outline(code)
        course, state = view["course"], view["state"]
        metadata = " · ".join(course[key].capitalize() for key in ("membership", "type", "status"))
        prerequisites = []
        recorded = {item["course"] for item in state["activity"]}
        for prerequisite in course["prerequisites"]:
            activity = "Activity recorded" if prerequisite in recorded else "No activity recorded"
            prerequisites.append(f'<li>{self.href("course/" + prerequisite, prerequisite)} · {activity}</li>')
        modules = []
        work = {}
        for entry in state["work"]:
            locator = entry["topic"]
            if locator["course"] == code:
                key = locator["module"], locator["lesson"]
                work.setdefault(key, []).append(entry["path"])
        linked = []
        for module in course["modules"]:
            lessons = "".join(
                f'<li>{self.href(topic_route(code, module["number"], lesson["ordinal"]), lesson["title"])}</li>'
                for lesson in module["lessons"]
            )
            modules.append(f'<section><h3>{esc(module["title"])}</h3><ol>{lessons}</ol></section>')
            for lesson in module["lessons"]:
                key = module["number"], lesson["ordinal"]
                if key in work:
                    link = self.href(topic_route(code, *key), lesson["title"])
                    linked.append(f'<li>{link}{text_list(work[key])}</li>')
        source = operations.read_course(self.root, code, **self.options)
        assessments = "".join(
            f'<li>{self.href("assessment/" + key, key)}</li>'
            for key, value in source["assessments"].items() if value["required"]
        )
        return f'{code} · {course["title"]}', (
            paragraph(metadata) + paragraph(course.get("duration")) + paragraph(course.get("workload"))
            + f'<p>{self.source_link(state["source"], course["location"], "Canonical course source")}</p>'
            + '<h2>Prerequisites</h2>' + paragraph(course["prerequisiteText"], "verbatim")
            + (f'<ul>{"".join(prerequisites)}</ul><p>Recorded study activity is a preparation advisory.</p>'
               if prerequisites else "")
            + f'<h2>Course outline</h2>{"".join(modules)}'
            + f'<h2>Linked course work</h2>'
            + (f'<ul>{"".join(linked)}</ul>' if linked else "<p>No local work linked to this course yet.</p>")
            + f'<h2>Required assessments</h2><ul>{assessments}</ul>'
        )

    def topic(self, code: str, module_number: int, lesson_number: int) -> tuple[str, str]:
        view = self.study().outline(code, (module_number, lesson_number))
        course, state, revision = view["course"], view["state"], view["revision"]
        module, lesson = view["topic"]
        locator = {"course": code, "courseSha256": course["courseSha256"],
                   "module": module_number, "lesson": lesson_number}
        next_link = ""
        if following_topic := next_lesson(course, module_number, lesson_number):
            number, following = following_topic
            next_link = f'<p>Next in the outline {self.href(topic_route(code, number, following["ordinal"]), following["title"])}</p>'
        if locator == state["selection"]:
            actions = ('<p>Study activity recorded.</p>' if locator in state["activity"] else
                       self.form("activity", "<p>Record that you studied this topic.</p>",
                                 "Record study activity", revision=revision))
            actions += self.form("link", field("artifact", "Existing local file path", required=True,
                                               placeholder="notes/study-note.md"),
                                 "Link work", revision=revision)
        else:
            actions = self.form("select", "", "Set as current topic", revision=revision,
                                course=code, module=module_number, lesson=lesson_number)
        work = [item["path"] for item in state["work"] if item["topic"] == locator]
        return lesson["title"], (
            f'<p>{self.href("course/" + code, course["title"])} · {esc(module["title"])}</p>'
            f'<p>{self.source_link(state["source"], lesson["location"], "Canonical topic source")}</p>'
            f'<h2>Objective</h2>{paragraph(lesson.get("objective", "See the canonical topic source."), "verbatim")}'
            f'<h2>Optional study resources</h2>{self.resources(locator, state["source"])}'
            f'<h2>Study and local work</h2>{actions}'
            f'{text_list(work) if work else "<p>No local work linked to this topic.</p>"}'
            f'<p>{self.href("notes", "Open study notes")}</p>{next_link}'
        )

    def topic_resource_view(self, locator: dict, source: dict) -> dict:
        identity = {**source, "courseSha256": locator["courseSha256"]}
        try:
            return operations.topic_resources(locator["course"], identity, locator["module"],
                                              locator["lesson"], **self.options)
        except EvidenceIssue as exc:
            return {"resources": [], "notice":
                    f"Optional resources unavailable. Continue with the canonical topic source. ({exc.code})"}

    def resources(self, locator, source) -> str:
        view = self.topic_resource_view(locator, source)
        if not view["resources"]:
            return paragraph(view["notice"]) + paragraph(view.get("gap"))
        cards = []
        free = []
        for entry in view["resources"]:
            item, mapping = entry["item"], entry["mapping"]
            access = item["access"]
            source_link = external(access.get("url", ""), "Open resource")
            if access["mode"] == "free" and source_link:
                free.append(external(access["url"], item["title"]))
            edition = f'Edition {item["edition"]}' if "edition" in item else ""
            identity = " · ".join(str(part) for part in (edition, item.get("year")) if part)
            companion = external(access.get("freeMaterialsUrl", ""), "Open free companion materials")
            cards.append(
                f'<article><h3>{esc(item["title"])}</h3>{paragraph(identity)}'
                f'{paragraph(entry["locator"])}{paragraph(mapping["purpose"])}'
                f'<p>{esc(access["mode"].capitalize())} · {esc(mapping["verification"].replace("-", " ").capitalize())}</p>'
                f'{paragraph(access.get("notes"))}'
                + (f'<p>{source_link}</p>' if source_link else "<p>No official URL is listed.</p>")
                + (f'<p>{companion}</p>' if companion else "") + '</article>'
            )
        coverage = view["coverage"].capitalize()
        alternative = (
            "<p>Free resources listed for this topic</p><ul>"
            + "".join(f"<li>{link}</li>" for link in free) + "</ul>"
            if free and any(row["item"]["access"]["mode"] != "free" for row in view["resources"])
            else ""
        )
        return (paragraph(view["notice"])
                + f'<p>Module coverage · {esc(coverage)}. Resource links require internet access.</p>'
                + paragraph(view.get("gap")) + "".join(cards) + alternative
                + "<p>If a resource is unavailable, continue with the canonical topic source "
                  "or an available reviewed reference.</p>")

    def notes(self) -> tuple[str, str]:
        directory = self.root / "notes"
        paths = []
        if exists(directory):
            real_directory(directory, "notes folder")
            for candidate in sorted(directory.glob("*.md")):
                try:
                    relative = note_path(candidate.name)
                    safe_file(self.root, relative)
                except EvidenceIssue:
                    continue
                paths.append(f'<li>{self.href("notes/" + quote(candidate.name, safe=""), candidate.name)}</li>')
        form = self.form("new-note", field("filename", "Markdown filename", required=True,
                                          placeholder="study-note.md")
                         + field("text", "Markdown text", multiline=True), "Create note")
        recovery = ""
        if exists(self.root / NOTE_RECOVERY):
            recovery = (
                '<details><summary>Recover a note after an interrupted or conflicting save</summary>'
                f'<p>Stop Workspace sessions for this folder. In your file manager open '
                f'<code>{esc(self.root / NOTE_RECOVERY)}</code> and show hidden files if needed. '
                'Open the folder for the note and compare <code>draft.md</code> with '
                '<code>previous.md</code> or the current note. Copy the version you want '
                'into the notes folder with a new Markdown filename, or merge it with the current note. '
                'Keep the saved copies until you finish recovering the text.</p></details>'
            )
        return "Study notes", (
            "<p>These notes are saved in your local notes folder. Use a local text editor for larger or nested notes.</p>"
            + (f'<ul>{"".join(paths)}</ul>' if paths else "<p>No notes in this folder yet.</p>")
            + recovery + f'<h2>New note</h2>{form}'
        )

    def note(self, filename) -> tuple[str, str]:
        raw, content = read_note(self.root, note_path(filename))
        form = self.form("edit-note", field("text", "Markdown text",
                                          value=content, multiline=True),
                         "Save note", filename=filename, revision=sha256(raw).hexdigest())
        return filename, f'<p>{self.href("notes", "All study notes")}</p>{form}'

    def assessment(self, code, ident) -> tuple[str, str]:
        view = operations.read_assessment_requirements(self.root, code, ident, **self.options)
        body = [f'<p>{self.href("course/" + code, "Course outline and assessments")}</p>']
        for key in ("work", "criteria", "evidence"):
            body.append(f'<h2>{key.capitalize()}</h2>')
            value = view[key]
            body.append(text_list(value) if isinstance(value, list) else paragraph(value, "verbatim"))
        body.append("<h2>Outcome IDs</h2>" + text_list(view["outcomeIds"]))
        if view["applicability"] == "manual-resolution-required":
            body.append("<h2>Manual review required</h2>" + paragraph(view["interpretationNotice"], "notice"))
            body.extend(self.source_excerpt(row, row["path"]) for row in view["documents"])
        else:
            body.append("<h2>Reviewed source requirements</h2>")
            body.extend(self.source_excerpt(row, row["kind"].replace("-", " ").capitalize())
                        for row in view["reviewedRequirements"])
        if view["optionalPractice"]:
            body.append("<h2>Optional practice</h2>")
            body.extend(self.source_excerpt(row, "Optional practice") for row in view["optionalPractice"])
        body.append("<h2>Attempts</h2>" + self.attempt_rows(self.records(ident)))
        body.append(self.form("start-attempt", "", "Start a new attempt", course=code, assessment=ident))
        return f'Assessment {ident}', "".join(body)

    def source_excerpt(self, row, label) -> str:
        link = external(row["sourceUrl"], "Open canonical source")
        return (f'<details><summary>{esc(label)}</summary><p>{link}</p>'
                f'<pre class="source">{esc(row["markdown"])}</pre></details>')

    def records(self, assessment=None):
        records = operations.evidence_status(self.root, **self.options)["records"]
        if assessment is None:
            return records
        return [row for row in records if row["record"]
                and Path(row["record"]).parent.name == assessment]

    def attempt_rows(self, records) -> str:
        entries = []
        for row in records:
            if row["outcome"] == "valid":
                ident = row["attemptId"]
                decision = DECISIONS[row["review"]["decision"]]
                link = self.href("attempt/" + ident, f'{row["assessmentId"]} · {ident}')
                entries.append(f'<li>{link} · {decision}</li>')
            else:
                entry = row["record"] or "Attempt"
                report = "; ".join(f'{item["code"]} {item["message"]}' for item in row["findings"])
                release = row["releaseId"]
                history = (paragraph(f"Recorded for release {release}. The original source is unavailable in this session.")
                           if release and release != self.server.release else "")
                entries.append(f'<li><code>{esc(entry)}</code>{history}{paragraph(report)}</li>')
        return f'<ul>{"".join(entries)}</ul>' if entries else "<p>No matching attempts recorded.</p>"

    def evidence(self) -> tuple[str, str]:
        records = self.records()
        eligible = [row for row in records if row["outcome"] == "valid"]
        export = ""
        if eligible:
            checks = "".join(checkbox("attempt", row["attemptId"],
                                     f'{row["assessmentId"]} · {row["attemptId"]}') for row in eligible)
            export = "<h2>Export selected attempts</h2>" + self.form(
                "export", f'<p>Creates a new local JSON file in exports with the selected records. '
                f'{esc(operations.EXPORT_PRIVACY_NOTICE)}</p>'
                f'<fieldset><legend>Select attempts to include</legend>{checks}</fieldset>'
                + field("filename", "Export filename", required=True, placeholder="evidence.json"),
                "Write local JSON export")
        return "Evidence", (
            "<p>Attempt records show evidence preparation and reported evaluations. "
            "Course completion is undetermined. Reviewer identity is unverified.</p>"
            + self.attempt_rows(records) + export
        )

    def attempt_path(self, ident) -> Path:
        candidates = EvidenceService(self.root, **self.options).paths()
        return operations.find_attempt(ident, candidates)

    def attempt(self, ident) -> tuple[str, str]:
        view = operations.read_attempt(self.root, self.attempt_path(ident), **self.options)
        evaluation = view["evaluation"]
        context = dict(attempt=ident, revision=view["revision"])
        evidence = text_list([item["value"] for item in view["artifacts"]]) if view["artifacts"] else "<p>No files attached.</p>"
        observations = text_list([f'{item["kind"]} · {item["summary"]}' for item in view["observations"]])
        form = self.form(
            "add-evidence", field("artifact", "Existing local file path", placeholder="projects/my-work.md")
            + choices("kind", "Observation type", {"self-note": "Self note", "automated-check": "Automated check"})
            + field("observation", "Observation", multiline=True), "Add evidence", **context)
        checkboxes = "".join(checkbox("outcome", outcome, outcome, checked=outcome in view["outcomeIds"])
                             for outcome in view["assessmentOutcomeIds"])
        scope = self.form("scope-attempt", f'<fieldset><legend>Outcome IDs addressed</legend>{checkboxes}</fieldset>',
                          "Update outcome scope", **context)
        decision = DECISIONS[evaluation["decision"] if evaluation else None]
        reported = ""
        if evaluation:
            reported += text_list([f'{label} · {evaluation[key]}' for key, label in (
                ("evaluatorKind", "Evaluator kind"), ("reviewerLabel", "Reviewer label"),
                ("reviewedAt", "Recorded review date"), ("criteriaSummary", "Criteria summary"),
                ("limitations", "Limitations"))])
            reported += self.form("clear-evaluation", "", "Clear reported evaluation", **context)
        editor = self.form(
            "evaluate", choices("decision", "Decision", {"": "Choose a decision", **{
                key: label for key, label in DECISIONS.items() if key is not None}})
            + choices("evaluator", "Evaluator kind", {"": "Choose evaluator kind", "self": "Self", "human": "Human reviewer"})
            + field("reviewer", "Reviewer label", required=True)
            + field("criteria", "Criteria summary", required=True)
            + field("limits", "Limitations"), "Save reported evaluation", **context)
        source = view["source"]
        return f'Attempt for {view["assessmentId"]}', (
            f'<p>{self.href("assessment/" + view["assessmentId"], "Assessment requirements")}</p>'
            f'<p><code>{esc(ident)}</code> · {esc(view["recordedAt"])}</p>'
            f'<p>Curriculum release {esc(source["releaseId"])}</p>'
            f'<h2>Outcome scope</h2>{scope}'
            f'<h2>Evidence preparation</h2>{evidence}{observations}{form}'
            f'<h2>Reported evaluation</h2><p><strong>{decision}</strong></p>'
            f'<p>Reviewer identity is unverified. Course completion is undetermined.</p>{reported}'
            f'<details><summary>Report an evaluation</summary>{editor}</details>'
        )

    def get(self, route) -> tuple[str, str] | None:
        if route in ("", "catalog", "notes", "evidence"):
            return {"": self.home, "catalog": self.catalog, "notes": self.notes, "evidence": self.evidence}[route]()
        if route.startswith("course/") and COURSE.fullmatch(route[7:]):
            return self.course(route[7:])
        if match := TOPIC.fullmatch(route):
            return self.topic(match["course"], int(match["module"]), int(match["lesson"]))
        if route.startswith("assessment/") and (match := ASSESSMENT.fullmatch(route[11:])):
            return self.assessment(match["course"], match[0])
        if match := ATTEMPT.fullmatch(route):
            return self.attempt(match[1])
        if route.startswith("notes/"):
            encoded = route[6:]
            decoded = unquote(encoded)
            if quote(decoded, safe="") == encoded and "/" not in decoded:
                return self.note(decoded)
        return None

    def post(self, action, form, selected) -> tuple[str, str]:
        if action == "theme":
            if form["theme"] not in THEMES:
                invalid("Choose system, light or dark theme.", "WSB001")
            self.server.theme = form["theme"]
            return "", "Color theme updated."
        if action in ("select", "activity", "link"):
            study = self.study()
            if action == "select":
                route = f'topic/{form["course"]}/{form["module"]}/{form["lesson"]}'
                if not (match := TOPIC.fullmatch(route)):
                    invalid("Choose a topic from the curriculum outline.", "WSB001")
                study.select(match["course"], int(match["module"]), int(match["lesson"]), expected=form["revision"])
                return route, "Current topic saved."
            view = study.resume(include_resource_notice=False)
            current = view["state"]["selection"]
            if current is None:
                invalid("Set a current topic before recording study or linking work.", "WSB001")
            route = topic_route(current["course"], current["module"], current["lesson"])
            if action == "activity":
                study.mark_activity(expected=form["revision"])
                return route, "Study activity recorded."
            study.link_work(relative_artifact(form["artifact"]), expected=form["revision"])
            return route, "Local work linked."
        if action in ("new-note", "edit-note"):
            filename = form["filename"]
            relative = note_path(filename)
            text = form["text"].replace("\r\n", "\n").replace("\r", "\n")
            data = text.encode("utf-8")
            if len(data) > NOTE_BYTES or "\x00" in text:
                invalid("Use plain Markdown text up to 4096 UTF-8 bytes.", "WSB001")
            if action == "new-note":
                operations.create_note(self.root, relative, text=text)
            else:
                raw, previous = read_note(self.root, relative)
                if sha256(raw).hexdigest() != form["revision"]:
                    raise PublicationConflict("This note changed; reopen it before saving.")
                if text != previous.replace("\r\n", "\n").replace("\r", "\n"):
                    if "\r\n" in previous and "\n" not in previous.replace("\r\n", ""):
                        data = text.replace("\n", "\r\n").encode("utf-8")
                    if len(data) > NOTE_BYTES:
                        invalid("Use plain Markdown text up to 4096 UTF-8 bytes.", "WSB001")
                    save_note_at_revision(self.root, relative, raw, data)
            return "notes/" + quote(filename, safe=""), "Note saved."
        if action == "start-attempt":
            result = operations.create_attempt(self.root, form["course"], form["assessment"], **self.options)
            return "attempt/" + result["path"].stem, "New attempt created."
        if action == "export":
            result = operations.export_attempts(self.root, selected, note_path(form["filename"], ".json"),
                                                **self.options)
            return "evidence", f'Exported {result["count"]} attempt record(s) to {result["path"].as_posix()}.'
        update = {}
        ident = form["attempt"]
        if action == "add-evidence":
            update = {"artifact_paths": [form["artifact"]] if form["artifact"] else [],
                      "observations": [(form["kind"], form["observation"])] if form["observation"] else []}
        elif action == "scope-attempt":
            update = {"outcome_ids": selected}
        elif action == "evaluate":
            update = {"evaluation": operations.ReportedEvaluation(
                form["decision"], form["evaluator"], form["reviewer"], form["criteria"], form["limits"])}
        elif action == "clear-evaluation":
            update = {"clear_evaluation": True}
        operations.update_attempt(self.root, self.attempt_path(ident), expected_revision=form["revision"],
                                  **self.options, **update)
        return "attempt/" + ident, "Attempt updated."

    def failure(self, issue, *, draft=None):
        status = HTTPStatus.BAD_REQUEST
        if isinstance(issue, NoteSaveConflict):
            status = HTTPStatus.CONFLICT
            message = f"{issue} Saved copies are in {issue.recovery.as_posix()}. See recovery steps in Notes."
        elif isinstance(issue, PublicationConflict) or getattr(issue, "kind", "") == "conflict":
            status = HTTPStatus.CONFLICT
            message = "A local file changed or already exists. Reopen it before trying again."
        elif isinstance(issue, EvidenceIssue):
            status = HTTPStatus.UNPROCESSABLE_ENTITY
            message = f"{issue} ({issue.code})"
        elif isinstance(issue, PublicationError):
            message = "The selected file or directory could not be used safely. Check the path and try again."
        else:
            status = HTTPStatus.INTERNAL_SERVER_ERROR
            message = "The local operation could not finish. Check that the folder is accessible and try again."
        body = f'<p role="alert">{esc(message)}</p>'
        if draft is not None:
            body += '<p>Copy your draft before reopening the note.</p>' + field(
                "draft", "Unsaved Markdown text", value=draft, multiline=True)
        return status, self.page("Workspace action unavailable", body)
