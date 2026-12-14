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
    "search": ("q", None),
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


def lesson_sequence(course):
    """Every (module number, lesson) pair in outline order."""
    return [(module["number"], lesson)
            for module in course["modules"] for lesson in module["lessons"]]


def adjacent_lesson(course, module_number, lesson_number):
    """(previous, next) (module, lesson) pairs around one topic, either may be None."""
    sequence = lesson_sequence(course)
    for index, (number, lesson) in enumerate(sequence):
        if (number, lesson["ordinal"]) == (module_number, lesson_number):
            previous = sequence[index - 1] if index else None
            following = sequence[index + 1] if index + 1 < len(sequence) else None
            return previous, following
    return None, None


def section_for_route(route: str) -> str:
    """Primary navigation section that owns a route, for aria-current."""
    if route.startswith(("catalog", "course/", "topic/")):
        return "catalog"
    if route.startswith("notes"):
        return "notes"
    if route.startswith(("evidence", "assessment/", "attempt/")):
        return "evidence"
    return "home"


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


def layout(title, body, *, scope="", theme="system", nav="", notice="", footer="") -> str:
    style = f'<link rel="stylesheet" href="{esc(scope)}workspace.css">' if scope else ""
    status = f'<p class="notice" role="status">{esc(notice)}</p>' if notice else ""
    return (
        f'<!doctype html><html lang="en" data-theme="{esc(theme)}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">{style}'
        f'<title>{esc(title)}</title></head><body><a class="skip" href="#main">Skip to content</a>'
        f'{nav}<main id="main" tabindex="-1"><h1>{esc(title)}</h1>{status}{body}</main>{footer}</body></html>'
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

    def _current_selection(self):
        """Selected topic for the header pill; None when unavailable or unset."""
        if "_selection_cache" not in self.__dict__:
            try:
                self._selection_cache = self.study().resume(
                    include_resource_notice=False)["state"]["selection"]
            except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError):
                self._selection_cache = None
        return self._selection_cache

    def _note_names(self) -> list:
        """Sorted valid note filenames in the notes folder (never raises)."""
        names = []
        directory = self.root / "notes"
        try:
            if exists(directory):
                real_directory(directory, "notes folder")
                for candidate in sorted(directory.glob("*.md")):
                    try:
                        safe_file(self.root, note_path(candidate.name))
                    except EvidenceIssue:
                        continue
                    names.append(candidate.name)
        except (EvidenceIssue, OSError, PublicationError):
            return names
        return names

    def _records_safe(self) -> list:
        """Evidence records for counts/recent lists; empty when unavailable."""
        try:
            return self.records()
        except (EvidenceIssue, OSError, PublicationError):
            return []

    def page(self, title, body, section="", *, notice="") -> str:
        scope = self.server.scope
        selection = self._current_selection()
        notes_count = len(self._note_names())
        valid_count = sum(1 for row in self._records_safe()
                          if isinstance(row, dict) and row.get("outcome") == "valid")
        counts = {"notes": notes_count, "evidence": valid_count}
        items = (("home", "", "Home"), ("catalog", "catalog", "Curriculum"),
                 ("notes", "notes", "Notes"), ("evidence", "evidence", "Evidence"))
        links = ""
        for key, path, label in items:
            marker = ' aria-current="page"' if section == key else ""
            count = f'<span class="nav-count">{counts[key]}</span>' if key in counts else ""
            links += (f'<a href="{scope}{esc(path)}" class="nav-link"{marker}>'
                      f'{esc(label)}{count}</a>')
        current = ""
        if selection is not None:
            route = topic_route(selection["course"], selection["module"], selection["lesson"])
            current = (f'<a class="current-pill" href="{scope}{esc(route)}" '
                       f'aria-label="Resume current topic {esc(selection["course"])} '
                       f'module {esc(selection["module"])} lesson {esc(selection["lesson"])}">'
                       '<span class="current-dot" aria-hidden="true"></span>Current '
                       f'<code>{esc(selection["course"])} {esc(selection["module"])}.'
                       f'{esc(selection["lesson"])}</code></a>')
        next_theme = {"system": "light", "light": "dark", "dark": "system"}.get(
            self.server.theme, "light")
        csrf = hidden("csrf", self.server.csrf)
        mobile_links = ""
        for key, path, label in items:
            marker = ' aria-current="page"' if section == key else ""
            mobile_links += (f'<a href="{scope}{esc(path)}" class="nav-link"{marker}>'
                             f'{esc(label)}</a>')
        nav = (
            '<header class="site-header"><div class="header-inner">'
            f'<a class="brand" href="{scope}"><span class="brand-mark" aria-hidden="true">OEE</span>'
            f'<span class="brand-name">Workspace</span>'
            f'<span class="release-badge">{esc(self.server.release)}</span></a>'
            f'<nav aria-label="Workspace" class="primary-nav">{links}</nav>'
            '<div class="header-actions">'
            f'{current}'
            f'<form method="post" action="{scope}search" class="jump-form" role="search">{csrf}'
            '<label class="visually-hidden" for="workspace-search">Search the Workspace</label>'
            '<input id="workspace-search" name="q" type="search" maxlength="120" required '
            'placeholder="Jump to a course, lesson, note…">'
            '<button type="submit" class="btn-secondary">Jump</button></form>'
            f'<form method="post" action="{scope}theme" class="theme-form">{csrf}'
            f'{hidden("theme", next_theme)}'
            f'<button type="submit" class="btn-secondary" title="Color theme: {esc(THEMES.get(self.server.theme, self.server.theme))}" '
            f'aria-label="Color theme: {esc(THEMES.get(self.server.theme, self.server.theme))}. '
            f'Switch to {esc(THEMES[next_theme])}.">Theme: {esc(THEMES.get(self.server.theme, self.server.theme))}</button></form>'
            '<details class="mobile-menu"><summary>Menu</summary>'
            f'<nav aria-label="Workspace mobile" class="mobile-nav">{mobile_links}{current}</nav>'
            '</details>'
            '</div></div></header>'
        )
        footer = (
            '<footer class="site-footer"><div class="footer-inner">'
            f'<span>Folder <code>{esc(self.root)}</code></span><span aria-hidden="true">·</span>'
            f'<span>Curriculum release <code>{esc(self.server.release)}</code></span>'
            '<span class="footer-note">Local offline workspace · Records study activity and reported '
            'evaluations; does not grade work or issue certificates.</span>'
            '</div></footer>'
        )
        return layout(title, body, scope=scope, theme=self.server.theme, nav=nav,
                      notice=notice, footer=footer)

    def study(self) -> StudyWorkspace:
        return StudyWorkspace(self.root, **self.options)

    def source_link(self, identity, location, label) -> str:
        path = quote(location["path"], safe="/")
        url = f'https://github.com/{identity["repository"]}/blob/{identity["originCommit"]}/{path}'
        return external(f'{url}#L{location["line"]}', label)

    def home(self) -> tuple[str, str]:
        view = self.study().resume(include_resource_notice=False)
        selection = view["state"]["selection"]
        records = [row for row in self._records_safe()
                   if isinstance(row, dict) and row.get("outcome") == "valid"]
        note_names = self._note_names()
        stats = (
            '<div class="stats" aria-label="Workspace activity summary">'
            f'<a class="stat" href="{self.server.scope}catalog"><strong>{len(view["state"].get("activity", []))}</strong>'
            '<span>topics recorded</span></a>'
            f'<a class="stat" href="{self.server.scope}notes"><strong>{len(note_names)}</strong>'
            '<span>notes</span></a>'
            f'<a class="stat" href="{self.server.scope}evidence"><strong>{len(records)}</strong>'
            '<span>valid attempts</span></a>'
            '</div>'
        )
        if selection is None:
            entries = "".join(
                f'<li>{esc(row["programTitle"])} · '
                f'{self.href("course/" + row["course"], row["course"] + " " + row["courseTitle"])}</li>'
                for row in view["startingCourses"]
            )
            resume = ('<section class="panel" aria-labelledby="start-heading">'
                      '<h2 id="start-heading">Where to start</h2>'
                      '<p>Each link opens the first published course in a program.</p>'
                      '<ul class="link-list">' + entries + '</ul></section>')
            assessment = ""
        else:
            topic = view["topic"]
            lesson = topic["lesson"]["title"]
            route = topic_route(selection["course"], selection["module"], selection["lesson"])
            source = view["state"]["source"]
            resources = self.topic_resource_view(selection, source)
            recorded = selection in view["state"]["activity"]
            chip = ('<span class="chip chip-success">Activity recorded</span>' if recorded
                    else '<span class="chip">Activity unrecorded</span>')
            resume = ('<section class="panel resume-panel" aria-labelledby="resume-heading">'
                      '<div class="panel-head"><h2 id="resume-heading">Resume study</h2>'
                      f'<span class="chip chip-accent">{esc(topic["course"])}</span>{chip}</div>'
                      f'<p class="muted">{esc(topic["course"])} · {esc(topic["module"])}</p>'
                      f'{paragraph(resources["notice"])}')
            if not recorded:
                resume += "<p>Study activity is still unrecorded for this topic.</p>"
            resume += ('<p class="actions">'
                       f'<a class="btn btn-primary" href="{self.server.scope}{esc(route)}">'
                       f'Resume {esc(lesson)}</a>')
            if recorded and topic["nextLesson"] is not None:
                module, following = topic["nextLesson"]
                next_route = topic_route(selection["course"], module, following["ordinal"])
                resume += (f'<a class="btn btn-secondary" href="{self.server.scope}{esc(next_route)}">'
                           f'Next: {esc(following["title"])}</a>')
            resume += (f'<a class="btn btn-secondary" href="{self.server.scope}course/'
                       f'{esc(selection["course"])}">View course outline</a></p></section>')
            assessment = self.assessment_next_action(selection["course"], source)
        if note_names:
            recent_notes = "".join(
                f'<li>{self.href("notes/" + quote(name, safe=""), name)}</li>'
                for name in note_names[:4])
            notes_panel = ('<section class="panel" aria-labelledby="recent-notes-heading">'
                           '<div class="panel-head"><h2 id="recent-notes-heading">Recent notes</h2></div>'
                           f'<ul class="link-list">{recent_notes}</ul>'
                           f'<p>{self.href("notes", "View all notes")}</p></section>')
        else:
            notes_panel = ('<section class="panel" aria-labelledby="recent-notes-heading">'
                           '<h2 id="recent-notes-heading">Recent notes</h2>'
                           '<p class="muted">No notes yet. Create your first note in '
                           f'{self.href("notes", "Notes")}.</p></section>')
        if records:
            recent_attempts = "".join(
                f'<li>{self.href("attempt/" + row["attemptId"], row["assessmentId"] + " · " + row["attemptId"][:8])} '
                f'<span class="chip">{esc(DECISIONS[row["review"]["decision"]])}</span></li>'
                for row in reversed(records[-3:]))
            attempts_panel = ('<section class="panel" aria-labelledby="recent-attempts-heading">'
                              '<h2 id="recent-attempts-heading">Recent evidence attempts</h2>'
                              f'<ul class="link-list">{recent_attempts}</ul>'
                              f'<p>{self.href("evidence", "Open Evidence")}</p></section>')
        else:
            attempts_panel = ('<section class="panel" aria-labelledby="recent-attempts-heading">'
                              '<h2 id="recent-attempts-heading">Recent evidence attempts</h2>'
                              '<p class="muted">No valid attempts yet. Open a course assessment '
                              f'to start one via {self.href("evidence", "Evidence")}.</p></section>')
        settings = self.form("theme", choices("theme", "Color theme", THEMES, self.server.theme),
                             "Apply theme")
        return "Your Workspace", (
            '<div class="home-grid"><div class="home-main">'
            + stats + resume + assessment
            + '</div><aside class="home-side">'
            + notes_panel + attempts_panel
            + '<details class="panel settings-panel"><summary>Workspace settings</summary>'
            f'<p>Folder <code>{esc(self.root)}</code></p>'
            f'<p>Curriculum release <code>{esc(self.server.release)}</code></p>'
            f'<p>Manifest SHA-256 <code>{esc(self.server.selection["source"]["manifestSha256"])}</code></p>'
            f'{settings}'
            '<p>Return to the launcher to open or create another folder.</p>'
            f'{self.form("stop", "", "Stop Workspace")}</details>'
            '</aside></div>'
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
            return ('<section class="panel" aria-labelledby="assessment-work-heading">'
                    '<h2 id="assessment-work-heading">Assessment work</h2>'
                    '<p>No required assessments for this course.</p></section>')
        outstanding = {ident for outcome in active["outcomes"]
                       for ident in outcome["outstandingAssessmentIds"]}
        for row in active["assessments"]:
            ident = row["assessmentId"]
            route = "assessment/" + ident
            if not row["attempts"]:
                return ('<section class="panel" aria-labelledby="assessment-work-heading">'
                        '<h2 id="assessment-work-heading">Assessment work</h2><p>'
                        f'{self.href(route, f"Read {ident} requirements")}. '
                        "No valid attempt recorded for this release.</p></section>")
            if ident in outstanding:
                return ('<section class="panel" aria-labelledby="assessment-work-heading">'
                        '<h2 id="assessment-work-heading">Assessment work</h2><p>'
                        f'{self.href(route, f"Review {ident} attempts")}. '
                        "Some required outcomes still have no reported evaluation.</p></section>")
        return ('<section class="panel" aria-labelledby="assessment-work-heading">'
                '<h2 id="assessment-work-heading">Assessment work</h2><p>'
                f'{self.href("course/" + code, "Review course assessments")}. '
                "The required outcome decisions have been recorded.</p></section>")

    def unavailable_assessment_status(self) -> str:
        return ('<section class="panel" aria-labelledby="assessment-work-heading">'
                '<h2 id="assessment-work-heading">Assessment work</h2>'
                "<p>Assessment status is unavailable. "
                f'{self.href("evidence", "Open evidence records")}.</p></section>')

    def catalog(self, program_key=None) -> tuple[str, str] | None:
        document = self.study().catalog()
        programs = document["programs"] if isinstance(document.get("programs"), list) else []
        if program_key is not None:
            programs = [program for program in programs
                        if str(program.get("code", "")).lower() == program_key]
            if not programs:
                return None
        all_programs = document["programs"] if isinstance(document.get("programs"), list) else []
        total = sum(len(program.get("courses", [])) for program in all_programs
                    if isinstance(program, dict))
        all_marker = ' aria-current="page"' if program_key is None else ""
        pills = ['<nav class="filter-pills" aria-label="Filter by program">'
                 f'<a href="{self.server.scope}catalog" class="filter-pill"{all_marker}>'
                 f'All programs <span class="chip">{total}</span></a>']
        for program in all_programs:
            if not isinstance(program, dict):
                continue
            key = str(program.get("code", "")).lower()
            marker = ' aria-current="page"' if program_key == key else ""
            pills.append(
                f'<a href="{self.server.scope}catalog/{esc(key)}" class="filter-pill"{marker}>'
                f'{esc(program.get("title", key))} '
                f'<span class="chip">{len(program.get("courses", []))}</span></a>')
        pills.append("</nav>")
        body = ["".join(pills),
                '<p class="lead">Browse the signed curriculum. Pick a program, then a course '
                'to see its outline and lessons.</p>']
        for program in programs:
            courses = "".join(
                f'<li class="course-card"><a class="course-link" href="{self.server.scope}course/'
                f'{esc(course["code"])}"><span class="course-code">{esc(course["code"])}</span>'
                f'<span>{esc(course["title"])}</span></a>'
                f'<span class="chip">{esc(course["membership"].capitalize())}</span></li>'
                for course in program["courses"]
            )
            body.append(
                f'<section class="panel program-section" id="program-{esc(str(program.get("code", "")).lower())}">'
                f'<div class="panel-head"><h2>{esc(program["title"])}</h2>'
                f'<span class="chip">{len(program["courses"])} courses</span></div>'
                f'<ol class="course-list">{courses}</ol></section>')
        return "Curriculum", "".join(body)

    def breadcrumbs(self, *items) -> str:
        """Nav trail; items are (href or None, label), the last is the current page."""
        entries = []
        for href, label in items:
            if href is None:
                entries.append(f'<li><span aria-current="page">{esc(label)}</span></li>')
            else:
                entries.append(f'<li><a href="{self.server.scope}{esc(href)}">{esc(label)}</a></li>')
        return ('<nav aria-label="Breadcrumb" class="breadcrumb"><ol>'
                + "".join(entries) + "</ol></nav>")

    def course_sidebar(self, code, course, state, current=None) -> str:
        """Outline navigation with recorded-activity progress (course and topic pages)."""
        activity = {(entry["course"], entry["module"], entry["lesson"])
                    for entry in state["activity"]}
        selection = state["selection"]
        selected = ((selection["course"], selection["module"], selection["lesson"])
                    if selection and selection["course"] == code else None)
        work_counts = {}
        for entry in state["work"]:
            locator = entry["topic"]
            if locator["course"] == code:
                key = (locator["module"], locator["lesson"])
                work_counts[key] = work_counts.get(key, 0) + 1
        sequence = lesson_sequence(course)
        recorded = sum(1 for number, lesson in sequence
                       if (code, number, lesson["ordinal"]) in activity)
        modules = []
        for position, module in enumerate(course["modules"]):
            open_module = position == 0 or (current is not None and current[0] == module["number"]) \
                or (selected is not None and selected[1] == module["number"])
            lessons = []
            for lesson in module["lessons"]:
                key = (module["number"], lesson["ordinal"])
                is_current = current == key
                marker = ' aria-current="page"' if is_current else ""
                item = (f'<li class="lesson-item{" is-current" if is_current else ""}">'
                        f'<a class="lesson-link" href="{self.server.scope}'
                        f'{esc(topic_route(code, *key))}"{marker}>'
                        f'{esc(lesson["title"])}</a>')
                if (code, *key) in activity:
                    item += ('<span class="marker-done" aria-hidden="true">✓</span>'
                             '<span class="visually-hidden">(activity recorded)</span>')
                if selected == (code, *key):
                    item += '<span class="chip chip-accent">Current</span>'
                if work_counts.get(key):
                    item += f'<span class="chip">{work_counts[key]} linked</span>'
                lessons.append(item + "</li>")
            modules.append(
                f'<details class="sidebar-module"{" open" if open_module else ""}>'
                f'<summary>{esc(module["title"])}<span class="chip">{len(module["lessons"])}</span></summary>'
                f'<ol class="sidebar-lessons">{"".join(lessons)}</ol></details>')
        return (
            '<aside class="outline-sidebar"><div class="panel sidebar-panel">'
            '<h2 id="outline-heading">Course outline</h2>'
            f'<progress class="activity-progress" value="{recorded}" max="{max(len(sequence), 1)}" '
            f'aria-label="{recorded} of {len(sequence)} topics with recorded activity"></progress>'
            f'<p class="muted">{recorded} of {len(sequence)} topics with recorded activity</p>'
            f'<nav aria-label="{esc(code)} outline">{"".join(modules)}</nav>'
            '</div></aside>'
        )

    def course(self, code: str) -> tuple[str, str]:
        view = self.study().outline(code)
        course, state = view["course"], view["state"]
        metadata = " · ".join(course[key].capitalize() for key in ("membership", "type", "status"))
        prerequisites = []
        recorded = {item["course"] for item in state["activity"]}
        for prerequisite in course["prerequisites"]:
            activity = "Activity recorded" if prerequisite in recorded else "No activity recorded"
            prerequisites.append(f'<li>{self.href("course/" + prerequisite, prerequisite)} · {activity}</li>')
        work = {}
        for entry in state["work"]:
            locator = entry["topic"]
            if locator["course"] == code:
                key = locator["module"], locator["lesson"]
                work.setdefault(key, []).append(entry["path"])
        linked = []
        for module in course["modules"]:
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
        chips = "".join(f'<span class="chip">{esc(part)}</span>' for part in metadata.split(" · "))
        overview = (
            '<section class="panel" aria-labelledby="overview-heading">'
            '<div class="panel-head"><h2 id="overview-heading">Overview</h2>'
            f'<p class="chip-row">{chips}</p></div>'
            + paragraph(course.get("duration"), "muted") + paragraph(course.get("workload"), "muted")
            + f'<p>{self.source_link(state["source"], course["location"], "Canonical course source")}</p>'
            + '<h3>Prerequisites</h3>' + paragraph(course["prerequisiteText"], "verbatim")
            + (f'<ul class="link-list">{"".join(prerequisites)}</ul>'
               '<p class="muted">Recorded study activity is a preparation advisory.</p>'
               if prerequisites else "")
            + '</section>'
        )
        linked_panel = (
            '<section class="panel" aria-labelledby="linked-work-heading">'
            '<h2 id="linked-work-heading">Linked course work</h2>'
            + (f'<ul class="link-list">{"".join(linked)}</ul>' if linked
               else '<p class="muted">No local work linked to this course yet.</p>')
            + '</section>'
        )
        assessments_panel = (
            '<section class="panel" aria-labelledby="assessments-heading">'
            '<h2 id="assessments-heading">Required assessments</h2>'
            + (f'<ul class="link-list">{assessments}</ul>' if assessments
               else '<p class="muted">No required assessments for this course.</p>')
            + '</section>'
        )
        return f'{code} · {course["title"]}', (
            self.breadcrumbs(("catalog", "Curriculum"), (None, f'{code} · {course["title"]}'))
            + '<div class="split-layout">' + self.course_sidebar(code, course, state)
            + '<div class="split-main">' + overview + linked_panel + assessments_panel
            + '</div></div>'
        )

    def topic(self, code: str, module_number: int, lesson_number: int) -> tuple[str, str]:
        view = self.study().outline(code, (module_number, lesson_number))
        course, state, revision = view["course"], view["state"], view["revision"]
        module, lesson = view["topic"]
        locator = {"course": code, "courseSha256": course["courseSha256"],
                   "module": module_number, "lesson": lesson_number}
        previous, following = adjacent_lesson(course, module_number, lesson_number)

        def nav_link(pair, label, empty):
            if pair is None:
                return f'<span class="muted">{esc(empty)}</span>'
            number, other = pair
            route = topic_route(code, number, other["ordinal"])
            return (f'<a class="btn btn-secondary" href="{self.server.scope}{esc(route)}">'
                    f'{esc(label)}: {esc(other["title"])}</a>')

        top_bar = ('<nav class="lesson-nav" aria-label="Lesson navigation">'
                   + nav_link(previous, "Previous", "First topic in course")
                   + nav_link(following, "Next in the outline", "Last topic in course")
                   + '</nav>')
        bottom_bar = ('<nav class="lesson-nav lesson-nav-bottom" aria-label="More lesson navigation">'
                      + nav_link(previous, "Previous", "First topic in course")
                      + nav_link(following, "Next", "Last topic in course")
                      + '</nav>')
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
        objective = (
            '<section class="panel" aria-labelledby="objective-heading">'
            '<div class="panel-head"><h2 id="objective-heading">Objective</h2>'
            f'<span class="chip">{esc(module["title"])}</span></div>'
            f'<p>{self.source_link(state["source"], lesson["location"], "Canonical topic source")}</p>'
            f'{paragraph(lesson.get("objective", "See the canonical topic source."), "verbatim")}'
            '</section>'
        )
        resources_panel = (
            '<section class="panel" aria-labelledby="resources-heading">'
            '<h2 id="resources-heading">Optional study resources</h2>'
            f'{self.resources(locator, state["source"])}</section>'
        )
        study_panel = (
            '<section class="panel" aria-labelledby="study-work-heading">'
            '<h2 id="study-work-heading">Study and local work</h2>'
            f'{actions}'
            + (text_list(work) if work else '<p class="muted">No local work linked to this topic.</p>')
            + f'<p>{self.href("notes", "Open study notes")}</p></section>'
        )
        return lesson["title"], (
            self.breadcrumbs(("catalog", "Curriculum"),
                             ("course/" + code, f'{code} · {course["title"]}'),
                             (None, lesson["title"]))
            + '<div class="split-layout">'
            + self.course_sidebar(code, course, state, current=(module_number, lesson_number))
            + '<div class="split-main">' + top_bar + objective + resources_panel
            + study_panel + bottom_bar + '</div></div>'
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
                f'<article class="resource-card"><h3>{esc(item["title"])}</h3>{paragraph(identity)}'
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
        try:
            work = self.study().resume(include_resource_notice=False)["state"].get("work", [])
        except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError, AttributeError):
            work = []
        if not isinstance(work, list):
            work = []
        paths = []
        for name in self._note_names():
            linked = [entry["topic"] for entry in work
                      if isinstance(entry, dict) and entry.get("path") == f"notes/{name}"]
            chip = ""
            if linked:
                topic = linked[0]
                chip = (f' <span class="chip chip-accent">Linked to {esc(topic.get("course", ""))} '
                        f'{esc(topic.get("module", ""))}.{esc(topic.get("lesson", ""))}</span>')
            paths.append(
                f'<li class="note-row">{self.href("notes/" + quote(name, safe=""), name)}{chip}</li>')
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
        listing = (
            '<section class="panel" aria-labelledby="notes-list-heading">'
            '<h2 id="notes-list-heading">Your notes</h2>'
            '<p class="muted">These notes are saved in your local notes folder. Use a local text '
            'editor for larger or nested notes.</p>'
            + (f'<ul class="note-list">{"".join(paths)}</ul>' if paths
               else '<p class="muted">No notes in this folder yet.</p>')
            + '</section>'
        )
        new_note = (
            '<section class="panel" aria-labelledby="new-note-heading">'
            '<h2 id="new-note-heading">New note</h2>' + form + '</section>'
        )
        return "Study notes", listing + recovery + new_note

    def note(self, filename) -> tuple[str, str]:
        raw, content = read_note(self.root, note_path(filename))
        form = self.form("edit-note", field("text", "Markdown text",
                                          value=content, multiline=True),
                         "Save note", filename=filename, revision=sha256(raw).hexdigest())
        return filename, (
            f'<p>{self.href("notes", "All study notes")}</p>'
            f'<section class="panel" aria-labelledby="note-editor-heading">'
            f'<h2 id="note-editor-heading">Edit note</h2>{form}</section>'
        )

    def assessment(self, code, ident) -> tuple[str, str]:
        view = operations.read_assessment_requirements(self.root, code, ident, **self.options)
        body = [self.breadcrumbs(("catalog", "Curriculum"),
                                  ("course/" + code, code),
                                  (None, f"Assessment {ident}")),
                f'<p>{self.href("course/" + code, "Course outline and assessments")}</p>']
        for key in ("work", "criteria", "evidence"):
            heading = f"{key}-heading"
            value = view[key]
            rendered = text_list(value) if isinstance(value, list) else paragraph(value, "verbatim")
            body.append(
                f'<section class="panel" aria-labelledby="{heading}">'
                f'<h2 id="{heading}">{key.capitalize()}</h2>{rendered}</section>')
        outcomes = "".join(f'<li><code>{esc(outcome)}</code></li>' for outcome in view["outcomeIds"])
        body.append(
            '<section class="panel" aria-labelledby="outcome-ids-heading">'
            '<h2 id="outcome-ids-heading">Outcome IDs</h2>'
            f'<ul class="outcome-list">{outcomes}</ul></section>')
        if view["applicability"] == "manual-resolution-required":
            excerpts = "".join(self.source_excerpt(row, row["path"]) for row in view["documents"])
            body.append(
                '<section class="panel" aria-labelledby="manual-review-heading">'
                '<h2 id="manual-review-heading">Manual review required</h2>'
                + paragraph(view["interpretationNotice"], "notice") + excerpts + '</section>')
        else:
            excerpts = "".join(self.source_excerpt(row, row["kind"].replace("-", " ").capitalize())
                               for row in view["reviewedRequirements"])
            body.append(
                '<section class="panel" aria-labelledby="reviewed-requirements-heading">'
                '<h2 id="reviewed-requirements-heading">Reviewed source requirements</h2>'
                + excerpts + '</section>')
        if view["optionalPractice"]:
            excerpts = "".join(self.source_excerpt(row, "Optional practice")
                               for row in view["optionalPractice"])
            body.append(
                '<section class="panel" aria-labelledby="optional-practice-heading">'
                '<h2 id="optional-practice-heading">Optional practice</h2>' + excerpts + '</section>')
        body.append(
            '<section class="panel" aria-labelledby="attempts-heading">'
            '<h2 id="attempts-heading">Attempts</h2>'
            + self.attempt_rows(self.records(ident))
            + self.form("start-attempt", "", "Start a new attempt", course=code, assessment=ident)
            + '</section>')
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
                chip_class = "chip chip-success" if row["review"]["decision"] == "met" else "chip"
                entries.append(f'<li class="attempt-row">{link} <span class="{chip_class}">{esc(decision)}</span></li>')
            else:
                entry = row["record"] or "Attempt"
                report = "; ".join(f'{item["code"]} {item["message"]}' for item in row["findings"])
                release = row["releaseId"]
                history = (paragraph(f"Recorded for release {release}. The original source is unavailable in this session.")
                           if release and release != self.server.release else "")
                entries.append(
                    f'<li class="attempt-row attempt-row-issue"><code>{esc(entry)}</code>'
                    f'<span class="chip chip-error">Validation issue</span>{history}{paragraph(report)}</li>')
        return (f'<ul class="attempt-list">{"".join(entries)}</ul>' if entries
                else '<p class="muted">No matching attempts recorded.</p>')

    EVIDENCE_FILTERS = ("all", "valid", "issues", "unevaluated", "met")

    def evidence(self, filter_mode="all") -> tuple[str, str] | None:
        if filter_mode not in self.EVIDENCE_FILTERS:
            return None
        records = self.records()
        eligible = [row for row in records if row["outcome"] == "valid"]

        def decision(row):
            return (row.get("review") or {}).get("decision")

        counts = {
            "all": len(records),
            "valid": len(eligible),
            "issues": len(records) - len(eligible),
            "unevaluated": sum(1 for row in eligible if decision(row) is None),
            "met": sum(1 for row in eligible if decision(row) == "met"),
        }
        filtered = {
            "all": records,
            "valid": eligible,
            "issues": [row for row in records if row["outcome"] != "valid"],
            "unevaluated": [row for row in eligible if decision(row) is None],
            "met": [row for row in eligible if decision(row) == "met"],
        }[filter_mode]
        labels = {"all": "All", "valid": "Valid", "issues": "Issues",
                  "unevaluated": "Unevaluated", "met": "Reported met"}
        tabs = ['<nav class="filter-pills" aria-label="Filter evidence records">']
        for mode in self.EVIDENCE_FILTERS:
            href = "evidence" if mode == "all" else f"evidence/{mode}"
            marker = ' aria-current="page"' if filter_mode == mode else ""
            tabs.append(
                f'<a href="{self.server.scope}{href}" class="filter-pill"{marker}>'
                f'{labels[mode]} <span class="chip">{counts[mode]}</span></a>')
        tabs.append("</nav>")
        export = ""
        if eligible:
            checks = "".join(checkbox("attempt", row["attemptId"],
                                     f'{row["assessmentId"]} · {row["attemptId"]}') for row in eligible)
            export = ('<section class="panel" aria-labelledby="export-heading">'
                      '<h2 id="export-heading">Export selected attempts</h2>' + self.form(
                "export", f'<p>Creates a new local JSON file in exports with the selected records. '
                f'{esc(operations.EXPORT_PRIVACY_NOTICE)}</p>'
                f'<fieldset><legend>Select attempts to include</legend>{checks}</fieldset>'
                + field("filename", "Export filename", required=True, placeholder="evidence.json"),
                "Write local JSON export") + '</section>')
        listing = (
            '<section class="panel">'
            "<p>Attempt records show evidence preparation and reported evaluations. "
            "Course completion is undetermined. Reviewer identity is unverified.</p>"
            + self.attempt_rows(filtered) + '</section>'
        )
        return "Evidence", "".join(tabs) + listing + export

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
        meta = (
            '<section class="panel" aria-labelledby="attempt-meta-heading">'
            '<h2 id="attempt-meta-heading" class="visually-hidden">Attempt record</h2>'
            f'<p><code>{esc(ident)}</code> · {esc(view["recordedAt"])}</p>'
            f'<p>Curriculum release {esc(source["releaseId"])}</p></section>'
        )
        scope_panel = (
            '<section class="panel" aria-labelledby="outcome-scope-heading">'
            '<h2 id="outcome-scope-heading">Outcome scope</h2>' + scope + '</section>'
        )
        evidence_panel = (
            '<section class="panel" aria-labelledby="evidence-prep-heading">'
            '<h2 id="evidence-prep-heading">Evidence preparation</h2>'
            f'{evidence}{observations}{form}</section>'
        )
        evaluation_panel = (
            '<section class="panel" aria-labelledby="reported-evaluation-heading">'
            '<h2 id="reported-evaluation-heading">Reported evaluation</h2>'
            f'<p><strong>{esc(decision)}</strong></p>'
            '<p>Reviewer identity is unverified. Course completion is undetermined.</p>'
            f'{reported}<details><summary>Report an evaluation</summary>{editor}</details></section>'
        )
        return f'Attempt for {view["assessmentId"]}', (
            self.breadcrumbs(("evidence", "Evidence"),
                             ("assessment/" + view["assessmentId"],
                              f'Assessment {view["assessmentId"]}'),
                             (None, f'Attempt {ident[:8]}'))
            + f'<p>{self.href("assessment/" + view["assessmentId"], "Assessment requirements")}</p>'
            + meta + scope_panel + evidence_panel + evaluation_panel
        )

    def search(self, encoded_term) -> tuple[str, str] | None:
        if "/" in encoded_term:
            return None
        term = unquote(encoded_term)
        if quote(term, safe="") != encoded_term or not term.strip() or len(term) > 120:
            return None
        query = term.strip().casefold()
        groups = []

        def add_group(heading, items):
            if items:
                groups.append(
                    f'<section class="panel" aria-labelledby="search-{esc(heading.lower())}-heading">'
                    f'<div class="panel-head"><h2 id="search-{esc(heading.lower())}-heading">{esc(heading)}</h2>'
                    f'<span class="chip">{len(items)}</span></div>'
                    f'<ul class="search-list">{"".join(items)}</ul></section>')

        document = self.study().catalog()
        programs = document.get("programs") if isinstance(document, dict) else None
        course_rows = []
        if isinstance(programs, list):
            for program in programs:
                if isinstance(program, dict):
                    for course in program.get("courses", []) if isinstance(program.get("courses"), list) else []:
                        course_rows.append((course, program.get("title", "")))
        course_items = [
            f'<li class="search-row"><a href="{self.server.scope}course/{esc(course["code"])}">'
            f'<code>{esc(course["code"])}</code> {esc(course["title"])}</a>'
            f'<span class="muted">{esc(program_title)}</span><span class="chip">Course</span></li>'
            for course, program_title in course_rows
            if query in course["code"].casefold() or query in course["title"].casefold()
        ]
        add_group("Courses", course_items[:20])

        topic_items = []
        try:
            outlines = self.study().courses()
        except (EvidenceIssue, OSError, PublicationError):
            outlines = {}
        if isinstance(outlines, dict):
            for course_row, _title in course_rows:
                code = course_row["code"]
                outline = outlines.get(code)
                if not isinstance(outline, dict) or not isinstance(outline.get("modules"), list):
                    continue
                for module in outline["modules"]:
                    for lesson in module.get("lessons", []) if isinstance(module.get("lessons"), list) else []:
                        locator = f'{code} {module["number"]}.{lesson["ordinal"]}'
                        if query in locator.casefold() or query in lesson["title"].casefold():
                            topic_items.append(
                                f'<li class="search-row"><a href="{self.server.scope}'
                                f'{esc(topic_route(code, module["number"], lesson["ordinal"]))}">'
                                f'{esc(locator)} · {esc(lesson["title"])}</a>'
                                f'<span class="muted">{esc(module["title"])}</span>'
                                '<span class="chip">Topic</span></li>')
                if len(topic_items) >= 20:
                    break
        add_group("Topics", topic_items[:20])

        assessment_items = []
        wanted = {course["code"] for course, _t in course_rows
                  if query in course["code"].casefold() or query in course["title"].casefold()}
        match = re.search(r"[A-Z]{2,6}[1-9][0-9]*", term.upper())
        if match:
            wanted.add(match[0])
        for code in sorted(wanted):
            try:
                source = operations.read_course(self.root, code, **self.options)
            except (EvidenceIssue, OSError, PublicationError):
                continue
            for ident, value in source.get("assessments", {}).items():
                if query in ident.casefold():
                    chip = "Required" if value.get("required") else "Optional"
                    assessment_items.append(
                        f'<li class="search-row"><a href="{self.server.scope}assessment/{esc(ident)}">'
                        f'{esc(ident)} · Requirements</a>'
                        f'<span class="muted">{esc(code)}</span>'
                        f'<span class="chip">{chip}</span></li>')
        add_group("Assessments", assessment_items[:20])

        note_items = []
        for name in self._note_names():
            content_match = False
            if query not in name.casefold():
                try:
                    _raw, content = read_note(self.root, note_path(name))
                    content_match = query in content.casefold()
                except (EvidenceIssue, OSError, PublicationError):
                    continue
            if query in name.casefold() or content_match:
                note_items.append(
                    f'<li class="search-row"><a href="{self.server.scope}notes/{quote(name, safe="")}">'
                    f'{esc(name)}</a>'
                    + ('<span class="muted">text match</span>' if content_match else "")
                    + '<span class="chip">Note</span></li>')
        add_group("Notes", note_items[:20])

        attempt_items = []
        for row in self._records_safe():
            if not isinstance(row, dict):
                continue
            haystack = f'{row.get("assessmentId", "")} {row.get("attemptId", "")}'.casefold()
            if query not in haystack:
                continue
            if row.get("outcome") == "valid" and row.get("attemptId"):
                attempt_items.append(
                    f'<li class="search-row"><a href="{self.server.scope}attempt/{esc(row["attemptId"])}">'
                    f'{esc(row.get("assessmentId", "Attempt"))} · {esc(str(row["attemptId"])[:8])}</a>'
                    '<span class="chip">Attempt</span></li>')
            else:
                attempt_items.append(
                    f'<li class="search-row"><a href="{self.server.scope}evidence">'
                    f'{esc(row.get("assessmentId", "Attempt"))} record</a>'
                    '<span class="chip chip-error">Validation issue</span></li>')
        add_group("Attempts", attempt_items[:20])

        if not groups:
            groups = [
                '<section class="panel"><h2>No results</h2>'
                f'<p>No matches for <code>{esc(term.strip())}</code>. Try a course code such as '
                '<code>SEF1</code>, words from a lesson title, a note name, or an attempt ID.</p>'
                f'<p>{self.href("catalog", "Browse the Curriculum")}</p></section>'
            ]
        return "Search", (
            f'<p class="lead">Results for <strong>{esc(term.strip())}</strong>. '
            'Use the search box above to jump somewhere else.</p>' + "".join(groups))

    def get(self, route) -> tuple[str, str] | None:
        def done(result, section):
            return None if result is None else (*result, section)

        if route == "":
            return done(self.home(), "home")
        if route == "catalog":
            return done(self.catalog(), "catalog")
        if route.startswith("catalog/"):
            key = route[8:]
            if re.fullmatch(r"[a-z]{2,6}", key):
                return done(self.catalog(key), "catalog")
            return None
        if route == "notes":
            return done(self.notes(), "notes")
        if route == "evidence":
            return done(self.evidence(), "evidence")
        if route.startswith("evidence/"):
            mode = route[9:]
            if mode in self.EVIDENCE_FILTERS:
                return done(self.evidence(mode), "evidence")
            return None
        if route.startswith("search/"):
            return done(self.search(route[7:]), "")
        if route.startswith("course/") and COURSE.fullmatch(route[7:]):
            return done(self.course(route[7:]), "catalog")
        if match := TOPIC.fullmatch(route):
            return done(self.topic(match["course"], int(match["module"]), int(match["lesson"])), "catalog")
        if route.startswith("assessment/") and (match := ASSESSMENT.fullmatch(route[11:])):
            return done(self.assessment(match["course"], match[0]), "evidence")
        if match := ATTEMPT.fullmatch(route):
            return done(self.attempt(match[1]), "evidence")
        if route.startswith("notes/"):
            encoded = route[6:]
            decoded = unquote(encoded)
            if quote(decoded, safe="") == encoded and "/" not in decoded:
                return done(self.note(decoded), "notes")
        return None

    def post(self, action, form, selected) -> tuple[str, str]:
        if action == "search":
            term = form["q"].strip()
            if not term:
                return "catalog", "Enter something to search for."
            if len(term) > 120:
                invalid("Keep the search within 120 characters.", "WSB001")
            return "search/" + quote(term, safe=""), ""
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
