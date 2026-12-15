"""Server-rendered views for one verified, authenticated learner session.

The Figma Make views use the local stylesheet's Tailwind utilities and
oee-* classes. Keep presentation in workspace.css so the browser can apply
it under the session's same-origin stylesheet policy. Server routes and
forms handle navigation and edits. Native disclosures and popovers handle
the menu and course outline without JavaScript; workspace.js only swaps
server-rendered pages in place as progressive enhancement.
"""
import copy
from datetime import datetime
from hashlib import sha256
from html import escape
from http import HTTPStatus
from pathlib import Path
import re
from urllib.parse import quote, unquote, urlsplit

from .collab import (
    GUEST_ROLES, GUEST_ROLE_ORDER, CollabError, MAX_CHAT_CHARS, MAX_CHAT_MESSAGES,
    MAX_INVITE_HOURS, MAX_PARTICIPANTS, MIN_INVITE_HOURS, MIN_PARTICIPANTS,
    resolve_relay_url,
)

from . import operations
from .evidence import COURSE, EvidenceIssue, EvidenceService, invalid, relative_artifact, safe_file
from .local import (
    NOTE_RECOVERY, NoteSaveConflict, PublicationConflict, PublicationError,
    exists, real_directory, save_note_at_revision,
)
from .study import StudyWorkspace

NOTE_BYTES = 4096
THEMES = {"system": "System", "light": "Light", "dark": "Dark"}
THEME_ORDER = ("system", "light", "dark")
DECISIONS = {"met": "Reported met", "not-met": "Reported not met",
             "insufficient": "Reported insufficient", None: "Unevaluated"}
# Validated evidence records by (root, lock digest, evidence fingerprint);
# see Browser._records_cache_key. One browser session serves one folder.
_RECORDS_CACHE: dict = {}
# Program summaries from the design prototype's PROGRAMS seed data; the signed
# navigation document carries no summary text for its programs.
PROGRAM_SUMMARIES = {
    "SEF": "Core computing systems, discrete structures, programming discipline, and data structures.",
    "APP": "Reliable web, client, API, and persistent application design under real operational constraints.",
    "SYS": "Operating systems, concurrency, networking, storage internals, and fault-tolerant infrastructure.",
    "AI": "Statistical learning, evaluation methodology, model deployment, and safety boundaries.",
    "SEC": "Threat modeling, cryptography practice, memory and web security, and verification.",
}
EXPORT_PRIVACY_NOTICE = operations.EXPORT_PRIVACY_NOTICE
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
    "catalog-filter": ("q", None),
    "notes-filter": ("q", None),
    "collab-start": ("participants expiry_hours", None),
    "collab-approve": ("participant role", None),
    "collab-reject": ("participant", None),
    "collab-role": ("participant role", None),
    "collab-remove": ("participant", None),
    "collab-invite": ("expiry_hours", None),
    "collab-revoke": ("digest", None),
    "collab-chat": ("text", None),
    "collab-end": ("", None),
}
COURSE_SEGMENT = "(?P<course>" + COURSE.pattern.removesuffix(r"\Z") + ")"
ASSESSMENT = re.compile(COURSE_SEGMENT + r"-AS[1-9][0-9]*")
TOPIC = re.compile(r"topic/" + COURSE_SEGMENT + r"/(?P<module>[1-9][0-9]{0,5})/(?P<lesson>[1-9][0-9]{0,5})")
ATTEMPT = re.compile(r"attempt/([a-f0-9-]{36})")

def esc(value) -> str:
    return escape(str(value), quote=True)


def decision_label(decision) -> str:
    return DECISIONS.get(decision, "Unevaluated")


def icon(name, size=15, cls="") -> str:
    """SVG icon ported from the prototype's Icons.tsx (same paths/attrs)."""
    inner = _ICON_INNER[name]
    attrs = (f'width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
             f'stroke="currentColor" stroke-width="1.9" stroke-linecap="round" '
             f'stroke-linejoin="round" aria-hidden="true"')
    if cls:
        attrs += f' class="{esc(cls)}"'
    return f"<svg {attrs}>{inner}</svg>"


_ICON_INNER = {
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/>',
    "book": ('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/>'
             '<path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'),
    "notes": ('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
              '<path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/>'),
    "evidence": ('<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>'
                 '<path d="m9 12 2 2 4-4"/>'),
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "chevron-down": '<path d="m6 9 6 6 6-6"/>',
    "arrow-left": '<path d="M19 12H5"/><path d="m12 19-7-7 7-7"/>',
    "arrow-right": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "external": ('<path d="M15 3h6v6"/><path d="M10 14 21 3"/>'
                 '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'),
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "link": ('<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
             '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>'),
    "download": ('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>'
                 '<path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>'),
    "sun": ('<circle cx="12" cy="12" r="4"/>'
            '<path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2'
            'M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>'),
    "moon": '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
    "monitor": '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8m-4-4v4"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "x": '<path d="M18 6 6 18M6 6l12 12"/>',
    "sidebar": '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 8v4m0 4h.01"/>',
    "folder": '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
}


def external(url, label, *, cls="", icon_size=0, online=True) -> str:
    """External (online) anchor following the prototype's link attributes."""
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or re.search(r"[\s\\\x00-\x1f\x7f]", url)):
            return ""
    except ValueError:
        return ""
    cls_attr = f' class="{esc(cls)}"' if cls else ""
    online_html = '<span class="text-[11px] oee-muted">(online)</span>' if online else ""
    icon_html = icon("external", icon_size) if icon_size else ""
    return (f'<a href="{esc(url)}"{cls_attr} target="_blank" '
            f'rel="noreferrer noopener external">{esc(label)}{online_html}{icon_html}</a>')


def hidden(name, value) -> str:
    return f'<input type="hidden" name="{name}" value="{esc(value)}">'


def field(name, label, *, value="", required=False, placeholder="", multiline=False,
          label_class="", control_class="", rows=8) -> str:
    """Labelled control with prototype classes; defaults keep the plain form."""
    flags = " required" if required else ""
    label_attr = f' class="{esc(label_class)}"' if label_class else ""
    control_attr = f' class="{esc(control_class)}"' if control_class else ""
    if multiline:
        control = (f'<textarea name="{name}" placeholder="{esc(placeholder)}"{flags}{control_attr} '
                   f'rows="{rows}">\n{esc(value)}</textarea>')
    else:
        control = (f'<input name="{name}" placeholder="{esc(placeholder)}"{flags}{control_attr} '
                   f'value="{esc(value)}">')
    return f'<label{label_attr}>{esc(label)}{control}</label>'


def choices(name, label, options, selected=None, *, label_class="", control_class="") -> str:
    entries = "".join(f'<option value="{esc(key)}"{" selected" if key == selected else ""}>'
                      f'{esc(text)}</option>' for key, text in options.items())
    label_attr = f' class="{esc(label_class)}"' if label_class else ""
    control_attr = f' class="{esc(control_class)}"' if control_class else ""
    return f'<label{label_attr}>{esc(label)}<select name="{name}"{control_attr}>{entries}</select></label>'


def checkbox(name, value, label, *, checked=False, input_class="", label_class="inline-flex items-center gap-1.5 py-1 text-xs font-mono cursor-pointer") -> str:
    flags = " checked" if checked else ""
    cls_attr = f' class="{esc(input_class)}"' if input_class else ""
    return (f'<label class="{esc(label_class)}"><input type="checkbox" name="{name}" '
            f'value="{esc(value)}"{flags}{cls_attr}> <span>{esc(label)}</span></label>')


def topic_route(course, module, lesson) -> str:
    return f"topic/{course}/{module}/{lesson}"


def decode_path_term(encoded_term) -> str | None:
    """Decode a search/filter path segment (same rules as quick_jump terms).

    The decoded term is only matched against text and escaped into messages,
    never used as a filesystem path, so an encoded slash is harmless.
    """
    if "/" in encoded_term:
        return None
    term = unquote(encoded_term)
    if quote(term, safe="") != encoded_term or not term.strip() or len(term) > 120:
        return None
    return term.strip()


def matches_tokens(term, text) -> bool:
    """Every whitespace-separated token of term appears in text (case-insensitive)."""
    folded = str(text).casefold()
    return all(token in folded for token in term.casefold().split())


_MD_PROTECT_RE = re.compile(
    r"`([^`]+)`|<((?:[a-z][a-z0-9+.-]*):[^>\s]+)>", re.IGNORECASE)
_MD_LINK_RE = re.compile(
    r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_MD_ITEM_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def _md_emphasis(text):
    """Emphasis spans in already-escaped text."""
    text = re.sub(r"\*\*\*([^*]+)\*\*\*", r"<strong><em>\1</em></strong>", text)
    text = re.sub(r"\*\*((?:[^*]|\*(?!\*))+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![A-Za-z0-9_])__((?:[^_]|_(?!_))+?)__(?![A-Za-z0-9_])",
                  r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![A-Za-z0-9_*])\*([^*\s](?:[^*]*[^*\s])?)\*(?![A-Za-z0-9_*])",
                  r"<em>\1</em>", text)
    text = re.sub(r"(?<![A-Za-z0-9_])_([^_\s](?:[^_]*[^_\s])?)_(?![A-Za-z0-9_])",
                  r"<em>\1</em>", text)
    return re.sub(r"~~([^~]+)~~", r"<del>\1</del>", text)


def _md_link_ok(url):
    """Only absolute http/https/mailto links become anchors (offline-safe)."""
    if re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return False
    try:
        parsed = urlsplit(url)
    except ValueError:
        return False
    if parsed.scheme in ("http", "https"):
        return bool(parsed.hostname) and parsed.username is None
    return parsed.scheme == "mailto" and bool(parsed.path)


def _md_inline(text):
    """Inline Markdown (code spans, links, emphasis); all input escaped.

    Code spans/autolinks are placeholder-protected first so emphasis can
    wrap across them (e.g. **bold `code` text**) and inside link labels.
    """
    protected = []

    def stash(html):
        protected.append(html)
        return f"\x00{len(protected) - 1}\x00"

    def protect(match):
        code, auto = match.groups()
        if code is not None:
            return stash(f"<code>{esc(code)}</code>")
        return stash(f'<a href="{esc(auto)}" target="_blank" '
                     f'rel="noreferrer noopener external">{esc(auto)}</a>'
                     if _md_link_ok(auto) else esc(match.group(0)))

    def link(match):
        alt, _image_url, label, url = match.groups()
        if alt is not None:
            return alt
        if not _md_link_ok(url):
            return label
        return (f'<a href="{url}" target="_blank" '
                f'rel="noreferrer noopener external">{label}</a>')

    text = _MD_PROTECT_RE.sub(protect, text.replace("\x00", " "))
    rendered = _md_emphasis(_MD_LINK_RE.sub(link, esc(text)))
    return re.sub(r"\x00(\d+)\x00", lambda match: protected[int(match.group(1))],
                  rendered)


def _md_table_cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _md_table_aligns(line):
    """Column alignments if line is a table separator row, else None."""
    aligns = []
    for cell in _md_table_cells(line):
        if not re.fullmatch(r":?-+:?", cell):
            return None
        aligns.append("c" if cell.startswith(":") and cell.endswith(":")
                      else "r" if cell.endswith(":") else "")
    return aligns or None


def _md_table(header, rows, aligns):
    def cell(tag, text, index):
        align = aligns[index] if index < len(aligns) else ""
        cls = ' class="oee-md-c"' if align == "c" else \
            ' class="oee-md-r"' if align == "r" else ""
        return f"<{tag}{cls}>{_md_inline(text)}</{tag}>"

    head = "".join(cell("th", text, i) for i, text in enumerate(header))
    body = "".join("<tr>" + "".join(
        cell("td", (row + [""] * len(header))[i], i) for i in range(len(header)))
        + "</tr>" for row in rows)
    return ('<div class="oee-md-table"><table><thead><tr>' + head + "</tr></thead>"
            + (f"<tbody>{body}</tbody>" if body else "") + "</table></div>")


def _md_list(lines, start):
    """Render one list block (nested by indent); returns (html, next index)."""
    entries = []  # (indent, ordered, number, text)
    i = start
    while i < len(lines):
        match = _MD_ITEM_RE.match(lines[i])
        if match:
            marker = match.group(2)
            entries.append((len(match.group(1).expandtabs(4)), marker[0].isdigit(),
                            int(marker[:-1]) if marker[0].isdigit() else 0,
                            match.group(3).strip()))
            i += 1
        elif entries and lines[i][:1] in (" ", "\t") and lines[i].strip():
            indent, ordered, number, text = entries[-1]
            entries[-1] = (indent, ordered, number,
                           (text + " " + lines[i].strip()).strip())
            i += 1
        else:
            break

    def render(pos, indent):
        ordered = entries[pos][1]
        tag = "ol" if ordered else "ul"
        start_attr = f' start="{entries[pos][2]}"' if ordered and entries[pos][2] != 1 else ""
        items = []
        while pos < len(entries) and entries[pos][0] == indent and entries[pos][1] == ordered:
            text = entries[pos][3]
            pos += 1
            child = ""
            while pos < len(entries) and entries[pos][0] > indent:
                nested, pos = render(pos, entries[pos][0])
                child += nested
            check = re.match(r"\[([ xX])\]\s+(.*)", text)
            if check:
                glyph = "☑" if check.group(1).lower() == "x" else "☐"
                text_html = (f'<span class="oee-md-check" aria-hidden="true">{glyph}</span>'
                             + _md_inline(check.group(2)))
            else:
                text_html = _md_inline(text)
            items.append(f"<li>{text_html}{child}</li>")
        return f"<{tag}{start_attr}>" + "".join(items) + f"</{tag}>", pos

    html, pos = render(0, entries[0][0])
    while pos < len(entries):
        more, pos = render(pos, entries[pos][0])
        html += more
    return html, i


def _md_blocks(lines):
    """Block Markdown (headings, lists, tables, quotes, fences) to HTML."""
    blocks, paragraph, i = [], [], 0

    def flush():
        if paragraph:
            blocks.append("<p>" + _md_inline(" ".join(paragraph)) + "</p>")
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
            blocks.append("<pre><code>" + esc("\n".join(code)) + "</code></pre>")
            continue
        heading = re.match(r"(#{1,6})\s+(.*?)\s*#*\s*$", stripped)
        if heading:
            flush()
            level = len(heading.group(1))
            blocks.append(f"<h{level}>{_md_inline(heading.group(2))}</h{level}>")
            i += 1
            continue
        if re.fullmatch(r"([-*_])(\s*\1){2,}", stripped):
            flush()
            blocks.append("<hr>")
            i += 1
            continue
        if stripped.startswith(">"):
            flush()
            quoted = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quoted.append(re.sub(r"^\s*>+\s?", "", lines[i]))
                i += 1
            blocks.append(f"<blockquote>{_md_blocks(quoted)}</blockquote>")
            continue
        aligns = _md_table_aligns(lines[i + 1]) \
            if "|" in line and i + 1 < len(lines) else None
        if aligns:
            flush()
            header, rows = _md_table_cells(line), []
            i += 2
            while i < len(lines) and lines[i].strip() and "|" in lines[i]:
                rows.append(_md_table_cells(lines[i]))
                i += 1
            blocks.append(_md_table(header, rows, aligns))
            continue
        if _MD_ITEM_RE.match(line):
            flush()
            html, i = _md_list(lines, i)
            blocks.append(html)
            continue
        paragraph.append(stripped)
        i += 1
    flush()
    return "".join(blocks)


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


def same_topic(a, b) -> bool:
    return a is not None and b is not None and (a["course"], a["module"], a["lesson"]) == (b["course"], b["module"], b["lesson"])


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
    icon = (f'<link rel="icon" href="{esc(scope)}favicon.ico" sizes="16x16 32x32 48x48">'
            '<meta name="color-scheme" content="light dark">')
    if nav:
        status = (f'<div role="status" class="oee-notice oee-status mb-4 text-sm">'
                  f'<span>{esc(notice)}</span></div>'
                  if notice else "")
        script = (f'<script src="{esc(scope)}workspace.js" defer></script>'
                  if scope else "")
        loading = ('<div id="oee-loading" class="oee-loading" role="status" '
                   'aria-live="polite" hidden>'
                   '<span class="oee-loading-pill">'
                   '<span class="oee-loading-spinner" aria-hidden="true"></span>'
                   '<span id="oee-loading-label">Loading&hellip;</span></span></div>'
                   if scope else "")
        progress = ('<div id="oee-nav-progress" class="oee-nav-progress" '
                    'aria-hidden="true" hidden>'
                    '<span class="oee-nav-progress-bar"></span></div>'
                    if scope else "")
        announcer = ('<div id="oee-announcer" class="oee-sr-only" role="status" '
                     'aria-live="polite"></div>' if scope else "")
        return (
            f'<!doctype html><html lang="en" data-theme="{esc(theme)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">{style}{icon}{script}'
            f'<title>{esc(title)}</title></head><body>'
            f'<div class="min-h-dvh flex flex-col">'
            f'<a class="skip-link" href="#main">Skip to content</a>{loading}{progress}{announcer}'
            f'{nav}'
            f'<main id="main" tabindex="-1" class="flex-1 w-full max-w-[78rem] mx-auto px-3 sm:px-5 py-4 sm:py-5">'
            f'{status}{body}</main>{footer}</div></body></html>'
        )
    return (
        f'<!doctype html><html lang="en" data-theme="{esc(theme)}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">{style}{icon}'
        f'<title>{esc(title)}</title></head><body><a class="skip-link" href="#main">Skip to content</a>'
        f'<main id="main" tabindex="-1" class="flex-1 w-full max-w-[78rem] mx-auto px-3 sm:px-5 py-4 sm:py-5">'
        f'{body}</main></body></html>'
    )


def month_day(value) -> str:
    return str(value or "")[:10]


class Browser:
    def __init__(self, server):
        self.server = server
        self.root = server.root
        self.options = {"lock": server.selection["lock"], "store": server.selection["store"]}

    def href(self, path, label) -> str:
        return f'<a href="{self.server.scope}{esc(path)}">{esc(label)}</a>'

    def form(self, action, contents, label, **fields) -> str:
        """POST form whose submit button carries the prototype's oee-btn classes."""
        return self.form_button(action, contents, esc(label), "oee-btn", "", **fields)

    def form_button(self, action, contents, button_html, button_class="", button_attrs="",
                    form_attrs="", **fields) -> str:
        cls_attr = f' class="{esc(button_class)}"' if button_class else ""
        button = f'<button{cls_attr}{button_attrs}>{button_html}</button>'
        return self.post_form(action, contents + button, form_attrs, **fields)

    def post_form(self, action, contents, form_attrs="", **fields) -> str:
        prefix = hidden("csrf", self.server.csrf) + "".join(hidden(k, v) for k, v in fields.items())
        return (f'<form method="post" action="{self.server.scope}{esc(action)}"{form_attrs}>'
                f'{prefix}{contents}</form>')

    def _current_selection(self):
        """Selected topic for the header pill; None when unavailable or unset."""
        if "_selection_cache" not in self.__dict__:
            try:
                self._selection_cache = self.study().resume(
                    include_resource_notice=False)["state"]["selection"]
            except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError, AttributeError):
                self._selection_cache = None
        return self._selection_cache

    def _note_names(self) -> list:
        """Sorted valid note filenames in the notes folder (never raises)."""
        if "_note_names_cache" in self.__dict__:
            return self._note_names_cache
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
            pass
        self._note_names_cache = names
        return names

    def _records_cache_key(self):
        """Fingerprint of every evidence record file plus the curriculum lock.

        Status validation re-reads and re-validates each record, so the
        header counts paid for it on every render. Any record write,
        edit, addition, or removal changes the fingerprint; a lock change
        changes the digest. Unreadable inputs simply skip the cache.
        """
        try:
            lock_digest = sha256(Path(self.options["lock"]).read_bytes()).hexdigest()
        except (OSError, TypeError, KeyError):
            return None
        directory = self.root / "evidence"
        try:
            found = []
            for path in directory.rglob("*.json"):
                try:
                    stamp = path.lstat()
                    found.append((str(path.relative_to(directory)), stamp.st_size,
                                  stamp.st_mtime_ns))
                except OSError:
                    found.append((str(path.relative_to(directory)), -1, -1))
            entries = tuple(sorted(found))
        except OSError:
            return None
        return (str(self.root), lock_digest, entries)

    def _records_safe(self) -> list:
        """Evidence records for counts/recent lists; empty when unavailable."""
        if "_records_cache" not in self.__dict__:
            cache_key = self._records_cache_key()
            if cache_key is not None and cache_key in _RECORDS_CACHE:
                self._records_cache = copy.deepcopy(_RECORDS_CACHE[cache_key])
            else:
                try:
                    records = self.records()
                except (EvidenceIssue, OSError, PublicationError):
                    records = []
                    cache_key = None
                if cache_key is not None:
                    if len(_RECORDS_CACHE) >= 4:
                        _RECORDS_CACHE.clear()
                    _RECORDS_CACHE[cache_key] = copy.deepcopy(records)
                self._records_cache = records
        return self._records_cache

    def page(self, title, body, section="", *, notice="") -> str:
        """WorkspaceShell: sticky header, main column and compact footer."""
        scope = self.server.scope
        selection = self._current_selection()
        counts = {"notes": len(self._note_names()), "evidence": len(self._records_safe())}
        items = (("home", icon("home", 14), "", "Home"),
                 ("catalog", icon("book", 14), "catalog", "Curriculum"),
                 ("notes", icon("notes", 14), "notes", "Notes"),
                 ("evidence", icon("evidence", 14), "evidence", "Evidence"))

        links = ""
        mobile_links = ""
        for key, glyph, path, label in items:
            active = section == key
            marker = ' aria-current="page"' if active else ""
            count_html = ""
            if key in counts:
                count_html = (f'<span class="oee-count font-mono text-[11px] tabular-nums px-1 rounded-md">'
                              f'{counts[key]}</span>')
            links += (f'<a href="{scope}{esc(path)}" class="oee-nav inline-flex items-center gap-1.5 px-2.5 py-1.5 '
                      f'rounded-md text-[0.84rem] font-medium cursor-pointer border transition-colors"'
                      f'{marker}>{glyph}<span>{esc(label)}</span>{count_html}</a>')
            mobile_count = (f'<span class="font-mono text-xs tabular-nums">{counts[key]}</span>'
                            if key in counts else "")
            mobile_links += (
                f'<a href="{scope}{esc(path)}" class="flex items-center justify-between px-2.5 py-2 '
                f'rounded-md text-sm font-medium border cursor-pointer oee-mobile-link"{marker}>'
                f'<span class="inline-flex items-center gap-1.5">{glyph}{esc(label)}</span>{mobile_count}</a>')
        current = ""
        mobile_current = ""
        if selection is not None:
            route = topic_route(selection["course"], selection["module"], selection["lesson"])
            label_code = f'{selection["course"]} {selection["module"]}.{selection["lesson"]}'
            current = (
                f'<a href="{scope}{esc(route)}" title="Jump to current study topic" '
                f'aria-label="Resume current topic {esc(label_code)}" '
                f'class="hidden lg:inline-flex items-center gap-1.5 px-2 py-1 rounded-md border text-xs '
                f'cursor-pointer transition-colors hover:bg-[var(--surface-hover)] oee-subtle oee-text">'
                f'<span class="w-1.5 h-1.5 rounded-md oee-dot"></span>'
                f'<span class="oee-muted">Current</span>'
                f'<span class="font-mono font-semibold tabular-nums">{esc(label_code)}</span></a>')
            mobile_current = (
                f'<a href="{scope}{esc(route)}" class="w-full flex items-center justify-between px-2.5 py-1.5 '
                f'rounded-md border text-xs cursor-pointer oee-current">'
                f'<span>Resume current topic</span>'
                f'<span class="font-mono font-semibold">{esc(label_code)}</span></a>')
        theme_label = THEMES.get(self.server.theme, self.server.theme)
        next_theme = THEME_ORDER[(THEME_ORDER.index(self.server.theme) + 1) % len(THEME_ORDER)] \
            if self.server.theme in THEMES else "light"
        theme_icon = {"light": icon("sun", 14), "dark": icon("moon", 14)}.get(
            self.server.theme, icon("monitor", 14))
        csrf = hidden("csrf", self.server.csrf)
        nav = (
            '<header class="sticky top-0 z-30 border-b oee-surface">'
            '<div class="oee-topbar max-w-[78rem] mx-auto px-3 sm:px-5 h-12 flex items-center gap-2">'
            f'<a href="{scope}" class="flex items-center gap-2 px-1.5 py-1 rounded-md text-left cursor-pointer '
            'border-0 bg-transparent hover:bg-[var(--surface-subtle)] transition-colors oee-text">'
            '<svg class="oee-logo w-6 h-6 shrink-0" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
            '<path class="oee-logo-front" d="M2.5 22.5V16h6v-5h6v-5h6v16.5Z"/>'
            '<path class="oee-logo-top" d="M2.5 16h6v2.6h-6zM8.5 11h6v2.6h-6zM14.5 6h6v2.6h-6z"/></svg>'
            '<span class="font-semibold text-sm tracking-tight whitespace-nowrap">Workspace</span>'
            '<span class="hidden xl:inline-block font-mono text-[11px] px-1.5 py-0.5 rounded-md border oee-subtle oee-muted">'
            f'{esc(self.server.release)}</span></a>'
            f'<nav aria-label="Workspace" class="hidden md:flex items-center gap-0.5 ml-2">{links}</nav>'
            '<div class="ml-auto flex items-center gap-1.5">'
            f'{current}'
            f'<a href="{scope}search" aria-label="Quick jump to course, topic, note, or attempt" '
            'class="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-md border text-xs cursor-pointer '
            'transition-colors hover:bg-[var(--surface-subtle)] oee-surface oee-muted">'
            f'{icon("search", 13)}<span class="hidden sm:inline">Jump</span></a>'
            f'<form method="post" action="{scope}theme">{csrf}{hidden("theme", next_theme)}'
            '<button type="submit" class="inline-flex items-center gap-1.5 h-8 px-2 rounded-md border text-xs '
            'cursor-pointer transition-colors hover:bg-[var(--surface-subtle)] oee-surface oee-text" '
            f'aria-label="Color theme: {esc(theme_label)}. Click to switch." title="Theme: {esc(theme_label)}">'
            f'{theme_icon}<span class="hidden sm:inline font-medium">{esc(theme_label)}</span></button></form>'
            '</div></div>'
            '<details class="md:hidden oee-menu">'
            '<summary aria-label="Navigation menu" class="inline-flex items-center justify-center w-8 h-8 '
            'rounded-md border cursor-pointer [&::-webkit-details-marker]:hidden oee-surface oee-text">'
            f'{icon("menu", 16)}{icon("x", 16)}</summary>'
            '<div class="md:hidden border-t px-3 py-2 space-y-1.5 oee-surface">'
            f'<nav aria-label="Workspace mobile" class="grid grid-cols-2 gap-1.5">{mobile_links}</nav>'
            f'{mobile_current}'
            '</div></details>'
            '</header>'
        )
        footer = (
            '<footer class="border-t mt-auto oee-surface">'
            '<div class="max-w-[78rem] mx-auto px-3 sm:px-5 py-2.5 flex flex-wrap items-center justify-between '
            'gap-x-4 gap-y-1 text-xs oee-muted">'
            '<div class="inline-flex items-center gap-2 min-w-0">'
            f'{icon("folder", 13)}<code class="font-mono truncate">{esc(self.root)}</code><span>·</span>'
            f'<span class="font-mono">release {esc(self.server.release)}</span></div>'
            '<p class="m-0">Local offline workspace · Records study activity and reported evaluations; does not '
            'grade work or issue certificates.</p>'
            '</div></footer>'
        )
        return layout(title, body, scope=scope, theme=self.server.theme, nav=nav,
                      notice=notice, footer=footer)

    def _collaboration_snapshot(self):
        manager = getattr(self.server, "collaboration", None)
        return manager.snapshot() if manager is not None else None

    def _collab_manager(self, options=None):
        ensure = getattr(self.server, "ensure_collaboration", None)
        if callable(ensure):
            return ensure(options)
        manager = getattr(self.server, "collaboration", None)
        if manager is None:
            invalid("Start collaboration before using this panel.", "WSB001")
        return manager

    def _note_lesson_view(self, code, module_number, lesson_number, state, lesson):
        """Offer this topic to lesson following (WS-I29, WSC-009).

        Recording is synchronous and cheap; the verified-release snapshot
        is built later on the manager's own thread, so topic renders —
        prefetches included — never wait on the relay or the release read.
        """
        manager = getattr(self.server, "collaboration", None)
        if manager is None:
            return
        source = state.get("source") or {}
        focus = {
            "releaseId": source.get("releaseId", ""),
            "manifestSha256": source.get("manifestSha256", ""),
            "course": code, "module": module_number, "lesson": lesson_number,
        }
        if not focus["releaseId"] or not focus["manifestSha256"]:
            return

        def build():
            result = self.study().lesson_snapshot(code, module_number, lesson_number)
            return result["snapshot"] if result else None

        manager.note_lesson_view(focus, lesson.get("title", ""), build)

    @staticmethod
    def _collab_int(value, label, low, high):
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            invalid(f"Choose a numeric {label}.", "WSB001")
        if not low <= number <= high:
            invalid(f"{label.capitalize()} must be between {low} and {high}.", "WSB001")
        return number

    @staticmethod
    def _collab_labels(*groups):
        """Display labels unique within the panel: duplicates gain (2), (3)…"""
        counts, labels = {}, {}
        for group in groups:
            for row in group:
                name = str(row.get("displayName") or "Guest")
                key = name.casefold()
                counts[key] = counts.get(key, 0) + 1
                suffix = f" ({counts[key]})" if counts[key] > 1 else ""
                labels[row.get("participantId", "")] = name + suffix
        return labels

    @staticmethod
    def _collab_when(ms) -> str:
        try:
            return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M")
        except (OSError, OverflowError, TypeError, ValueError):
            return ""

    def collaboration_summary(self) -> str:
        """Compact Home panel linking to the full collaboration panel."""
        scope = self.server.scope
        snapshot = self._collaboration_snapshot()
        if snapshot is None or snapshot["status"] in ("idle", "ended"):
            detail = "No session is running. Your local study stays offline until you start one."
            chip = ""
        elif snapshot["status"] == "ready":
            pending = len(snapshot["pending"])
            detail = (f"Room {snapshot['roomId']} is live at the configured relay. "
                      f"{pending} request(s) waiting for your decision.")
            chip = (f'<span class="oee-chip">{pending} waiting</span>' if pending else "")
        elif snapshot["status"] == "starting":
            detail, chip = "The room is being created at the relay…", ""
        else:
            detail, chip = "Collaboration is unavailable; local study is unaffected.", ""
        return ('<section class="oee-panel p-4 space-y-2" aria-labelledby="collaboration-home-heading">'
                '<div class="flex flex-wrap items-center justify-between gap-2">'
                '<h2 id="collaboration-home-heading" class="text-sm font-bold m-0">Study together</h2>'
                + chip + '</div>'
                f'<p class="text-xs m-0 oee-muted">{esc(detail)}</p>'
                f'<div><a class="oee-btn oee-btn-secondary text-xs" href="{scope}collaboration">'
                'Open collaboration panel</a></div></section>')

    def collaboration(self) -> tuple[str, str]:
        """Host collaboration panel: invites, approval queue, participants."""
        scope = self.server.scope
        snapshot = self._collaboration_snapshot()
        options = getattr(self.server, "collab_options", None) or {}
        default_participants = options.get("participants", 12)
        default_expiry = options.get("expiry_hours", 24)
        try:
            relay_url = resolve_relay_url(options.get("relay"))
        except CollabError:
            relay_url = "configured relay"
        if snapshot is not None:
            relay_url = snapshot.get("relayUrl") or relay_url
        disclosure = (
            '<p class="oee-notice text-xs m-0">The relay operator can read chat and shared '
            'lesson content in this phase. Guests cannot open your local Workspace, notes, '
            'study state or evidence.</p>')

        def start_form():
            return (
                '<section class="oee-panel p-4 space-y-3" aria-labelledby="collab-start-heading">'
                '<h2 id="collab-start-heading" class="text-sm font-bold m-0">Start a session</h2>'
                f'<p class="text-xs m-0 oee-muted">Guests connect only to the relay at '
                f'<code class="oee-code-inline break-all">{esc(relay_url)}</code>. '
                'Starting opens one outbound connection; nothing is published yet.</p>'
                + self.post_form(
                    "collab-start",
                    field("participants",
                          f"Participant limit ({MIN_PARTICIPANTS}–{MAX_PARTICIPANTS})",
                          value=str(default_participants),
                          required=True, label_class="block text-xs font-semibold",
                          control_class="mt-1 w-full px-2.5 py-1.5 text-xs font-mono")
                    + field("expiry_hours",
                            f"First invitation expiry in hours ({MIN_INVITE_HOURS}–{MAX_INVITE_HOURS})",
                            value=str(default_expiry), required=True,
                            label_class="block text-xs font-semibold",
                            control_class="mt-1 w-full px-2.5 py-1.5 text-xs font-mono")
                    + '<div><button type="submit" class="oee-btn">Start collaboration</button></div>',
                    form_attrs=' class="space-y-3"')
                + '</section>')

        status = snapshot["status"] if snapshot else "idle"
        if snapshot is None or status in ("idle", "ended", "unavailable"):
            alert = ""
            if status == "unavailable":
                alert = (f'<p role="alert" class="oee-alert text-sm m-0">Collaboration is '
                         f'unavailable: {esc(snapshot.get("error") or "the relay could not be reached.")} '
                         'Your local workspace is unaffected.</p>')
            ended = ('<p class="text-sm m-0 oee-muted">The previous room has ended.</p>'
                     if status == "ended" else "")
            body = ('<div class="space-y-4"><div><h1 class="text-2xl font-bold m-0">Collaboration</h1>'
                    f'<p class="text-xs m-0 mt-1 oee-muted">Study together through a relay, '
                    f'on your invitation only.</p></div>{alert}{ended}{disclosure}{start_form()}</div>')
            return "Collaboration", body

        if status == "starting":
            body = ('<div class="space-y-4" data-collab-panel><div><h1 class="text-2xl font-bold m-0">Collaboration</h1>'
                    '<p role="status" class="text-sm m-0 mt-1 oee-muted">Creating the room at the '
                    'relay…</p></div>' + disclosure
                    + f'<p class="text-sm m-0"><a href="{scope}collaboration">Refresh panel</a></p></div>')
            return "Collaboration", body

        pending = snapshot["pending"]
        participants = snapshot["participants"]
        labels = self._collab_labels(pending, participants)
        invite_rows = ""
        for invite in snapshot["invites"]:
            expires = self._collab_when(invite.get("expiresAt"))
            invite_rows += (
                '<div class="p-3 rounded-md border space-y-2 oee-subtle">'
                f'<label class="block text-xs font-semibold">Invitation link'
                f'{" (expires " + esc(expires) + ")" if expires else ""}'
                f'<input readonly value="{esc(invite.get("url", ""))}" '
                'class="mt-1 w-full px-2.5 py-1.5 text-xs font-mono" '
                'aria-label="Invitation link; copy it privately"></label>'
                + self.form_button(
                    "collab-revoke", "", "Revoke invitation", "oee-btn oee-btn-danger text-xs",
                    ' aria-label="Revoke this invitation"',
                    digest=invite.get("digest", ""))
                + '</div>')
        if not invite_rows:
            invite_rows = '<p class="text-xs m-0 oee-muted">No active invitations.</p>'
        invites_panel = (
            '<section class="oee-panel p-4 space-y-3" aria-labelledby="collab-invites-heading">'
            '<h2 id="collab-invites-heading" class="text-sm font-bold m-0">Invitations</h2>'
            f'<p class="text-xs m-0 oee-muted">Room <code class="oee-code-inline break-all">'
            f'{esc(snapshot["roomId"])}</code> at <code class="oee-code-inline break-all">'
            f'{esc(relay_url)}</code>. Share each link privately; a link alone never '
            'admits a guest without your approval below.</p>'
            + invite_rows
            + self.post_form(
                "collab-invite",
                field("expiry_hours",
                      f"New invitation expiry in hours ({MIN_INVITE_HOURS}–{MAX_INVITE_HOURS})",
                      value="24",
                      required=True, label_class="block text-xs font-semibold",
                      control_class="mt-1 w-full px-2.5 py-1.5 text-xs font-mono")
                + '<div><button type="submit" class="oee-btn oee-btn-secondary">Create invitation</button></div>',
                form_attrs=' class="space-y-2"')
            + '</section>')

        def fingerprint(row):
            value = str(row.get("publicKeyFingerprint") or "")
            if not value:
                return '<span class="oee-muted">No fingerprint supplied</span>'
            return (f'<code class="oee-code-inline break-all text-[11px]">{esc(value)}</code>')

        def role_select(row, label):
            current = row.get("role") if row.get("role") in GUEST_ROLES else "viewer"
            options = "".join(
                f'<option value="{esc(role)}"{" selected" if current == role else ""}>'
                f'{esc(role.capitalize())}</option>' for role in GUEST_ROLE_ORDER)
            return ('<label class="block text-xs font-semibold">Role'
                    f'<select name="role" aria-label="Role for {esc(label)}" '
                    f'class="mt-1 w-full px-2.5 py-1.5 text-xs">{options}</select></label>')

        pending_rows = ""
        for row in pending:
            label = labels.get(row["participantId"], row.get("displayName") or "Guest")
            requested = self._collab_when(row.get("requestedAt"))
            pending_rows += (
                '<li class="p-3 rounded-md border space-y-2 oee-subtle">'
                '<div class="flex flex-wrap items-center gap-2">'
                f'<span class="text-sm font-semibold">{esc(label)}</span>'
                '<span class="oee-chip">Waiting</span>'
                + (f'<span class="text-[11px] oee-muted">requested {esc(requested)}</span>'
                   if requested else "")
                + '</div>'
                f'<div class="text-[11px]">Key fingerprint: {fingerprint(row)}</div>'
                + self.form_button(
                    "collab-approve", role_select(row, label),
                    icon("check", 13) + "<span>Approve</span>", "oee-btn",
                    f' aria-label="Approve {esc(label)}"',
                    participant=row["participantId"])
                + self.form_button(
                    "collab-reject", "", "Reject", "oee-btn oee-btn-secondary",
                    f' aria-label="Reject {esc(label)}"',
                    participant=row["participantId"])
                + '</li>')
        if not pending_rows:
            pending_rows = ('<li class="text-xs oee-muted">No one is waiting. New '
                            'requests appear here while this panel is open.</li>')
        pending_panel = (
            '<section class="oee-panel p-4 space-y-3" aria-labelledby="collab-queue-heading">'
            '<h2 id="collab-queue-heading" class="text-sm font-bold m-0">'
            f'Approval queue ({len(pending)})</h2>'
            f'<ul class="list-none m-0 p-0 space-y-2">{pending_rows}</ul></section>')

        people_rows = (
            '<li class="p-3 rounded-md border space-y-2 oee-subtle">'
            '<div class="flex flex-wrap items-center gap-2">'
            '<span class="text-sm font-semibold">You</span>'
            '<span class="oee-chip oee-chip-accent">Host</span></div>'
            '<div class="text-[11px]">Key fingerprint: '
            '<span class="oee-muted">this device</span></div></li>')
        for row in participants:
            label = labels.get(row["participantId"], row.get("displayName") or "Guest")
            # Following state is text, never colour alone (WSC-013).
            following = row.get("following")
            following_text = ("Following host" if following is True else
                              "Not following" if following is False else
                              "Following state not reported")
            people_rows += (
                '<li class="p-3 rounded-md border space-y-2 oee-subtle">'
                '<div class="flex flex-wrap items-center gap-2">'
                f'<span class="text-sm font-semibold">{esc(label)}</span>'
                f'<span class="oee-chip capitalize">{esc(str(row.get("role") or "viewer"))}</span>'
                f'<span class="text-[11px] oee-muted">{esc(following_text)}</span></div>'
                f'<div class="text-[11px]">Key fingerprint: {fingerprint(row)}</div>'
                + self.form_button(
                    "collab-role", role_select(row, label),
                    "Set role", "oee-btn oee-btn-secondary",
                    f' aria-label="Set role for {esc(label)}"',
                    participant=row["participantId"])
                + self.form_button(
                    "collab-remove", "", "Remove", "oee-btn oee-btn-danger",
                    f' aria-label="Remove {esc(label)}"',
                    participant=row["participantId"])
                + '</li>')
        people_panel = (
            '<section class="oee-panel p-4 space-y-3" aria-labelledby="collab-people-heading">'
            '<h2 id="collab-people-heading" class="text-sm font-bold m-0">'
            f'In the room ({len(participants) + 1})</h2>'
            f'<ul class="list-none m-0 p-0 space-y-2">{people_rows}</ul></section>')

        shared_lesson = snapshot.get("lesson") or {}
        if shared_lesson.get("course"):
            lesson_detail = (
                f'Guests who follow you see <strong>{esc(shared_lesson["course"])} · '
                f'{esc(str(shared_lesson.get("module")))}.'
                f'{esc(str(shared_lesson.get("lesson")))}'
                f' — {esc(shared_lesson.get("title") or "")}</strong>. '
                'Guests can unfollow without affecting your study.')
        elif snapshot.get("lessonPending"):
            lesson_detail = "Sharing the lesson you are viewing…"
        else:
            lesson_detail = ("Not sharing a lesson yet. Open any topic and guests who "
                             "follow you will see it here.")
        lesson_panel = (
            '<section class="oee-panel p-4 space-y-2" aria-labelledby="collab-lesson-heading">'
            '<h2 id="collab-lesson-heading" class="text-sm font-bold m-0">Current lesson</h2>'
            f'<p class="text-xs m-0 oee-muted">{lesson_detail}</p></section>')

        chat_entries = snapshot.get("chat") or []
        chat_rows = ""
        for entry in chat_entries:
            sender_id = str(entry.get("participantId") or "")
            if sender_id == "host":
                sender_label = "You"
            elif sender_id in labels:
                sender_label = labels[sender_id]
            else:
                sender_label = str(entry.get("displayName") or sender_id or "Guest")
            when = self._collab_when(entry.get("ts"))
            when_html = (f'<span class="text-[11px] oee-muted">{esc(when)}</span>'
                         if when else "")
            chat_rows += (
                '<li class="space-y-0.5">'
                '<div class="flex flex-wrap items-baseline gap-x-2">'
                f'<span class="text-xs font-semibold">{esc(sender_label)}</span>{when_html}</div>'
                f'<p class="text-sm m-0 whitespace-pre-wrap break-words">{esc(entry.get("text", ""))}</p></li>')
        if not chat_rows:
            chat_rows = ('<li class="text-xs oee-muted">No messages yet. Messages '
                         'appear here while the room is live.</li>')
        chat_panel = (
            '<section class="oee-panel p-4 space-y-3" aria-labelledby="collab-chat-heading">'
            '<h2 id="collab-chat-heading" class="text-sm font-bold m-0">'
            f'Chat ({len(chat_entries)})</h2>'
            '<p class="text-xs m-0 oee-muted">Everyone in the room can read these '
            'messages, and so can the relay operator in this phase. They are not '
            'saved anywhere; ending the room discards them.</p>'
            + (f'<p class="text-xs m-0 oee-muted">Showing the most recent '
               f'{MAX_CHAT_MESSAGES} messages.</p>'
               if snapshot.get("chatTruncated") else "")
            + '<label class="inline-flex items-center gap-1.5 py-1 text-xs font-semibold cursor-pointer">'
            '<input type="checkbox" id="collab-chat-pause"> '
            '<span>Pause live updates</span></label>'
            '<div id="collab-chat-log" aria-live="polite" aria-label="Chat messages">'
            f'<ol class="list-none m-0 p-0 space-y-2">{chat_rows}</ol></div>'
            + self.post_form(
                "collab-chat",
                field("text",
                      f"Message (up to {MAX_CHAT_CHARS} characters)",
                      required=True,
                      label_class="block text-xs font-semibold",
                      control_class="mt-1 w-full px-2.5 py-1.5 text-sm")
                + '<div><button type="submit" class="oee-btn">Send message</button></div>',
                form_attrs=' class="space-y-2"')
            + '</section>')

        end_panel = (
            '<section class="oee-panel p-4 space-y-2" aria-labelledby="collab-end-heading">'
            '<h2 id="collab-end-heading" class="text-sm font-bold m-0">End session</h2>'
            '<p class="text-xs m-0 oee-muted">Ending the room disconnects every guest and '
            'discards the invitations. Your local notes and evidence stay untouched.</p>'
            + self.form_button("collab-end", "", "End collaboration session",
                               "oee-btn oee-btn-danger", "")
            + '</section>')
        body = ('<div class="space-y-4" data-collab-panel>'
                '<div><p class="text-[11px] font-semibold uppercase tracking-wider m-0 oee-accent">'
                'Invite-only study room</p>'
                '<h1 class="text-2xl font-bold m-0 mt-0.5">Collaboration</h1></div>'
                + disclosure + invites_panel + pending_panel + people_panel + lesson_panel + chat_panel + end_panel
                + '</div>')
        return "Collaboration", body

    def study(self) -> StudyWorkspace:
        return StudyWorkspace(self.root, **self.options)

    def source_link(self, identity, location, label) -> str:
        path = quote(location["path"], safe="/")
        url = f'https://github.com/{identity["repository"]}/blob/{identity["originCommit"]}/{path}'
        return external(url + f'#L{location["line"]}', label,
                        cls="oee-btn oee-btn-secondary text-xs shrink-0", icon_size=12, online=False)

    def topic_resource_view(self, locator: dict, source: dict) -> dict:
        identity = {**source, "courseSha256": locator["courseSha256"]}
        try:
            return operations.topic_resources(locator["course"], identity, locator["module"],
                                              locator["lesson"], **self.options)
        except EvidenceIssue as exc:
            return {"resources": [], "notice":
                    f"Optional resources unavailable. Continue with the canonical topic source. ({exc.code})"}

    def home(self) -> tuple[str, str]:
        view = self.study().resume(include_resource_notice=False)
        state = view["state"]
        selection = state.get("selection")
        activity = state.get("activity") or []
        records = self._records_safe()
        valid_records = [row for row in records
                         if isinstance(row, dict) and row.get("outcome") == "valid"]
        note_names = self._note_names()
        scope = self.server.scope

        def stat(path, glyph, count, label):
            return (f'<a href="{scope}{path}" class="oee-panel oee-text px-2.5 py-1.5 flex items-center gap-2 text-xs '
                    f'cursor-pointer hover:bg-[var(--surface-subtle)]">{icon(glyph, 13, cls="oee-accent")}'
                    f'<span class="font-mono font-bold tabular-nums">{count}</span>'
                    f'<span class="oee-muted">{esc(label)}</span></a>')

        stats = ('<div class="flex flex-wrap items-center gap-2">'
                 + stat("catalog", "book", len(activity), "topics recorded")
                 + stat("notes", "notes", len(note_names), "notes")
                 + stat("evidence", "evidence", len(valid_records), "valid attempts")
                 + '</div>')
        # The header row stays a flex sibling in the prototype (space-y-5 parent).
        header = ('<div class="flex flex-col sm:flex-row sm:items-end justify-between gap-3">'
                  '<div><p class="text-[11px] font-semibold uppercase tracking-wider m-0 oee-accent">'
                  'Local Study Session</p>'
                  '<h1 class="text-2xl font-bold m-0 mt-0.5">Your Workspace</h1></div>' + stats + '</div>')

        if selection is not None and view.get("topic"):
            topic = view["topic"]
            lesson = topic["lesson"]
            route = topic_route(selection["course"], selection["module"], selection["lesson"])
            recorded = selection in activity
            chip = ('<span class="oee-chip oee-chip-success">' + icon("check", 12) + 'Activity recorded</span>'
                    if recorded else '<span class="oee-chip">Activity unrecorded</span>')
            notice = self.topic_resource_view(selection, state["source"])["notice"]
            notice_html = (f'<p class="text-xs m-0 oee-muted">{esc(notice)}</p>'
                           if notice else "")
            resume = (
                '<section class="oee-panel p-4 space-y-3" aria-labelledby="resume-heading">'
                '<div class="flex flex-wrap items-center justify-between gap-2">'
                '<div class="flex items-center gap-2">'
                '<h2 id="resume-heading" class="text-sm font-bold uppercase tracking-wider m-0 oee-muted">Resume study</h2>'
                f'<span class="oee-chip oee-chip-accent font-mono">{esc(selection["course"])} · '
                f'{esc(selection["module"])}.{esc(selection["lesson"])}</span></div>' + chip + '</div>'
                '<div>'
                f'<p class="text-xs m-0 oee-muted">{esc(topic["course"])} · '
                f'Module {selection["module"]} · {esc(topic["module"])}</p>'
                f'<h3 class="text-lg font-bold m-0 mt-0.5">{esc(lesson["title"])}</h3>'
                f'<p class="text-sm m-0 mt-1.5 line-clamp-2 oee-muted">'
                f'{esc(lesson.get("objective") or "See the canonical topic source.")}</p>'
                f'{notice_html}</div>'
                '<div class="flex flex-wrap items-center gap-2 pt-1">'
                f'<a class="oee-btn" href="{scope}{esc(route)}"><span>Resume {esc(lesson["title"])}</span>'
                f'{icon("arrow-right", 14)}</a>'
                f'<a class="oee-btn oee-btn-secondary" href="{scope}course/{esc(selection["course"])}">Course outline</a>')
            if recorded and topic.get("nextLesson") is not None:
                module_number, following = topic["nextLesson"]
                next_route = topic_route(selection["course"], module_number, following["ordinal"])
                resume += (f'<a class="oee-btn oee-btn-secondary" href="{scope}{esc(next_route)}">'
                           f'Next: {esc(following["title"])}</a>')
            resume += '</div></section>'
            assessment = self.assessment_next_action(selection["course"], state["source"])
        else:
            first_route = topic_route("SEF1", 1, 1)
            resume = ('<section class="oee-panel p-4 space-y-3">'
                      '<h2 class="text-base font-bold m-0">Where to start</h2>'
                      '<p class="text-sm m-0 oee-muted">No active topic is selected yet. '
                      'Start with the first SEF1 lesson and choose '
                      '<strong>Set as current topic</strong> there, or open any starting '
                      'course below.</p>'
                      f'<div><a class="oee-btn" href="{scope}{esc(first_route)}">'
                      f'<span>Start SEF1 1.1</span>{icon("arrow-right", 14)}</a></div></section>')
            assessment = ""

        programs = self._starting_programs(view)
        program_rows = ""
        for program in programs:
            starter = program["courses"][0] if program["courses"] else None
            starter_href = (f'{scope}course/{esc(starter["code"])}' if starter
                            else f'{scope}catalog/{esc(str(program["code"]).lower())}')
            starter_html = ""
            if starter:
                starter_html = (f'<div class="text-xs mt-0.5 truncate oee-muted">'
                                f'Start with <span class="font-mono font-semibold">{esc(starter["code"])}</span> · '
                                f'{esc(starter["title"])}</div>')
            program_rows += (
                f'<a href="{starter_href}" class="w-full px-4 py-2.5 flex items-center justify-between gap-3 '
                f'text-left bg-transparent border-0 cursor-pointer hover:bg-[var(--surface-subtle)] transition-colors oee-line oee-text">'
                '<div class="min-w-0"><div class="flex items-center gap-2">'
                f'<span class="oee-chip font-mono">{esc(program["code"])}</span>'
                f'<span class="text-sm font-semibold truncate">{esc(program["title"])}</span></div>'
                f'{starter_html}</div>{icon("chevron-right", 15, "shrink-0 oee-muted")}</a>')
        programs_panel = (
            '<section class="oee-panel overflow-hidden" aria-labelledby="programs-heading">'
            '<div class="px-4 py-2.5 border-b flex items-center justify-between oee-subtle">'
            '<div><h2 id="programs-heading" class="text-sm font-bold m-0">Programs &amp; starting courses</h2>'
            '<p class="text-xs m-0 oee-muted">Open the first published course in any of the '
            'five OEE programs.</p></div>'
            f'<a class="oee-btn oee-btn-ghost text-xs text-center" href="{scope}catalog">All curriculum{icon("chevron-right", 13)}</a>'
            '</div>'
            f'<div class="divide-y oee-line">{program_rows}</div></section>'
        )

        def panel_header(heading_id, heading, href_path):
            return ('<div class="px-3.5 py-2 border-b flex items-center justify-between oee-subtle">'
                    f'<h2 id="{heading_id}" class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">{esc(heading)}</h2>'
                    f'<a href="{scope}{href_path}" class="text-xs font-medium bg-transparent border-0 cursor-pointer p-0 oee-accent">Open all</a></div>')

        note_rows = "".join(
            f'<a href="{scope}notes/{quote(name, safe="")}" class="w-full flex items-center justify-between gap-2 '
            f'px-2 py-1.5 rounded-md text-left bg-transparent border-0 cursor-pointer '
            f'hover:bg-[var(--surface-subtle)] oee-text">'
            f'<span class="font-mono text-xs truncate">{esc(name)}</span>'
            f'{icon("chevron-right", 13, cls="oee-muted")}</a>'
            for name in note_names[:4])
        notes_panel = ('<section class="oee-panel overflow-hidden">'
                       + panel_header("recent-notes-heading", "Study notes", "notes")
                       + f'<div class="p-2 space-y-1">{note_rows}</div></section>')

        attempt_rows = ""
        for row in records[:3]:
            if not isinstance(row, dict):
                continue
            valid = row.get("outcome") == "valid"
            decision = (row.get("review") or {}).get("decision")
            chip_class = "oee-chip"
            if not valid:
                chip_class += " oee-chip-error"
                chip_label = "Issue"
            elif decision == "met":
                chip_class += " oee-chip-success"
                chip_label = decision_label(decision)
            else:
                chip_label = decision_label(decision)
            href_path = f'attempt/{row["attemptId"]}' if valid and row.get("attemptId") else "evidence"
            attempt_rows += (
                f'<a href="{scope}{esc(href_path)}" class="w-full flex items-center justify-between gap-2 px-2 '
                f'py-1.5 rounded-md text-left bg-transparent border-0 cursor-pointer '
                f'hover:bg-[var(--surface-subtle)] oee-text">'
                '<div class="min-w-0">'
                f'<div class="font-mono text-xs font-semibold">{esc(row.get("assessmentId", ""))}</div>'
                f'<div class="font-mono text-[11px] truncate oee-muted">'
                f'{esc(str(row.get("attemptId") or "")[:8])}…</div></div>'
                f'<span class="{chip_class}">{esc(chip_label)}</span></a>')
        attempts_panel = ('<section class="oee-panel overflow-hidden">'
                          + panel_header("recent-attempts-heading", "Evidence records", "evidence")
                          + f'<div class="p-2 space-y-1">{attempt_rows}</div></section>')

        theme_form = self.form_button(
            "theme",
            choices("theme", "Color theme", THEMES, self.server.theme,
                    label_class="block font-semibold",
                    control_class="mt-1 w-full px-2.5 py-1.5 text-xs"),
            "Apply theme", "oee-btn oee-btn-secondary w-full",
            form_attrs=' class="space-y-2 pt-2 border-t oee-line"')
        settings = (
            '<details class="oee-panel p-3.5" open>'
            '<summary class="text-sm font-semibold cursor-pointer select-none">Workspace settings</summary>'
            '<div class="mt-3 space-y-3 text-xs">'
            '<dl class="m-0 space-y-2">'
            '<div><dt class="font-semibold oee-muted">Folder</dt>'
            f'<dd class="m-0 mt-0.5"><code class="oee-code-inline break-all">{esc(self.root)}</code></dd></div>'
            '<div><dt class="font-semibold oee-muted">Curriculum release</dt>'
            f'<dd class="m-0 mt-0.5"><code class="oee-code-inline">{esc(self.server.release)}</code></dd></div>'
            '<div><dt class="font-semibold oee-muted">Manifest SHA-256</dt>'
            f'<dd class="m-0 mt-0.5"><code class="oee-code-inline break-all text-[11px]">'
            f'{esc(self.server.selection["source"]["manifestSha256"])}</code></dd></div>'
            '</dl>'
            f'{theme_form}'
            '<div class="pt-2 border-t space-y-2 oee-line">'
            '<p class="m-0 oee-muted">Return to the launcher to open or create another folder.</p>'
            '<div class="flex items-center gap-2">'
            + self.form_button("stop", "", "Stop Workspace", "oee-btn oee-btn-danger w-full",
                               form_attrs=' class="flex-1"')
            # Prototype also shows a Reset button here; it only resets demo seed
            # state and has no server equivalent, so it is omitted for now.
            + '</div></div></div></details>')
        body = ('<div class="space-y-5">' + header
                + '<div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">'
                + '<div class="lg:col-span-8 space-y-4">' + resume + assessment + programs_panel + '</div>'
                + '<div class="lg:col-span-4 space-y-4">' + notes_panel + attempts_panel \
                + self.collaboration_summary() + settings + '</div>'
                + '</div></div>')
        return "Your Workspace", body

    def _starting_programs(self, view) -> list:
        """Programs with their first published course, for the home panel."""
        try:
            document = self.study().catalog()
        except (EvidenceIssue, OSError, PublicationError, AttributeError):
            document = {}
        programs = document.get("programs") if isinstance(document, dict) else None
        rows = []
        if isinstance(programs, list):
            for program in programs:
                if not isinstance(program, dict):
                    continue
                courses = program.get("courses") if isinstance(program.get("courses"), list) else []
                rows.append({"code": program.get("code", ""), "title": program.get("title", ""),
                             "courses": [c for c in courses if isinstance(c, dict)]})
        if rows:
            return rows
        for row in view.get("startingCourses") or []:
            if isinstance(row, dict):
                rows.append({"code": row.get("program", ""), "title": row.get("programTitle", ""),
                             "courses": [{"code": row.get("course", ""), "title": row.get("courseTitle", "")}]})
        return rows

    def assessment_next_action(self, code: str, source: dict) -> str:
        def panel(title, cta=None, route=None):
            cta_html = ""
            if cta and route:
                cta_html = (f'<a class="oee-btn oee-btn-secondary shrink-0" href="{self.server.scope}{esc(route)}">'
                            f'{icon("evidence", 14)}<span>{esc(cta)}</span></a>')
            return ('<section class="oee-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3" '
                    'aria-labelledby="assessment-work-heading"><div class="space-y-0.5">'
                    '<h2 id="assessment-work-heading" class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">Assessment work</h2>'
                    f'<p class="text-sm m-0">{esc(title)}</p></div>{cta_html}</section>')

        try:
            evidence = operations.evidence_status(self.root, code, **self.options)
        except (EvidenceIssue, OSError):
            return panel("Assessment status is unavailable.", "Open evidence records", "evidence")
        active = next((row for row in evidence["courses"] if (
            row["course"], row["releaseId"], row["manifestSha256"]
        ) == (code, source["releaseId"], source["manifestSha256"])), None)
        if active is None:
            return panel("Assessment status is unavailable.", "Open evidence records", "evidence")
        if not active["assessments"]:
            return panel("No required assessments for this course.")
        outstanding = {ident for outcome in active["outcomes"]
                       for ident in outcome["outstandingAssessmentIds"]}
        for row in active["assessments"]:
            ident = row["assessmentId"]
            if not row["attempts"]:
                return panel("No valid attempt recorded for this release.",
                             f"Read {ident} requirements", "assessment/" + ident)
            if ident in outstanding:
                return panel("Some required outcomes still have no reported evaluation.",
                             f"Review {ident} attempts", "assessment/" + ident)
        return panel("The required outcome decisions have been recorded.",
                     "Review course assessments", "course/" + code)

    def catalog(self, program_key=None, *, filter_term=None) -> tuple[str, str] | None:
        document = self.study().catalog()
        all_programs = document["programs"] if isinstance(document.get("programs"), list) else []
        try:
            state = self.study().resume(include_resource_notice=False)["state"]
        except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError, AttributeError):
            state = {}
        activity = {(entry["course"], entry["module"], entry["lesson"])
                    for entry in state.get("activity") or [] if isinstance(entry, dict)}
        selection = state.get("selection") if isinstance(state.get("selection"), dict) else None
        programs = all_programs
        if program_key is not None:
            programs = [program for program in all_programs
                        if isinstance(program, dict)
                        and str(program.get("code", "")).lower() == program_key]
            if not programs:
                return None
        total = sum(len(program.get("courses", [])) for program in all_programs
                    if isinstance(program, dict))

        pills = ['<div role="tablist" aria-label="Filter by program" class="flex flex-wrap items-center gap-1.5">']
        pills.append(
            f'<a href="{self.server.scope}catalog" role="tab" aria-selected="{"true" if program_key is None else "false"}" '
            f'class="px-2.5 py-1 rounded-md text-xs font-semibold border cursor-pointer transition-colors oee-tab">All programs ({total})</a>')
        for program in all_programs:
            if not isinstance(program, dict):
                continue
            code = str(program.get("code", ""))
            key = code.lower()
            active = program_key == key
            pills.append(
                f'<a href="{self.server.scope}catalog/{esc(key)}" role="tab" aria-selected="{"true" if active else "false"}" '
                f'class="px-2.5 py-1 rounded-md text-xs font-semibold border cursor-pointer transition-colors oee-tab"><span class="font-mono">{esc(code)}</span> · '
                f'{len(program.get("courses", []))}</a>')
        pills.append("</div>")

        sections = []
        for program in programs:
            courses = [course for course in program.get("courses", []) if isinstance(course, dict)]
            if filter_term:
                courses = [course for course in courses
                           if matches_tokens(filter_term, f"{course.get('code', '')} {course.get('title', '')}")]
            if not courses:
                continue
            rows = ""
            for course in courses:
                total_topics = sum(len(module.get("lessons", []))
                                   for module in course.get("modules", []) if isinstance(module, dict))
                recorded_topics = sum(
                    1 for module in course.get("modules", []) if isinstance(module, dict)
                    for lesson in module.get("lessons", []) if isinstance(lesson, dict)
                    and (course["code"], module["number"], lesson["ordinal"]) in activity)
                current_html = ('<span class="oee-chip oee-chip-accent">Current</span>'
                                if selection and selection.get("course") == course["code"] else "")
                prereq_html = ""
                if course.get("prerequisites"):
                    prereq_html = ('<span>·</span><span>Prereq: '
                                   + esc(", ".join(str(item) for item in course["prerequisites"])) + '</span>')
                rows += (
                    f'<li class="oee-line">'
                    f'<a href="{self.server.scope}course/{esc(course["code"])}" class="w-full px-4 py-2.5 flex flex-wrap '
                    f'sm:flex-nowrap items-center justify-between gap-3 text-left bg-transparent border-0 '
                    f'cursor-pointer hover:bg-[var(--surface-subtle)] transition-colors oee-text">'
                    '<div class="min-w-0 flex-1"><div class="flex flex-wrap items-center gap-2">'
                    f'<span class="font-mono text-sm font-bold oee-accent">{esc(course["code"])}</span>'
                    f'<span class="text-sm font-semibold">{esc(course["title"])}</span>{current_html}</div>'
                    '<div class="text-xs mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 oee-muted">'
                    f'<span class="capitalize">{esc(course.get("membership", ""))}</span><span>·</span>'
                    f'<span class="capitalize">{esc(course.get("type", ""))}</span><span>·</span>'
                    f'<span>{esc(course.get("duration", ""))}</span>{prereq_html}</div></div>'
                    '<div class="flex items-center gap-2.5 shrink-0">'
                    f'<span class="oee-chip font-mono tabular-nums">{recorded_topics}/{total_topics} topics</span>'
                    f'{icon("chevron-right", 15, cls="oee-muted")}</div></a></li>')
            summary = PROGRAM_SUMMARIES.get(str(program.get("code", "")), "")
            sections.append(
                '<section class="oee-panel overflow-hidden">'
                '<div class="px-4 py-2.5 border-b flex flex-wrap items-baseline justify-between gap-2 oee-subtle">'
                '<div class="flex items-center gap-2">'
                f'<span class="oee-chip oee-chip-accent font-mono">{esc(program.get("code", ""))}</span>'
                f'<h2 class="text-sm font-bold m-0">{esc(program.get("title", ""))}</h2></div>'
                f'<p class="text-xs m-0 oee-muted">{esc(summary)}</p></div>'
                f'<ol class="list-none m-0 p-0 divide-y oee-line">{rows}</ol></section>')
        if not sections:
            if filter_term:
                empty_text = f'No courses match &ldquo;{esc(filter_term)}&rdquo;.'
            elif program_key:
                empty_text = "No courses in this program."
            else:
                empty_text = "No courses available."
            sections = [f'<div class="oee-panel p-6 text-sm oee-muted">{empty_text}</div>']
        # Server-side equivalent of the prototype's client-side header filter:
        # submitting reloads this page filtered (see catalog/filter/<term>).
        filter_form = (
            f'<form method="post" action="{self.server.scope}catalog-filter"><div class="relative w-full md:w-72">'
            + icon("search", 14, "absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none oee-muted")
            + hidden("csrf", self.server.csrf)
            + '<input type="search" name="q" maxlength="120" required placeholder="Filter courses by code or title…" '
              f'value="{esc(filter_term or "")}" '
              'aria-label="Filter courses by code or title" class="w-full pl-8 pr-3 py-1.5 text-sm">'
            + '</div></form>')
        body = ('<div class="space-y-4">'
                '<div class="flex flex-col md:flex-row md:items-end justify-between gap-3"><div>'
                '<p class="text-[11px] font-semibold uppercase tracking-wider m-0 oee-accent">'
                f'Curriculum · Release {esc(self.server.release)}</p>'
                '<h1 class="text-2xl font-bold m-0 mt-0.5">Curriculum</h1></div>'
                f'{filter_form}</div>'
                + "".join(pills)
                + '<div class="space-y-4">' + "".join(sections) + '</div></div>')
        return "Curriculum", body

    def breadcrumbs(self, *items) -> str:
        """Prototype breadcrumb trail; items are (href or None, label, mono?) tuples."""
        parts = []
        for index, item in enumerate(items):
            href, label = item[0], item[1]
            mono = len(item) > 2 and item[2]
            if index:
                parts.append(icon("chevron-right", 12))
            if href is None and index < len(items) - 1:
                parts.append(f'<span>{esc(label)}</span>')
            elif href is None:
                cls = "font-mono font-semibold" if mono else "font-semibold"
                parts.append(f'<span class="{cls} oee-text">{esc(label)}</span>')
            else:
                cls = ("bg-transparent border-0 p-0 cursor-pointer font-mono hover:underline" if mono else
                       "bg-transparent border-0 p-0 cursor-pointer hover:underline")
                parts.append(f'<a href="{self.server.scope}{esc(href)}" class="{cls} oee-accent">{esc(label)}</a>')
        return ('<nav aria-label="Breadcrumb" class="flex flex-wrap items-center gap-1.5 text-xs oee-muted">' + "".join(parts) + '</nav>')

    def course_sidebar(self, code, course, state, current=None, assessment_id=None) -> str:
        """Display the same outline in a sticky sidebar or a native mobile popover."""
        activity = {(entry["course"], entry["module"], entry["lesson"])
                    for entry in state.get("activity") or [] if isinstance(entry, dict)}
        selection = state.get("selection") if isinstance(state.get("selection"), dict) else None
        sequence = lesson_sequence(course)
        recorded = sum(1 for number, lesson in sequence
                       if (code, number, lesson["ordinal"]) in activity)
        total = len(sequence)
        pct = round(recorded * 100 / total) if total else 0
        records = self._records_safe()
        attempts_by_assessment = {}
        for row in records:
            if isinstance(row, dict) and row.get("outcome") == "valid" and row.get("assessmentId"):
                attempts_by_assessment[row["assessmentId"]] = \
                    attempts_by_assessment.get(row["assessmentId"], 0) + 1
        scope = self.server.scope
        overview = ' aria-current="page"' if current is None and assessment_id is None else ""
        modules_html = ""
        for module in course["modules"]:
            lessons_html = ""
            for lesson in module["lessons"]:
                key = (module["number"], lesson["ordinal"])
                loc = {"course": code, "module": key[0], "lesson": key[1]}
                is_route = current == key
                is_selected = same_topic(selection, loc)
                is_done = (code, key[0], key[1]) in activity
                marker = ' aria-current="page"' if is_route else ""
                dot = ('<span title="Current workspace topic" class="w-1.5 h-1.5 rounded-md oee-dot"></span>' if is_selected else "")
                done = (f'<span title="Study activity recorded" class="oee-success-text">'
                        f'{icon("check", 12)}</span>' if is_done else "")
                lessons_html += (
                    f'<li><a href="{scope}{esc(topic_route(code, *key))}"{marker} '
                    f'class="w-full flex items-start gap-2 px-2 py-1.5 rounded-md text-left text-xs '
                    f'cursor-pointer border transition-colors oee-outline-row">'
                    f'<span class="font-mono text-[11px] tabular-nums shrink-0 mt-0.5 oee-ordinal">{key[0]}.{key[1]}</span>'
                    f'<span class="flex-1 leading-snug">{esc(lesson["title"])}</span>'
                    f'<span class="shrink-0 flex items-center gap-1 mt-0.5">{dot}{done}</span></a></li>')
            modules_html += (
                '<details class="oee-module space-y-0.5" open>'
                '<summary class="w-full flex items-center gap-1.5 px-2 py-1 rounded-md text-left text-xs '
                'font-semibold cursor-pointer border-0 bg-transparent hover:bg-[var(--surface-subtle)] '
                '[&::-webkit-details-marker]:hidden oee-muted">'
                + icon("chevron-down", 13)
                + f'<span class="truncate">Module {module["number"]} · {esc(module["title"])}</span></summary>'
                f'<ol class="list-none m-0 p-0 space-y-0.5 pl-1">{lessons_html}</ol>'
                '</details>')
        assessments_html = ""
        source_assessments = []
        try:
            source_assessments = sorted(operations.read_course(self.root, code, **self.options)["assessments"])
        except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError):
            source_assessments = []
        if source_assessments:
            items = ""
            for ident in source_assessments:
                active = assessment_id == ident
                marker = ' aria-current="page"' if active else ""
                items += (
                    f'<a href="{scope}assessment/{esc(ident)}"{marker} class="w-full flex items-center '
                    f'justify-between gap-2 px-2 py-1.5 rounded-md text-xs cursor-pointer border '
                    f'transition-colors oee-outline-row">'
                    f'<span class="inline-flex items-center gap-1.5 font-mono">{icon("evidence", 13)}{esc(ident)}</span>'
                    f'<span class="font-mono text-[11px] tabular-nums oee-muted">{attempts_by_assessment.get(ident, 0)} att.</span></a>')
            assessments_html = (
                '<div class="pt-2 border-t space-y-1 oee-line">'
                '<div class="px-2 text-[11px] font-semibold uppercase tracking-wider oee-muted">Assessments</div>' + items + '</div>')
        content = (
            f'<nav aria-label="{esc(code)} outline" class="space-y-3">'
            '<div class="space-y-2">'
            f'<a href="{scope}course/{esc(code)}" class="block w-full text-left px-2.5 py-2 rounded-md border '
            f'cursor-pointer transition-colors oee-overview"{overview}>'
            '<div class="flex items-center justify-between gap-1">'
            f'<span class="font-mono text-xs font-bold">{esc(code)}</span>'
            f'<span class="font-mono text-[11px] tabular-nums oee-muted">{recorded}/{total}</span></div>'
            f'<div class="text-xs font-semibold leading-snug mt-0.5 line-clamp-2">{esc(course["title"])}</div>'
            f'<progress class="oee-progress block h-1.5 w-full rounded-md overflow-hidden mt-2" '
            f'value="{pct}" max="100" aria-label="{recorded} of {total} topics with recorded activity">'
            f'{pct}%</progress>'
            '</a></div>'
            f'<div class="space-y-1.5">{modules_html}</div>'
            f'{assessments_html}'
            '</nav>')
        return (
            '<div class="lg:hidden mb-3">'
            '<button type="button" popovertarget="course-outline" class="oee-btn oee-btn-secondary w-full justify-between">'
            '<span class="inline-flex items-center gap-2">' + icon("sidebar", 14)
            + f'<span>{esc(code)} Outline ({recorded}/{total} topics)</span></span>'
            + icon("chevron-right", 14) + '</button>'
            f'<div id="course-outline" popover role="dialog" aria-label="{esc(code)} course outline" '
            'class="oee-drawer w-72 max-w-[85vw] h-full overflow-y-auto p-3 border-r">'
            '<div class="flex items-center justify-between mb-2">'
            '<span class="text-xs font-semibold uppercase tracking-wider oee-muted">Course Outline</span>'
            '<button type="button" popovertarget="course-outline" popovertargetaction="hide" '
            'aria-label="Close course outline" class="oee-btn-ghost w-7 h-7 inline-flex items-center '
            'justify-center rounded-md border-0 cursor-pointer">' + icon("x", 15) + '</button>'
            '</div>' + content + '</div></div>'
            '<aside class="hidden lg:block w-64 shrink-0">'
            '<div class="sticky top-16 max-h-[calc(100dvh-5rem)] overflow-y-auto pr-1">'
            + content + '</div></aside>')

    def _latest_decisions(self) -> dict:
        """Latest valid-attempt decision per assessment, by recorded date."""
        latest = {}
        for row in self._records_safe():
            if not isinstance(row, dict) or row.get("outcome") != "valid" or not row.get("assessmentId"):
                continue
            stamp = row.get("recordedAt") or ""
            current = latest.get(row["assessmentId"])
            if current is None or stamp >= current[0]:
                latest[row["assessmentId"]] = (stamp, (row.get("review") or {}).get("decision"))
        return {ident: decision for ident, (_stamp, decision) in latest.items()}

    def course(self, code: str) -> tuple[str, str]:
        view = self.study().outline(code)
        course, state = view["course"], view["state"]
        scope = self.server.scope
        activity = {(entry["course"], entry["module"], entry["lesson"])
                    for entry in state.get("activity") or [] if isinstance(entry, dict)}
        selection = state.get("selection") if isinstance(state.get("selection"), dict) else None
        sequence = lesson_sequence(course)
        recorded_count = sum(1 for number, lesson in sequence
                             if (code, number, lesson["ordinal"]) in activity)
        course_work = [entry for entry in state.get("work") or []
                       if isinstance(entry, dict) and entry.get("topic", {}).get("course") == code]
        work_counts = {}
        for entry in course_work:
            locator = entry["topic"]
            key = (locator["module"], locator["lesson"])
            work_counts[key] = work_counts.get(key, 0) + 1
        recorded_courses = {entry["course"] for entry in state.get("activity") or []
                            if isinstance(entry, dict)}
        note_names = set(self._note_names())
        program = COURSE.fullmatch(code).group(1)
        breadcrumb = self.breadcrumbs(
            ("catalog", "Curriculum"),
            (f"catalog/{program.lower()}", program, True),
            (None, code, True))
        header = (
            '<section class="oee-panel p-4 space-y-2.5">'
            '<div class="flex flex-wrap items-start justify-between gap-2"><div>'
            '<div class="flex flex-wrap items-center gap-1.5 mb-1">'
            f'<span class="oee-chip oee-chip-accent font-mono">{esc(code)}</span>'
            f'<span class="oee-chip capitalize">{esc(course.get("membership", ""))}</span>'
            f'<span class="oee-chip capitalize">{esc(course.get("type", ""))}</span>'
            f'<span class="oee-chip capitalize">{esc(course.get("status", ""))}</span></div>'
            f'<h1 class="text-xl sm:text-2xl font-bold m-0">{esc(course["title"])}</h1></div>'
            + self.source_link(state["source"], course["location"], "Canonical course source")
            + '</div>'
            '<div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs pt-2 border-t oee-line oee-muted">'
            f'<span>Duration: <strong class="oee-text">{esc(course.get("duration", ""))}</strong></span>'
            f'<span>Workload: <strong class="oee-text">{esc(course.get("workload", ""))}</strong></span>'
            f'<span class="font-mono tabular-nums">Activity: <strong class="oee-text">'
            f'{recorded_count}/{len(sequence)}</strong> topics</span>'
            f'<span class="font-mono tabular-nums">Linked files: '
            f'<strong class="oee-text">{len(course_work)}</strong></span>'
            '</div></section>')
        modules_html = ""
        for module in course["modules"]:
            lessons_html = ""
            for lesson in module["lessons"]:
                key = (module["number"], lesson["ordinal"])
                loc = {"course": code, "module": key[0], "lesson": key[1]}
                is_done = (code, key[0], key[1]) in activity
                is_current = same_topic(selection, loc)
                work_html = ""
                if work_counts.get(key):
                    work_html = (f'<span class="oee-chip font-mono tabular-nums" title="Linked local files">'
                                 f'{icon("link", 11)}{work_counts[key]}</span>')
                current_html = '<span class="oee-chip oee-chip-accent">Current</span>' if is_current else ""
                state_chip = ('<span class="oee-chip oee-chip-success">' + icon("check", 11) + 'Recorded</span>'
                              if is_done else '<span class="oee-chip">Not recorded</span>')
                lessons_html += (
                    f'<li class="oee-line">'
                    f'<a href="{scope}{esc(topic_route(code, *key))}" class="w-full px-3.5 py-2 flex items-center '
                    f'justify-between gap-2 text-left bg-transparent border-0 cursor-pointer '
                    f'hover:bg-[var(--surface-subtle)] transition-colors oee-text">'
                    '<div class="flex items-baseline gap-2.5 min-w-0">'
                    f'<span class="font-mono text-xs tabular-nums shrink-0 oee-muted">'
                    f'{key[0]}.{key[1]}</span>'
                    f'<span class="text-sm font-medium truncate">{esc(lesson["title"])}</span></div>'
                    f'<div class="flex items-center gap-1.5 shrink-0">{work_html}{current_html}{state_chip}</div>'
                    '</a></li>')
            modules_html += (
                '<section class="oee-panel overflow-hidden">'
                '<div class="px-3.5 py-2 border-b flex items-center justify-between gap-2 oee-subtle">'
                f'<h3 class="text-sm font-bold m-0">Module {module["number"]} · {esc(module["title"])}</h3>'
                f'<span class="oee-chip font-mono tabular-nums">{len(module["lessons"])} lessons</span></div>'
                f'<ol class="list-none m-0 p-0 divide-y oee-line">{lessons_html}</ol></section>')
        source = operations.read_course(self.root, code, **self.options)
        latest = self._latest_decisions()
        attempt_counts = {}
        for row in self._records_safe():
            if isinstance(row, dict) and row.get("outcome") == "valid" and row.get("assessmentId"):
                attempt_counts[row["assessmentId"]] = attempt_counts.get(row["assessmentId"], 0) + 1
        assessment_buttons = ""
        for ident in sorted(source["assessments"]):
            value = source["assessments"][ident]
            if not value.get("required"):
                continue
            decision = latest.get(ident)
            chip_class = "oee-chip oee-chip-success" if decision == "met" else "oee-chip"
            chip_label = decision_label(decision) if attempt_counts.get(ident) else "No attempt"
            assessment_buttons += (
                f'<a href="{scope}assessment/{esc(ident)}" class="block w-full p-2.5 rounded-md border text-left '
                f'cursor-pointer transition-colors hover:bg-[var(--surface-subtle)] oee-surface oee-text">'
                '<div class="flex items-center justify-between gap-2">'
                f'<span class="inline-flex items-center gap-1.5 font-mono text-xs font-bold oee-accent">{icon("evidence", 13)}{esc(ident)}</span>'
                f'<span class="{chip_class}">{esc(chip_label)}</span></div>'
                f'<div class="text-[11px] font-mono mt-1 oee-muted">Outcomes: '
                f'{esc(", ".join(value.get("outcomeIds", [])))}</div></a>')
        assessments_panel = (
            '<section class="oee-panel overflow-hidden">'
            '<div class="px-3.5 py-2 border-b oee-subtle">'
            '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">Required assessments</h2></div>'
            f'<div class="p-2.5 space-y-1.5">{assessment_buttons}</div></section>')
        prereq_items = ""
        for prerequisite in course.get("prerequisites") or []:
            has_activity = prerequisite in recorded_courses
            prereq_items += (
                '<li class="flex items-center justify-between gap-2 text-xs py-1 border-t oee-line">'
                f'<a href="{scope}course/{esc(prerequisite)}" class="font-mono font-semibold bg-transparent '
                f'border-0 p-0 cursor-pointer hover:underline oee-accent">{esc(prerequisite)}</a>'
                + (f'<span class="oee-chip oee-chip-success">Activity recorded</span>' if has_activity else
                   '<span class="oee-chip">No activity recorded</span>') + '</li>')
        prereq_panel = (
            '<section class="oee-panel p-3.5 space-y-2">'
            '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">Prerequisites</h2>'
            f'<p class="text-xs m-0 whitespace-pre-wrap">{esc(course.get("prerequisiteText", ""))}</p>')
        if course.get("prerequisites"):
            prereq_panel += (f'<ul class="list-none m-0 p-0 space-y-1">{prereq_items}</ul>'
                             '<p class="text-[11px] m-0 oee-muted">'
                             'Recorded study activity is a preparation advisory.</p>')
        prereq_panel += '</section>'
        if course_work:
            work_items = ""
            for entry in course_work:
                locator = entry["topic"]
                path = entry["path"]
                note_name = path[len("notes/"):] if path.startswith("notes/") else None
                edit_html = ""
                if note_name and note_name in note_names:
                    edit_html = (f'<a href="{scope}notes/{quote(note_name, safe="")}" class="text-[11px] '
                                 f'bg-transparent border-0 p-0 cursor-pointer hover:underline oee-accent">Edit note</a>')
                work_items += (
                    '<li class="text-xs p-2 rounded-md border oee-subtle">'
                    '<div class="flex items-center justify-between gap-2">'
                    f'<a href="{scope}{esc(topic_route(code, locator["module"], locator["lesson"]))}" '
                    f'class="font-mono text-[11px] font-semibold bg-transparent border-0 p-0 cursor-pointer '
                    f'hover:underline oee-accent">Topic {esc(locator["module"])}.{esc(locator["lesson"])}</a>'
                    f'{edit_html}</div>'
                    f'<code class="block font-mono text-[11px] mt-0.5 break-all">{esc(path)}</code></li>')
            linked_panel = ('<section class="oee-panel p-3.5 space-y-2">'
                            '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">'
                            'Linked course work</h2>'
                            f'<ul class="list-none m-0 p-0 space-y-1.5">{work_items}</ul></section>')
        else:
            linked_panel = ('<section class="oee-panel p-3.5 space-y-2">'
                            '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">'
                            'Linked course work</h2>'
                            '<p class="text-xs m-0 oee-muted">'
                            'No local work linked to this course yet.</p></section>')
        body = ('<div class="lg:flex lg:gap-5 items-start">'
                + self.course_sidebar(code, course, state)
                + '<div class="flex-1 min-w-0 space-y-4">' + breadcrumb + header
                + '<div class="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">'
                + '<div class="xl:col-span-8 space-y-3">'
                + '<h2 class="text-sm font-bold uppercase tracking-wider m-0 oee-muted">Course outline</h2>'
                + modules_html + '</div>'
                + '<div class="xl:col-span-4 space-y-3">' + assessments_panel + prereq_panel + linked_panel + '</div>'
                + '</div></div></div>')
        return f'{code} · {course["title"]}', body

    def topic(self, code: str, module_number: int, lesson_number: int) -> tuple[str, str]:
        view = self.study().outline(code, (module_number, lesson_number))
        course, state, revision = view["course"], view["state"], view["revision"]
        module, lesson = view["topic"]
        locator = {"course": code, "courseSha256": course["courseSha256"],
                   "module": module_number, "lesson": lesson_number}
        previous, following = adjacent_lesson(course, module_number, lesson_number)
        scope = self.server.scope
        is_current = locator == state.get("selection")
        is_recorded = locator in (state.get("activity") or [])
        linked_work = [entry["path"] for entry in state.get("work") or []
                       if isinstance(entry, dict) and entry.get("topic") == locator]
        note_names = self._note_names()

        def top_button(pair, glyph, label):
            cls = "oee-btn oee-btn-secondary text-xs px-2 py-1 min-h-[1.85rem]"
            if pair is None:
                title = "First topic in course" if glyph == "arrow-left" else "Last topic in course"
                inner = (f'{icon("arrow-left", 13)}<span class="hidden sm:inline">Prev</span>'
                         if glyph == "arrow-left" else
                         f'<span class="hidden sm:inline">Next</span>{icon("arrow-right", 13)}')
                return f'<button type="button" disabled class="{cls}" title="{title}">{inner}</button>'
            number, other = pair
            route = topic_route(code, number, other["ordinal"])
            title = f'{"Previous" if glyph == "arrow-left" else "Next"}: {other["title"]}'
            inner = (f'{icon("arrow-left", 13)}<span class="hidden sm:inline">Prev</span>'
                     if glyph == "arrow-left" else
                     f'<span class="hidden sm:inline">Next</span>{icon("arrow-right", 13)}')
            return f'<a class="{cls}" href="{scope}{esc(route)}" title="{esc(title)}">{inner}</a>'

        breadcrumb = self.breadcrumbs(
            ("catalog", "Curriculum"),
            (f"course/{code}", code, True),
            (None, f"Module {module_number}"),
            (None, f"{module_number}.{lesson_number}", True))
        top_bar = ('<div class="flex flex-wrap items-center justify-between gap-2">' + breadcrumb
                   + '<div class="flex items-center gap-1.5">'
                   + top_button(previous, "arrow-left", "Prev")
                   + top_button(following, "arrow-right", "Next")
                   + '</div></div>')
        recorded_chip = ('<span class="oee-chip oee-chip-success">' + icon("check", 11) + 'Activity recorded</span>'
                         if is_recorded else '<span class="oee-chip">Not recorded</span>')
        current_chip = '<span class="oee-chip oee-chip-accent">Current topic</span>' if is_current else ""
        header = (
            '<section class="oee-panel p-4 space-y-3">'
            '<div class="flex flex-wrap items-start justify-between gap-2"><div>'
            '<div class="flex flex-wrap items-center gap-1.5 mb-1">'
            f'<span class="oee-chip font-mono">{esc(code)} · {module_number}.{lesson_number}</span>'
            f'{current_chip}{recorded_chip}</div>'
            f'<h1 class="text-xl sm:text-2xl font-bold m-0">{esc(lesson["title"])}</h1>'
            f'<p class="text-xs m-0 mt-0.5 oee-muted">{esc(course["title"])} · '
            f'Module {module["number"]} · {esc(module["title"])}</p></div>'
            + self.source_link(state["source"], lesson["location"], "Canonical topic source")
            + '</div>'
            '<div class="p-3 rounded-md border oee-subtle">'
            '<h2 class="text-[11px] font-bold uppercase tracking-wider m-0 mb-1 oee-muted">Objective</h2>'
            f'<p class="text-sm m-0 whitespace-pre-wrap leading-relaxed">'
            f'{esc(lesson.get("objective") or "See the canonical topic source.")}</p></div></section>')

        if not is_current:
            study_action = (
                '<div class="p-3 rounded-md border flex flex-wrap items-center justify-between gap-3 oee-subtle">'
                '<p class="text-xs m-0 oee-muted">Set this lesson as your current '
                'workspace topic to record study activity or link local files.</p>'
                + self.form_button("select", "", "Set as current topic", "oee-btn", "",
                                   course=code, module=module_number, lesson=lesson_number,
                                   revision=revision)
                + '</div>')
        else:
            if is_recorded:
                record_html = ('<div class="inline-flex items-center gap-1.5 text-xs font-semibold oee-success-text">' + icon("check", 14)
                               + '<span>Study activity recorded</span></div>')
                record_text = "Study activity is recorded for this topic in your local state."
            else:
                record_html = self.form_button(
                    "activity", "", "Record study activity", "oee-btn w-full", "", revision=revision)
                record_text = "Record that you studied this topic."
            quick_picks = ""
            if note_names:
                pick_forms = []
                for name in note_names[:3]:
                    pick_forms.append(self.form_button(
                        "link", "", f"notes/{esc(name)}",
                        "px-1.5 py-0.5 rounded-md border text-[11px] font-mono cursor-pointer "
                        "hover:bg-[var(--surface-hover)] oee-surface oee-text",
                        revision=revision, artifact=f"notes/{name}"))
                quick_picks = ('<div class="flex flex-wrap items-center gap-1">'
                               '<span class="text-[11px] oee-muted">Quick pick:</span>'
                               + "".join(pick_forms) + '</div>')
            # Quick-pick forms are siblings of the link form (nested forms are
            # invalid); each submits its own artifact directly.
            link_form = (
                f'<form method="post" action="{scope}link">'
                + hidden("csrf", self.server.csrf) + hidden("revision", revision)
                + '<label class="block text-xs font-semibold">Link existing local file path'
                  '<span class="flex items-center gap-1.5 mt-1">'
                  '<input type="text" name="artifact" required placeholder="notes/study-note.md" '
                  'class="flex-1 px-2.5 py-1.5 text-xs font-mono">'
                  f'<button type="submit" class="oee-btn shrink-0">{icon("link", 13)}<span>Link work</span></button>'
                  '</span></label></form>'
                + quick_picks)
            study_action = (
                '<div class="grid grid-cols-1 md:grid-cols-12 gap-3">'
                '<div class="md:col-span-5 p-3 rounded-md border flex flex-col justify-between gap-2.5 oee-subtle">'
                '<div><div class="text-xs font-semibold">Study activity</div>'
                f'<p class="text-xs m-0 mt-1 oee-muted">{record_text}</p></div>'
                f'{record_html}</div>'
                f'<div class="md:col-span-7 p-3 rounded-md border space-y-2 oee-subtle">{link_form}</div>'
                '</div>')
        linked_html = ""
        if linked_work:
            items = ""
            for path in linked_work:
                name = path[len("notes/"):] if path.startswith("notes/") else None
                if name and name in note_names:
                    items += (f'<li><a href="{scope}notes/{quote(name, safe="")}" class="inline-flex items-center '
                              f'gap-1.5 px-2.5 py-1 rounded-md border text-xs font-mono cursor-pointer '
                              f'hover:bg-[var(--surface-subtle)] oee-surface oee-accent">'
                              f'{icon("link", 12)}<span>{esc(path)}</span></a></li>')
                else:
                    items += (f'<li><span class="oee-chip font-mono">{icon("link", 11)}{esc(path)}</span></li>')
            linked_html = f'<ul class="list-none m-0 p-0 flex flex-wrap gap-1.5">{items}</ul>'
        else:
            linked_html = ('<p class="text-xs m-0 oee-muted">'
                           'No local work linked to this topic yet.</p>')
        study_panel = (
            '<section class="oee-panel p-4 space-y-3" aria-labelledby="study-work-heading">'
            '<div class="flex flex-wrap items-center justify-between gap-2">'
            '<h2 id="study-work-heading" class="text-sm font-bold uppercase tracking-wider m-0 oee-muted">Study and local work</h2>'
            f'<a href="{scope}notes" class="oee-btn oee-btn-ghost text-xs min-h-[1.75rem] px-2">'
            f'{icon("notes", 13)}<span>Open study notes</span></a></div>'
            f'{study_action}'
            '<div class="pt-1">'
            f'<div class="text-xs font-semibold mb-1.5 oee-muted">'
            f'Linked local files ({len(linked_work)})</div>{linked_html}</div></section>')

        resources_panel = self.resources(locator, state["source"])

        if previous is not None:
            number, other = previous
            prev_html = (
                f'<a href="{scope}{esc(topic_route(code, number, other["ordinal"]))}" class="oee-panel p-3 flex '
                f'items-center gap-2.5 text-left cursor-pointer hover:bg-[var(--surface-subtle)] transition-colors oee-text">{icon("arrow-left", 15, "shrink-0 oee-muted")}'
                '<div class="min-w-0">'
                f'<div class="text-[11px] oee-muted">Previous · {number}.{other["ordinal"]}</div>'
                f'<div class="text-xs font-semibold truncate">{esc(other["title"])}</div></div></a>')
        else:
            prev_html = "<div></div>"
        next_html = ""
        if following is not None:
            number, other = following
            next_html = (
                f'<a href="{scope}{esc(topic_route(code, number, other["ordinal"]))}" class="oee-panel p-3 flex '
                f'items-center justify-end gap-2.5 text-right cursor-pointer hover:bg-[var(--surface-subtle)] '
                f'transition-colors oee-text">'
                '<div class="min-w-0">'
                f'<div class="text-[11px] oee-muted">Next in outline · {number}.{other["ordinal"]}</div>'
                f'<div class="text-xs font-semibold truncate">{esc(other["title"])}</div></div>'
                f'{icon("arrow-right", 15, "shrink-0 oee-accent")}</a>')
        bottom_bar = (f'<nav aria-label="Lesson sequence" class="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">'
                      f'{prev_html}{next_html}</nav>')
        body = ('<div class="lg:flex lg:gap-5 items-start">'
                + self.course_sidebar(code, course, state, current=(module_number, lesson_number))
                + '<div class="flex-1 min-w-0 space-y-4">'
                + top_bar + header + study_panel + resources_panel + bottom_bar
                + '</div></div>')
        self._note_lesson_view(code, module_number, lesson_number, state, lesson)
        return lesson["title"], body

    def resources(self, locator, source) -> str:
        view = self.topic_resource_view(locator, source)
        coverage = view.get("coverage")
        chip = (f'<span class="oee-chip capitalize">Module coverage · {esc(str(coverage))}</span>'
                if coverage else "")
        gap_html = ""
        if view.get("gap"):
            gap_html = f'<p class="oee-notice text-xs m-0 leading-relaxed">{esc(view["gap"])}</p>'
        head = ('<section class="oee-panel p-4 space-y-3" aria-labelledby="resources-heading">'
                '<div class="flex flex-wrap items-center justify-between gap-2">'
                '<h2 id="resources-heading" class="text-sm font-bold uppercase tracking-wider m-0 oee-muted">Optional study resources</h2>' + chip + '</div>'
                + gap_html)
        if not view["resources"]:
            # Real signed data carries its own notice (e.g. no public resource
            # map); it is shown in the prototype empty-state slot.
            notice = view.get("notice") or ("No external study resources are mapped for this topic. "
                                            "Continue with the canonical topic source.")
            return (head + f'<p class="text-xs m-0 oee-muted">{esc(notice)}</p></section>')
        cards = []
        free = []
        for entry in view["resources"]:
            item, mapping = entry["item"], entry["mapping"]
            access = item["access"]
            url = access.get("url", "")
            source_link = external(url, "Open resource",
                                   cls="oee-btn oee-btn-secondary text-xs min-h-[1.85rem] px-2.5",
                                   icon_size=11, online=True) if url else ""
            # external() puts the icon after "(online)"; the prototype has it last too.
            if access["mode"] == "free" and url:
                plain = external(url, item["title"], online=False)
                if plain:
                    free.append((plain, item["title"]))
            edition_parts = [f'Edition {item["edition"]}' if "edition" in item and item["edition"] else "",
                             str(item.get("year")) if item.get("year") else ""]
            edition = " · ".join(part for part in edition_parts if part)
            access_chip = ('<span class="oee-chip oee-chip-success">Free</span>'
                           if access["mode"] == "free" else '<span class="oee-chip">Paid</span>')
            verification = mapping.get("verification", "")
            verification_chip = ('<span class="oee-chip oee-chip-accent">Verified</span>'
                                 if verification == "verified" else
                                 '<span class="oee-chip">Review needed</span>')
            companion = ""
            if access.get("freeMaterialsUrl"):
                companion = external(access["freeMaterialsUrl"], "Open free companion materials",
                                     cls="oee-btn oee-btn-secondary text-xs min-h-[1.85rem] px-2.5",
                                     icon_size=11, online=True)
            resource_button = source_link if source_link else '<span class="text-xs">No official URL listed.</span>'
            cards.append(
                '<article class="p-3 rounded-md border flex flex-col justify-between gap-2 oee-subtle">'
                '<div class="space-y-1.5">'
                '<div class="flex flex-wrap items-center gap-1.5">'
                f'<span class="oee-chip font-mono">{esc(item.get("id", ""))}</span>{access_chip}{verification_chip}</div>'
                f'<h3 class="text-sm font-bold m-0 leading-snug">{esc(item["title"])}</h3>'
                + (f'<p class="text-[11px] m-0 oee-muted">{esc(edition)}</p>' if edition else "")
                + f'<p class="text-xs font-medium m-0">{esc(entry["locator"])}</p>'
                + f'<p class="text-xs m-0 oee-muted">{esc(mapping.get("purpose", ""))}</p>'
                + (f'<p class="text-[11px] italic m-0 oee-muted">{esc(access["notes"])}</p>'
                   if access.get("notes") else "")
                + '</div>'
                f'<div class="pt-1 flex flex-wrap items-center gap-2">{resource_button}{companion}</div>'
                '</article>')
        alternative = ""
        has_paid = any(row["item"]["access"]["mode"] != "free" for row in view["resources"])
        if has_paid and free:
            links = ", ".join(plain for plain, _title in free)
            alternative = ('<div class="p-2.5 rounded-md border text-xs oee-subtle">'
                           '<span class="font-semibold">Free resources listed for this topic: </span>'
                           + links + '</div>')
        return (head
                + '<div class="grid grid-cols-1 md:grid-cols-2 gap-2.5">' + "".join(cards) + '</div>'
                + alternative
                + '<p class="text-[11px] m-0 oee-muted">Resource links require internet '
                  'access. If a resource is unavailable, continue with the canonical topic source or an '
                  'available reviewed reference.</p></section>')

    def _note_content(self, name):
        """(raw, text) for a note, or (None, error message) when not editable here."""
        try:
            return read_note(self.root, note_path(name))
        except (EvidenceIssue, OSError, PublicationError) as exc:
            message = f"{exc} ({exc.code})" if isinstance(exc, EvidenceIssue) else str(exc)
            return None, message

    def _markdown_preview(self, content) -> str:
        """Formatted Markdown for note Preview and source excerpts."""
        return ('<div class="oee-md text-sm leading-relaxed">'
                + _md_blocks(content.split("\n")) + "</div>")

    def notes_view(self, filename=None, *, creating=False, preview=False, filter_term=None) -> tuple[str, str]:
        try:
            view = self.study().resume(include_resource_notice=False)
            state, study_revision = view["state"], view["revision"]
        except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError, AttributeError):
            state, study_revision = {}, None
        work = state.get("work") if isinstance(state.get("work"), list) else []
        selection = state.get("selection") if isinstance(state.get("selection"), dict) else None
        names = self._note_names()
        displayed = ([name for name in names if matches_tokens(filter_term, name)]
                     if filter_term else list(names))
        scope = self.server.scope
        loaded = {}
        for name in names:
            raw, text = self._note_content(name)
            if raw is not None:
                loaded[name] = (raw, text)
        selected = None
        selected_error = None
        if filename is not None:
            if filename in loaded:
                selected = filename
            else:
                # Re-reading raises the same diagnostic the old note page gave
                # (missing, oversized or unsafe note) via the failure page.
                raw, content = read_note(self.root, note_path(filename))
                loaded[filename] = (raw, content)
                selected = filename
        elif loaded:
            selected = next((name for name in displayed if name in loaded), None)
        elif displayed:
            _raw, selected_error = self._note_content(displayed[0])

        def linked_count(name):
            return sum(1 for entry in work
                       if isinstance(entry, dict) and entry.get("path") == f"notes/{name}")

        rows = ""
        for name in displayed:
            active = not creating and selected == name
            if name in loaded:
                content = loaded[name][1]
                nbytes = len(content.encode("utf-8"))
                # The prototype shows the first line with leading #'s stripped.
                first_line = content.split("\n")[0].lstrip("#").strip() or "Empty note"
            else:
                nbytes = (self.root / "notes" / name).stat().st_size if (self.root / "notes" / name).exists() else 0
                first_line = "Empty note"
            count = linked_count(name)
            link_html = ""
            if count:
                link_html = (f'<span class="inline-flex items-center gap-0.5 shrink-0 font-mono">'
                             f'{icon("link", 10)}{count}</span>')
            marker = ' aria-current="page"' if active else ""
            rows += (
                f'<a href="{scope}notes/{quote(name, safe="")}"{marker} class="block w-full px-3 py-2.5 text-left '
                f'border-0 cursor-pointer transition-colors oee-note-row">'
                '<div class="flex items-center justify-between gap-2">'
                f'<span class="font-mono text-xs font-semibold truncate oee-note-name">{esc(name)}</span>'
                f'<span class="font-mono text-[11px] tabular-nums shrink-0 oee-muted">{nbytes} B</span></div>'
                '<div class="text-[11px] mt-0.5 flex items-center justify-between gap-2 oee-muted">'
                f'<span class="truncate">{esc(first_line)}</span>{link_html}</div></a>')
        if not rows:
            if filter_term:
                rows = (f'<p class="p-4 text-xs m-0 oee-muted">No notes match '
                        f'&ldquo;{esc(filter_term)}&rdquo;.</p>')
            else:
                rows = '<p class="p-4 text-xs m-0 oee-muted">No notes in this folder yet.</p>'
        filter_form = (
            f'<form method="post" action="{scope}notes-filter">'
            '<div class="p-2.5 border-b oee-line"><div class="relative">'
            + icon("search", 13, "absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none oee-muted")
            + hidden("csrf", self.server.csrf)
            + '<input type="search" name="q" maxlength="120" required placeholder="Filter notes…" '
              f'value="{esc(filter_term or "")}" '
              'aria-label="Filter notes" class="w-full pl-8 pr-2.5 py-1 text-xs">'
            + '</div></div></form>')
        left_pane = (
            '<aside class="lg:col-span-4 oee-panel overflow-hidden">'
            + filter_form
            + '<div class="divide-y max-h-[26rem] overflow-y-auto oee-line">'
            + rows + '</div></aside>')

        if creating:
            right_pane = (
                '<section class="lg:col-span-8 oee-panel p-4 space-y-3">'
                + self.post_form(
                    "new-note",
                    '<div class="flex items-center justify-between gap-2">'
                    '<h2 class="text-base font-bold m-0">New Markdown note</h2>'
                    f'<a href="{scope}notes" class="oee-btn oee-btn-secondary text-xs min-h-[1.85rem]">Cancel</a></div>'
                    + field("filename", "Markdown filename (without folder)", required=True,
                            placeholder="study-note.md", label_class="block text-xs font-semibold",
                            control_class="mt-1 w-full px-2.5 py-1.5 text-sm font-mono")
                    + '<label class="block text-xs font-semibold">'
                      '<span class="flex items-center justify-between"><span>Markdown text</span>'
                      f'<span class="font-mono tabular-nums text-[11px] oee-muted">'
                      f'Max {NOTE_BYTES} UTF-8 bytes</span></span>'
                      '<textarea name="text" rows="12" placeholder="# Topic summary&#10;&#10;Write down what you '
                      'understood or one question to verify…" class="mt-1 w-full p-2.5 text-xs leading-relaxed">\n</textarea></label>'
                    + '<div class="flex items-center justify-end gap-2">'
                      '<button type="submit" class="oee-btn">Create note</button></div>',
                    form_attrs=' class="space-y-3"')
                + '</section>')
        elif selected is not None:
            raw, content = loaded[selected]
            nbytes = len(content.encode("utf-8"))
            current_linked = bool(selection) and any(
                isinstance(entry, dict) and entry.get("path") == f"notes/{selected}"
                and same_topic(entry.get("topic"), selection) for entry in work)
            edit_current = '' if preview else ' aria-current="page"'
            preview_current = ' aria-current="page"' if preview else ''
            quoted = quote(selected, safe="")
            link_html = ""
            if selection:
                target = f'{selection["course"]} {selection["module"]}.{selection["lesson"]}'
                if current_linked:
                    link_html = (f'<button type="button" disabled class="oee-btn oee-btn-secondary text-xs '
                                 f'min-h-[1.85rem] px-2.5" title="Link notes/{esc(selected)} to {esc(target)}">'
                                 f'{icon("check", 12)}<span>Linked to {esc(target)}</span></button>')
                elif study_revision:
                    link_html = self.form_button(
                        "link", "", icon("link", 12) + f"<span>Link to {esc(target)}</span>",
                        "oee-btn oee-btn-secondary text-xs min-h-[1.85rem] px-2.5",
                        f' title="Link notes/{esc(selected)} to {esc(target)}"',
                        revision=study_revision, artifact=f"notes/{selected}")
            toolbar = (
                '<div class="flex flex-wrap items-center justify-between gap-2 pb-2.5 border-b oee-line">'
                '<div class="min-w-0"><div class="flex items-center gap-2">'
                + icon("notes", 15, cls="oee-accent")
                + f'<h2 class="font-mono text-sm font-bold m-0 truncate">{esc(selected)}</h2></div>'
                + '<div class="text-[11px] font-mono mt-0.5 flex flex-wrap items-center gap-x-2 oee-muted">'
                + f'<span>rev {esc(sha256(raw).hexdigest()[:10])}</span><span>·</span>'
                + f'<span class="tabular-nums">{nbytes} / {NOTE_BYTES} B</span></div></div>'
                + '<div class="flex flex-wrap items-center gap-1.5">'
                + '<div class="inline-flex rounded-md border p-0.5 oee-subtle">'
                + f'<a href="{scope}notes/{quoted}" class="px-2 py-0.5 rounded-md text-xs font-medium border-0 '
                  f'cursor-pointer oee-mode"{edit_current}>Markdown</a>'
                + f'<a href="{scope}notes/{quoted}/preview" class="px-2 py-0.5 rounded-md text-xs font-medium '
                  f'border-0 cursor-pointer oee-mode"{preview_current}>Preview</a>'
                + '</div>' + link_html + '</div></div>')
            if preview:
                editor_html = ('<div class="p-3.5 rounded-md border min-h-[16rem] oee-subtle">'
                               + self._markdown_preview(content) + '</div>')
            else:
                editor_html = (f'<textarea name="text" aria-label="Markdown text" rows="14" '
                               f'maxlength="{NOTE_BYTES}" class="w-full p-3 text-xs leading-relaxed">\n'
                               f'{esc(content)}</textarea>')
            editor_html += (
                '<div class="flex flex-wrap items-center justify-between gap-2">'
                  '<p class="text-[11px] m-0 oee-muted">Saved locally in '
                  f'<code class="oee-code-inline">notes/{esc(selected)}</code>. Use a local text editor '
                  'for larger or nested notes.</p>'
                + ('' if preview else
                   '<button type="submit" class="oee-btn">Save note</button>') + '</div>')
            editor_form = editor_html if preview else self.post_form(
                "edit-note", editor_html, form_attrs=' class="space-y-3"',
                filename=selected, revision=sha256(raw).hexdigest())
            right_pane = ('<section class="lg:col-span-8 oee-panel p-4 space-y-3">'
                          + toolbar + editor_form + '</section>')
        elif filter_term and not displayed:
            right_pane = ('<section class="lg:col-span-8 oee-panel p-4 space-y-3">'
                          f'<p class="text-sm m-0 oee-muted">No notes match '
                          f'&ldquo;{esc(filter_term)}&rdquo;.</p></section>')
        elif displayed:
            right_pane = ('<section class="lg:col-span-8 oee-panel p-4 space-y-3">'
                          f'<p role="alert" class="oee-alert text-xs m-0">{esc(selected_error or "This note cannot be opened here.")}</p>'
                          '</section>')
        else:
            right_pane = ('<section class="lg:col-span-8 oee-panel p-4 space-y-3">'
                          '<div class="py-8 text-center space-y-2">'
                          '<p class="text-sm m-0 oee-muted">No notes in this folder yet.</p>'
                          f'<a href="{scope}notes/new" class="oee-btn">Create your first note</a>'
                          '</div></section>')
        recovery = ""
        if exists(self.root / NOTE_RECOVERY):
            recovery = (
                '<details class="oee-panel p-3.5 text-xs">'
                '<summary class="font-semibold cursor-pointer">Recover a note after an interrupted or conflicting save</summary>'
                '<p class="mt-2 mb-0 leading-relaxed oee-muted">'
                'Stop Workspace sessions for this folder. In your file manager open '
                f'<code class="oee-code-inline">{esc(self.root / NOTE_RECOVERY)}</code> and show hidden files '
                'if needed. Open the folder for the note and compare '
                '<code class="oee-code-inline">draft.md</code> with '
                '<code class="oee-code-inline">previous.md</code> or the current note. Copy the version you '
                'want into the notes folder with a new Markdown filename, or merge it with the current note. '
                'Keep the saved copies until you finish recovering the text.</p></details>')
        body = ('<div class="space-y-4">'
                '<div class="flex flex-wrap items-end justify-between gap-3"><div>'
                '<p class="text-[11px] font-semibold uppercase tracking-wider m-0 oee-accent">'
                'Local Markdown Folder · notes/</p>'
                '<h1 class="text-2xl font-bold m-0 mt-0.5">Study notes</h1></div>'
                f'<a href="{scope}notes/new" class="oee-btn">{icon("plus", 14)}<span>New note</span></a></div>'
                '<div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">'
                + left_pane + right_pane + '</div>' + recovery + '</div>')
        return "Study notes", body

    def assessment(self, code, ident) -> tuple[str, str]:
        view = operations.read_assessment_requirements(self.root, code, ident, **self.options)
        scope = self.server.scope
        course_title = ""
        try:
            outline = self.study().outline(code)
            course_title = outline["course"].get("title", "")
            sidebar = self.course_sidebar(code, outline["course"], outline["state"],
                                          assessment_id=ident)
        except (EvidenceIssue, OSError, PublicationError, KeyError, TypeError, AttributeError):
            sidebar = ""
        breadcrumb = self.breadcrumbs(
            ("catalog", "Curriculum"),
            (f"course/{code}", code, True),
            (None, ident, True))
        outcome_chips = "".join(
            f'<span class="oee-chip font-mono">{esc(outcome)}</span>' for outcome in view["outcomeIds"])
        header = (
            '<section class="oee-panel p-4 flex flex-wrap items-start justify-between gap-3">'
            '<div class="space-y-1"><div class="flex flex-wrap items-center gap-1.5">'
            f'<span class="oee-chip oee-chip-accent font-mono">{esc(ident)}</span>'
            '<span class="oee-chip">Required</span>' + outcome_chips + '</div>'
            f'<h1 class="text-xl sm:text-2xl font-bold m-0">Assessment {esc(ident)}</h1>'
            f'<p class="text-xs m-0 oee-muted">{esc(code)} · {esc(course_title)}</p></div>'
            + self.form_button("start-attempt", "", icon("plus", 14) + "<span>Start a new attempt</span>",
                               "oee-btn shrink-0", "", course=code, assessment=ident)
            + '</section>')
        manual = view["applicability"] == "manual-resolution-required"
        notice_html = ""
        if manual and view.get("interpretationNotice"):
            notice_html = ('<div class="oee-notice text-xs space-y-1">'
                           '<div class="font-bold">Manual review required</div>'
                           f'<p class="m-0">{esc(view["interpretationNotice"])}</p></div>')
        requirements_rows = view["documents"] if manual else view["reviewedRequirements"]
        requirements_label = (lambda row: row.get("path", "")) if manual else \
            (lambda row: str(row.get("kind", "")).replace("-", " ").capitalize())
        excerpt_groups = ""
        if requirements_rows:
            excerpts = "".join(self.source_excerpt(row, requirements_label(row), index == 0)
                               for index, row in enumerate(requirements_rows))
            heading = "Source documents" if manual else "Reviewed source requirements"
            excerpt_groups += ('<div class="space-y-2">'
                               f'<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">{heading}</h2>' + excerpts + '</div>')
        if view["optionalPractice"]:
            excerpts = "".join(self.source_excerpt(row, "Optional practice") for row in view["optionalPractice"])
            excerpt_groups += ('<div class="space-y-2">'
                               '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">Optional practice</h2>' + excerpts + '</div>')

        def text_section(heading, value):
            rendered = (('<ul class="m-0 pl-4 space-y-1.5 text-sm">'
                         + "".join(f"<li>{esc(item)}</li>" for item in value) + "</ul>")
                        if isinstance(value, list) else
                        f'<p class="text-sm m-0 whitespace-pre-wrap leading-relaxed">{esc(value)}</p>')
            return ('<section class="oee-panel p-4 space-y-2">'
                    f'<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">{esc(heading.capitalize())}</h2>{rendered}</section>')

        attempts = self.records(ident)
        attempt_rows = self.assessment_attempt_rows(attempts)
        attempts_panel = (
            '<section class="oee-panel overflow-hidden">'
            '<div class="px-3.5 py-2 border-b flex items-center justify-between oee-subtle">'
            '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">'
            f'Attempts ({len(attempts)})</h2>'
            + self.form_button("start-attempt", "", "+ New",
                               "text-xs font-semibold bg-transparent border-0 p-0 cursor-pointer",
                               ' class="oee-accent"', course=code, assessment=ident)
            + '</div>'
            f'<div class="p-2.5 space-y-2">{attempt_rows}</div></section>')
        body = ('<div class="lg:flex lg:gap-5 items-start">' + sidebar
                + '<div class="flex-1 min-w-0 space-y-4">' + breadcrumb + header + notice_html
                + '<div class="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">'
                + '<div class="xl:col-span-8 space-y-3">'
                + text_section("work", view["work"])
                + text_section("criteria", view["criteria"])
                + text_section("evidence", view["evidence"])
                + excerpt_groups
                + '</div><div class="xl:col-span-4 space-y-3">' + attempts_panel + '</div>'
                + '</div></div></div>')
        return f"Assessment {ident}", body

    def assessment_attempt_rows(self, records) -> str:
        if not records:
            return ('<p class="text-xs m-0 p-1 oee-muted">'
                    'No matching attempts recorded yet.</p>')
        rows = ""
        for row in records:
            if row["outcome"] == "valid":
                ident = row["attemptId"]
                decision = (row.get("review") or {}).get("decision")
                chip_class = "oee-chip oee-chip-success" if decision == "met" else "oee-chip"
                rows += (
                    f'<a href="{self.server.scope}attempt/{esc(ident)}" class="block w-full p-2.5 rounded-md border '
                    f'text-left cursor-pointer hover:bg-[var(--surface-subtle)] transition-colors oee-surface oee-text">'
                    '<div class="flex items-center justify-between gap-2">'
                    f'<span class="inline-flex items-center gap-1 font-mono text-xs font-semibold oee-accent">{icon("evidence", 12)}{esc(str(ident)[:8])}…</span>'
                    f'<span class="{chip_class}">{esc(decision_label(decision))}</span></div>'
                    '<div class="text-[11px] font-mono mt-1 flex items-center justify-between oee-muted">'
                    f'<span>{esc(month_day(row.get("recordedAt")))}</span>'
                    f'<span>{row.get("artifactCount") or 0} files · {row.get("observationCount") or 0} obs.</span>'
                    '</div></a>')
            else:
                report = "".join(
                    f'<p class="m-0"><strong>{esc(item["code"])}</strong> {esc(item["message"])}</p>'
                    for item in row.get("findings") or [])
                rows += (
                    '<div class="oee-alert text-xs space-y-1">'
                    f'<code class="block font-mono text-[11px] break-all">{esc(row["record"] or "Attempt")}</code>'
                    f'{report}</div>')
        return rows

    def source_excerpt(self, row, label, open_first=False) -> str:
        link = external(row["sourceUrl"], "Open canonical source (online)",
                        cls="inline-flex items-center gap-1 text-xs font-medium",
                        icon_size=11, online=False)
        open_attr = " open" if open_first else ""
        return (f'<details class="oee-panel p-3.5"{open_attr}>'
                f'<summary class="text-sm font-semibold cursor-pointer">{esc(label)}</summary>'
                '<div class="mt-2.5 space-y-2">'
                f'{link}'
                f'{self._markdown_preview(row["markdown"])}'
                '</div></details>')

    def records(self, assessment=None):
        records = operations.evidence_status(self.root, **self.options)["records"]
        if assessment is None:
            return records
        return [row for row in records if row["record"]
                and Path(row["record"]).parent.name == assessment]

    EVIDENCE_FILTERS = ("all", "valid", "issues", "unevaluated", "met")

    def evidence(self, filter_mode="all") -> tuple[str, str] | None:
        if filter_mode not in self.EVIDENCE_FILTERS:
            return None
        records = self.records()
        eligible = [row for row in records if row["outcome"] == "valid"]
        scope = self.server.scope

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
        # Tab order from EvidenceView.tsx.
        tabs_spec = (("all", "All records"), ("valid", "Valid"), ("unevaluated", "Unevaluated"),
                     ("met", "Reported met"), ("issues", "Issues"))
        tabs = ['<div role="tablist" aria-label="Filter evidence records" class="flex flex-wrap gap-1.5">']
        for mode, label in tabs_spec:
            active = filter_mode == mode
            href = "evidence" if mode == "all" else f"evidence/{mode}"
            tabs.append(
                f'<a href="{scope}{href}" role="tab" aria-selected="{"true" if active else "false"}" '
                f'class="px-2.5 py-1 rounded-md text-xs font-semibold border cursor-pointer transition-colors oee-tab">{esc(label)} <span class="font-mono tabular-nums">({counts[mode]})</span></a>')
        tabs.append("</div>")

        rows = ""
        for row in filtered:
            if row["outcome"] == "valid":
                ident = row["attemptId"]
                row_decision = decision(row)
                chip_class = "oee-chip"
                if row_decision == "met":
                    chip_class += " oee-chip-success"
                elif row_decision == "not-met":
                    chip_class += " oee-chip-error"
                outcomes = ", ".join(row.get("outcomeIds") or []) or "No outcomes"
                rows += (
                    '<div class="px-4 py-3 flex flex-wrap sm:flex-nowrap items-center justify-between gap-3 '
                    'hover:bg-[var(--surface-subtle)] transition-colors oee-line">'
                    '<div class="flex items-start gap-2.5 min-w-0 flex-1">'
                    + f'<input type="checkbox" name="attempt" value="{esc(ident)}" checked '
                      f'aria-label="Include {esc(row["assessmentId"])} {esc(ident)} in export" '
                      f'class="mt-0.5 w-5 h-5 shrink-0 cursor-pointer">'
                    + f'<a href="{scope}attempt/{esc(ident)}" class="text-left min-w-0 flex-1 bg-transparent '
                      f'border-0 p-0 cursor-pointer oee-text">'
                      '<div class="flex flex-wrap items-center gap-2">'
                      f'<span class="inline-flex items-center gap-1 font-mono text-sm font-bold oee-accent">{icon("evidence", 13)}{esc(row["assessmentId"])}</span>'
                      f'<code class="font-mono text-xs truncate oee-muted">{esc(ident)}</code></div>'
                      '<div class="text-xs mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 oee-muted">'
                      f'<span class="font-mono">{esc(month_day(row.get("recordedAt")))}</span><span>·</span>'
                      f'<span>{row.get("artifactCount") or 0} file(s)</span><span>·</span>'
                      f'<span>{row.get("observationCount") or 0} observation(s)</span><span>·</span>'
                      f'<span class="font-mono">{esc(outcomes)}</span></div></a></div>'
                      '<div class="flex items-center gap-2 shrink-0">'
                      f'<span class="{chip_class}">{esc(decision_label(row_decision))}</span>'
                      f'<a href="{scope}attempt/{esc(ident)}" aria-label="Open attempt {esc(ident)}" '
                      f'class="oee-btn-ghost w-7 h-7 inline-flex items-center justify-center rounded-md '
                      f'border-0 cursor-pointer">{icon("chevron-right", 15)}</a></div></div>')
            else:
                release_html = ""
                if row.get("releaseId") and row["releaseId"] != self.server.release:
                    release_html = (f'<p class="text-xs m-0">Recorded for release '
                                    f'<code class="oee-code-inline">{esc(row["releaseId"])}</code>. '
                                    f'The original source is unavailable in this session.</p>')
                findings_html = "".join(
                    f'<p class="text-xs m-0"><code class="oee-code-inline">{esc(item["code"])}</code> '
                    f'{esc(item["message"])}</p>' for item in row.get("findings") or [])
                rows += (
                    '<div class="px-4 py-3 space-y-1.5 oee-line oee-error-bg">'
                    '<div class="flex flex-wrap items-center justify-between gap-2">'
                    f'<span class="inline-flex items-center gap-1.5 font-mono text-xs font-bold break-all oee-error-border">{icon("alert", 14)}{esc(row["record"] or "")}</span>'
                    '<span class="oee-chip oee-chip-error">Invalid record</span></div>'
                    f'{release_html}{findings_html}</div>')
        listing = (
            '<section class="lg:col-span-8 oee-panel overflow-hidden">'
            '<div class="px-4 py-2 border-b flex items-center justify-between text-xs font-semibold oee-subtle oee-muted">'
            f'<span>Attempt records ({len(filtered)})</span><span>Release {esc(self.server.release)}</span></div>'
            + (f'<div class="divide-y oee-line">{rows}</div>' if rows else
               '<p class="p-4 text-xs m-0 oee-muted">No matching attempts recorded.</p>')
            + '</section>')
        export_panel = ""
        if eligible:
            # Single checkbox set: the attempt rows are the only inputs, so
            # ticking/unticking there is the one selection the server sees.
            export_panel = (
                '<aside class="lg:col-span-4 space-y-3"><section class="oee-panel p-4 space-y-3">'
                '<div><h2 class="text-sm font-bold m-0">Export selected attempts</h2>'
                '<p class="text-xs m-0 mt-1 leading-relaxed oee-muted">'
                f'Tick attempts in the list to include them. Creates a new local JSON file '
                f'in <code class="oee-code-inline">exports/</code> with the selected records. '
                f'{esc(EXPORT_PRIVACY_NOTICE)}</p></div>'
                + field("filename", "Export filename", required=True, value="evidence.json",
                        placeholder="evidence.json", label_class="block text-xs font-semibold",
                        control_class="mt-1 w-full px-2.5 py-1.5 text-xs font-mono")
                + f'<button type="submit" class="oee-btn w-full">{icon("download", 14)}'
                  f'<span>Write local JSON export</span></button>'
                + '</section></aside>')
        else:
            export_panel = '<aside class="lg:col-span-4 space-y-3"></aside>'
        grid = ('<div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">'
                + listing + export_panel + '</div>')
        if eligible:
            # One form wraps records + export panel so the row checkboxes
            # submit together with the panel's filename and export button.
            grid = (f'<form method="post" action="{scope}export">'
                    + hidden("csrf", self.server.csrf) + grid + '</form>')
        body = ('<div class="space-y-4"><div>'
                '<p class="text-[11px] font-semibold uppercase tracking-wider m-0 oee-accent">'
                'Local Evidence Records · evidence/</p>'
                '<h1 class="text-2xl font-bold m-0 mt-0.5">Evidence</h1></div>'
                '<p class="oee-notice text-xs m-0">Attempt records show evidence preparation and reported '
                'evaluations. Course completion is undetermined. Reviewer identity is unverified.</p>'
                + "".join(tabs) + grid + '</div>')
        return "Evidence", body

    def attempt_path(self, ident) -> Path:
        candidates = EvidenceService(self.root, **self.options).paths()
        return operations.find_attempt(ident, candidates)

    def attempt(self, ident) -> tuple[str, str]:
        view = operations.read_attempt(self.root, self.attempt_path(ident), **self.options)
        evaluation = view["evaluation"]
        context = dict(attempt=ident, revision=view["revision"])
        scope = self.server.scope
        note_names = self._note_names()
        artifact_values = [(item.get("value") if isinstance(item, dict) else str(item))
                           for item in view["artifacts"]]
        if artifact_values:
            items = ""
            for path in artifact_values:
                name = path[len("notes/"):] if path.startswith("notes/") else None
                if name and name in note_names:
                    items += (f'<li><a href="{scope}notes/{quote(name, safe="")}" class="inline-flex items-center '
                              f'gap-1 px-2 py-1 rounded-md border text-xs font-mono cursor-pointer '
                              f'hover:bg-[var(--surface-subtle)] oee-surface oee-accent">'
                              f'{icon("link", 11)}<span>{esc(path)}</span></a></li>')
                else:
                    items += f'<li><span class="oee-chip font-mono">{icon("link", 11)}{esc(path)}</span></li>'
            artifacts_html = f'<ul class="list-none m-0 p-0 flex flex-wrap gap-1.5">{items}</ul>'
        else:
            artifacts_html = '<p class="text-xs m-0 oee-muted">No files attached.</p>'
        if view["observations"]:
            observations_html = (
                '<ul class="list-none m-0 p-0 space-y-1.5">' + "".join(
                    '<li class="p-2.5 rounded-md border text-xs space-y-1 oee-subtle">'
                    f'<span class="oee-chip font-mono">{esc(item["kind"])}</span>'
                    f'<p class="m-0 leading-relaxed">{esc(item["summary"])}</p></li>'
                    for item in view["observations"]) + '</ul>')
        else:
            observations_html = ('<p class="text-xs m-0 oee-muted">'
                                 'No observations recorded yet.</p>')
        quick_picks = ""
        if note_names:
            pick_forms = []
            for name in note_names[:3]:
                pick_forms.append(self.form_button(
                    "add-evidence", "", f"notes/{esc(name)}",
                    "px-1.5 py-0.5 rounded-md border text-[11px] font-mono cursor-pointer hover:bg-[var(--surface-hover)] oee-surface oee-text",
                    attempt=ident, revision=view["revision"], artifact=f"notes/{name}",
                    kind="self-note", observation=""))
            quick_picks = ('<div class="flex flex-wrap items-center gap-1">'
                           '<span class="text-[11px] oee-muted">Quick pick:</span>'
                           + "".join(pick_forms) + '</div>')
        evidence_form = self.form_button(
            "add-evidence",
            '<div class="text-xs font-bold">Add evidence</div>'
            '<div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">'
            + field("artifact", "Existing local file path", placeholder="projects/my-work.md",
                    label_class="block text-xs font-semibold",
                    control_class="mt-1 w-full px-2.5 py-1.5 text-xs font-mono")
            + choices("kind", "Observation type", {"self-note": "Self note", "automated-check": "Automated check"},
                      label_class="block text-xs font-semibold",
                      control_class="mt-1 w-full px-2.5 py-1.5 text-xs")
            + '</div>'
            + field("observation", "Observation", multiline=True, rows=3,
                    placeholder="Record what was verified, reproduced, or observed…",
                    label_class="block text-xs font-semibold",
                    control_class="mt-1 w-full p-2 text-xs"),
            icon("plus", 13) + "<span>Add evidence</span>", "oee-btn", "",
            form_attrs=' class="space-y-2.5"', **context)
        # The prototype's bordered box becomes a wrapper div: the quick-pick
        # mini-forms are siblings of the add-evidence form (no nested forms),
        # so they follow it inside the same box.
        evidence_form = ('<div class="p-3 rounded-md border space-y-2.5 oee-subtle">'
                         + evidence_form + quick_picks + '</div>')
        checkboxes = "".join(
            checkbox("outcome", outcome, outcome, checked=outcome in view["outcomeIds"],
                     input_class="w-4 h-4")
            for outcome in view["assessmentOutcomeIds"])
        scope_form = self.form_button(
            "scope-attempt",
            '<fieldset class="p-2.5 rounded-md border m-0 flex flex-wrap gap-3 oee-subtle">'
            '<legend class="text-xs font-semibold px-1">Outcome IDs addressed</legend>'
            + checkboxes + '</fieldset>',
            "Update outcome scope", "oee-btn oee-btn-secondary", form_attrs=' class="space-y-2.5"', **context)
        decision = evaluation["decision"] if evaluation else None
        chip_class = "oee-chip"
        if decision == "met":
            chip_class += " oee-chip-success"
        elif decision == "not-met":
            chip_class += " oee-chip-error"
        header_chip_icon = icon("check", 11) if decision == "met" else ""
        reported = ""
        if evaluation:
            def row_dt(label, value, *, cls="font-semibold"):
                return ('<div class="flex justify-between gap-2">'
                        f'<dt class="oee-muted">{esc(label)}</dt>'
                        f'<dd class="m-0 {cls}">{esc(value)}</dd></div>')
            evaluation_rows = (
                row_dt("Evaluator kind", evaluation["evaluatorKind"], cls="font-semibold capitalize")
                + row_dt("Reviewer label", evaluation["reviewerLabel"], cls="font-semibold text-right")
                + row_dt("Recorded review date", evaluation["reviewedAt"], cls="font-mono text-[11px]"))
            evaluation_rows += ('<div class="pt-1 border-t oee-line">'
                                '<dt class="font-semibold mb-0.5">Criteria summary</dt>'
                                f'<dd class="m-0">{esc(evaluation["criteriaSummary"])}</dd></div>')
            if evaluation.get("limitations"):
                evaluation_rows += ('<div><dt class="font-semibold mb-0.5">Limitations</dt>'
                                    f'<dd class="m-0">{esc(evaluation["limitations"])}</dd></div>')
            reported = (
                '<div class="p-3 rounded-md border space-y-2 text-xs oee-subtle">'
                f'<dl class="m-0 space-y-1.5">{evaluation_rows}</dl>'
                + self.form_button("clear-evaluation", "", "Clear reported evaluation",
                                   "oee-btn oee-btn-danger w-full mt-2", "", **context)
                + '</div>')
        editor = self.form_button(
            "evaluate",
            choices("decision", "Decision", {"": "Choose a decision", **{
                key: label for key, label in DECISIONS.items() if key is not None}},
                label_class="block text-xs font-semibold",
                control_class="mt-1 w-full px-2.5 py-1.5 text-xs")
            + choices("evaluator", "Evaluator kind",
                      {"": "Choose evaluator kind", "self": "Self", "human": "Human reviewer"},
                      label_class="block text-xs font-semibold",
                      control_class="mt-1 w-full px-2.5 py-1.5 text-xs")
            + field("reviewer", "Reviewer label", required=True, placeholder="Local learner (self-declared)",
                    label_class="block text-xs font-semibold",
                    control_class="mt-1 w-full px-2.5 py-1.5 text-xs")
            + field("criteria", "Criteria summary", required=True,
                    placeholder="Which criteria were checked and how",
                    label_class="block text-xs font-semibold",
                    control_class="mt-1 w-full px-2.5 py-1.5 text-xs")
            + field("limits", "Limitations", placeholder="Remaining caveats or unverified aspects",
                    label_class="block text-xs font-semibold",
                    control_class="mt-1 w-full px-2.5 py-1.5 text-xs"),
            "Save reported evaluation", "oee-btn w-full", "",
            form_attrs=' class="mt-3 space-y-2.5"', **context)
        breadcrumb = self.breadcrumbs(
            ("evidence", "Evidence"),
            ("assessment/" + view["assessmentId"], view["assessmentId"], True),
            (None, f'{str(ident)[:8]}…', True))
        body = (
            '<div class="space-y-4">' + breadcrumb
            + '<section class="oee-panel p-4 flex flex-wrap items-start justify-between gap-3">'
              '<div class="space-y-1 min-w-0"><div class="flex flex-wrap items-center gap-1.5">'
            + f'<span class="oee-chip oee-chip-accent font-mono">{esc(view["assessmentId"])}</span>'
            + f'<span class="{chip_class}">{header_chip_icon}{esc(decision_label(decision))}</span>'
            + f'<span class="oee-chip font-mono">release {esc(view["source"]["releaseId"])}</span></div>'
            + f'<h1 class="text-xl sm:text-2xl font-bold m-0">Attempt for {esc(view["assessmentId"])}</h1>'
            + f'<p class="text-xs font-mono m-0 break-all oee-muted">'
              f'{esc(ident)} · recorded {esc(view["recordedAt"])}</p></div>'
            + f'<a href="{scope}assessment/{esc(view["assessmentId"])}" class="oee-btn oee-btn-secondary '
              f'text-xs shrink-0">Assessment requirements</a></section>'
            + '<div class="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">'
            + '<div class="lg:col-span-7 space-y-4">'
            + '<section class="oee-panel p-4 space-y-2.5">'
              '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">Outcome scope</h2>'
            + scope_form + '</section>'
            + '<section class="oee-panel p-4 space-y-3">'
              '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">'
              'Evidence preparation</h2>'
            + '<div class="space-y-1.5"><div class="text-xs font-semibold">'
              f'Attached local files ({len(artifact_values)})</div>{artifacts_html}</div>'
            + '<div class="space-y-1.5"><div class="text-xs font-semibold">'
              f'Observations ({len(view["observations"])})</div>{observations_html}</div>'
            + evidence_form
            + '</section></div>'
            + '<div class="lg:col-span-5 space-y-4"><section class="oee-panel p-4 space-y-3">'
              '<div class="flex items-center justify-between gap-2">'
              '<h2 class="text-xs font-bold uppercase tracking-wider m-0 oee-muted">'
              'Reported evaluation</h2>'
            + f'<span class="{chip_class}">{header_chip_icon}{esc(decision_label(decision))}</span></div>'
            + '<p class="oee-notice text-xs m-0">Reviewer identity is unverified. '
              'Course completion is undetermined.</p>'
            + reported
            + '<details class="rounded-md border p-3 oee-line"'
            + ("" if evaluation else " open") + '>'
              f'<summary class="text-xs font-bold cursor-pointer">'
              f'{"Update reported evaluation" if evaluation else "Report an evaluation"}</summary>'
            + editor + '</details></section></div></div></div>')
        return f'Attempt for {view["assessmentId"]}', body

    def quick_jump(self, encoded_term=None) -> tuple[str, str] | None:
        """Quick-jump palette port: server-side list in the prototype overlay.

        Empty term lists the first items exactly as the palette does on open;
        a term filters with the prototype's every-token rule over the same
        search text. The first item carries the active style (the prototype
        also supports arrow-key selection, which needs JavaScript).
        """
        if encoded_term is None:
            term = ""
        else:
            if "/" in encoded_term:
                return None
            term = unquote(encoded_term)
            if quote(term, safe="") != encoded_term or not term.strip() or len(term) > 120:
                return None
            term = term.strip()
        tokens = term.casefold().split()
        cap = 12 if not tokens else 14
        items = []  # (group, label, meta, path, search_text)

        def offer(group, label, meta, path, search_text):
            if tokens and not all(token in search_text for token in tokens):
                return False
            items.append((group, label, meta, path, search_text))
            return len(items) >= cap

        document = self.study().catalog()
        programs = document.get("programs") if isinstance(document, dict) else None
        course_rows = []
        if isinstance(programs, list):
            for program in programs:
                if isinstance(program, dict):
                    for course in program.get("courses", []) if isinstance(program.get("courses"), list) else []:
                        if isinstance(course, dict):
                            course_rows.append((course, program.get("code", ""), program.get("title", "")))
        outlines = {}
        try:
            outlines = self.study().courses()
        except (EvidenceIssue, OSError, PublicationError):
            outlines = {}
        done = False
        for course, program_code, _program_title in course_rows:
            if done:
                break
            code = course["code"]
            if offer("Courses", f'{code} · {course["title"]}',
                     f'{program_code} · {course.get("membership", "")}',
                     f'course/{code}',
                     f'{code} {course["title"]} {program_code}'.casefold()):
                break
            outline = outlines.get(code) if isinstance(outlines, dict) else None
            modules = outline.get("modules") if isinstance(outline, dict) else course.get("modules", [])
            for module in modules or []:
                if done:
                    break
                for lesson in module.get("lessons", []) if isinstance(module.get("lessons"), list) else []:
                    locator = f'{code} {module["number"]}.{lesson["ordinal"]}'
                    if offer("Topics", f'{locator} · {lesson["title"]}', module.get("title", ""),
                             topic_route(code, module["number"], lesson["ordinal"]),
                             f'{locator} {lesson["title"]} {module.get("title", "")}'.casefold()):
                        done = True
                        break
            if done:
                break
            # Assessments of this course come after its topics in the palette.
            # Reading every course export is expensive, so only courses the
            # query can plausibly name are opened (code/title match, an
            # assessment-style code in the term, or the word "assessment").
            query = term.casefold()
            wanted = (not tokens or query in code.casefold()
                      or query in str(course.get("title", "")).casefold()
                      or "assessment" in tokens
                      or code.casefold() in query)
            if not wanted:
                match = re.search(r"[A-Z]{2,6}[1-9][0-9]*", term.upper())
                wanted = bool(match and match[0] == code)
            if not wanted:
                continue
            try:
                source_course = operations.read_course(self.root, code, **self.options)
            except (EvidenceIssue, OSError, PublicationError):
                continue
            for ident in sorted(source_course.get("assessments", {})):
                value = source_course["assessments"][ident]
                if offer("Assessments", f'{ident} · Requirements',
                         f'{code} · {", ".join(value.get("outcomeIds", []))}',
                         f'assessment/{ident}',
                         f'{ident} {code} {" ".join(value.get("outcomeIds", []))} assessment'.casefold()):
                    done = True
                    break
        if not done:
            for name in self._note_names():
                if offer("Notes", name, f'notes/{name}', f'notes/{quote(name, safe="")}',
                         f'{name} note markdown'.casefold()):
                    break
        if len(items) < cap:
            for row in self._records_safe():
                if not isinstance(row, dict):
                    continue
                valid = row.get("outcome") == "valid" and row.get("attemptId")
                meta = decision_label((row.get("review") or {}).get("decision")) if valid else "Validation issue"
                path = f'attempt/{row["attemptId"]}' if valid else "evidence"
                if offer("Attempts", f'{row.get("assessmentId", "Attempt")} · {str(row.get("attemptId") or "")[:8]}',
                         meta, path,
                         f'{row.get("assessmentId", "")} {row.get("attemptId", "")} attempt evidence'.casefold()):
                    break
        scope = self.server.scope
        rows = ""
        for index, (group, label, meta, path, _text) in enumerate(items):
            active = index == 0
            highlight = "oee-highlight" if active else "oee-text"
            rows += (
                f'<a href="{scope}{esc(path)}" class="w-full flex items-center justify-between gap-2 px-2.5 '
                f'py-1.5 rounded-md text-left cursor-pointer border-0 {highlight}">'
                '<div class="min-w-0">'
                f'<div class="text-sm font-medium truncate">{esc(label)}</div>'
                f'<div class="text-xs truncate oee-muted">{esc(meta)}</div></div>'
                f'<span class="oee-chip shrink-0">{esc(group)}</span></a>')
        if not rows:
            rows = ('<p class="text-xs px-3 py-4 m-0 oee-muted">'
                    'No matching courses, topics, notes, or evidence records.</p>')
        body = (
            '<div class="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-3 oee-scrim">'
            '<div role="dialog" aria-modal="true" aria-label="Quick jump navigation" '
            'class="oee-panel w-full max-w-lg overflow-hidden shadow-lg">'
            '<form method="post" action="' + scope + 'search" class="flex items-center gap-2 px-3 py-2 border-b oee-line">'
            + icon("search", 15, cls="oee-muted")
            + hidden("csrf", self.server.csrf)
            + '<input type="text" name="q" maxlength="120" required autocomplete="off" autofocus '
              f'value="{esc(term)}" placeholder="Jump to course, lesson, note, assessment, or attempt…" '
              'aria-label="Quick jump" class="w-full border-0 bg-transparent text-sm py-1 focus:outline-none oee-jump-input">'
            + f'<a href="{scope}" aria-label="Close quick jump" class="oee-btn-ghost w-6 h-6 inline-flex '
              f'items-center justify-center rounded-md border-0 cursor-pointer">{icon("x", 14)}</a>'
            + '</form>'
            f'<div class="max-h-72 overflow-y-auto p-1.5">{rows}</div>'
            '<div class="px-3 py-1.5 border-t flex items-center justify-between text-[11px] oee-subtle oee-muted">'
            '<span>Tab to move · Enter to open</span></div>'
            '</div></div>')
        return "Quick jump", body

    def get(self, route) -> tuple[str, str] | None:
        def done(result, section):
            return None if result is None else (*result, section)

        if route == "":
            return done(self.home(), "home")
        if route == "catalog":
            return done(self.catalog(), "catalog")
        if route.startswith("catalog/filter/"):
            term = decode_path_term(route[len("catalog/filter/"):])
            return done(self.catalog(filter_term=term), "catalog") if term is not None else None
        if route.startswith("catalog/"):
            key = route[8:]
            if re.fullmatch(r"[a-z]{2,6}", key):
                return done(self.catalog(key), "catalog")
            return None
        if route == "notes":
            return done(self.notes_view(), "notes")
        if route == "notes/new":
            return done(self.notes_view(creating=True), "notes")
        if route.startswith("notes/filter/"):
            term = decode_path_term(route[len("notes/filter/"):])
            return done(self.notes_view(filter_term=term), "notes") if term is not None else None
        if route == "evidence":
            return done(self.evidence(), "evidence")
        if route.startswith("evidence/"):
            mode = route[9:]
            if mode in self.EVIDENCE_FILTERS:
                return done(self.evidence(mode), "evidence")
            return None
        if route == "collaboration":
            return done(self.collaboration(), "")
        if route == "search":
            return done(self.quick_jump(), "")
        if route.startswith("search/"):
            return done(self.quick_jump(route[7:]), "")
        if route.startswith("course/") and COURSE.fullmatch(route[7:]):
            return done(self.course(route[7:]), "catalog")
        if match := TOPIC.fullmatch(route):
            return done(self.topic(match["course"], int(match["module"]), int(match["lesson"])), "catalog")
        if route.startswith("assessment/") and (match := ASSESSMENT.fullmatch(route[11:])):
            return done(self.assessment(match["course"], match[0]), "evidence")
        if match := ATTEMPT.fullmatch(route):
            return done(self.attempt(match[1]), "evidence")
        if route.startswith("notes/"):
            rest = route[6:]
            preview = rest.endswith("/preview") and rest.count("/") == 1
            encoded = rest[:-len("/preview")] if preview else rest
            decoded = unquote(encoded)
            if quote(decoded, safe="") == encoded and "/" not in decoded:
                return done(self.notes_view(decoded, preview=preview), "notes")
        return None

    def post(self, action, form, selected) -> tuple[str, str]:
        if action in ("catalog-filter", "notes-filter"):
            term = form["q"].strip()
            base = "catalog" if action == "catalog-filter" else "notes"
            if not term:
                return base, "Enter something to filter by."
            if len(term) > 120:
                invalid("Keep the filter within 120 characters.", "WSB001")
            return base + "/filter/" + quote(term, safe=""), ""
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
        if action == "collab-start":
            participants = self._collab_int(
                form["participants"], "participant limit", MIN_PARTICIPANTS, MAX_PARTICIPANTS)
            expiry = self._collab_int(
                form["expiry_hours"], "invitation expiry in hours",
                MIN_INVITE_HOURS, MAX_INVITE_HOURS)
            try:
                manager = self._collab_manager(
                    {"participants": participants, "expiry_hours": expiry})
                started = manager.start()
            except CollabError as exc:
                invalid(f"Collaboration could not start: {exc}", "WSB001")
            return "collaboration", ("Collaboration session is starting." if started
                                     else "Collaboration session is already active.")
        if action.startswith("collab-"):
            try:
                manager = self._collab_manager()
                if action == "collab-approve":
                    role = form["role"]
                    if role not in GUEST_ROLES:
                        invalid("Choose Viewer or Collaborator.", "WSB001")
                    manager.approve(form["participant"], role)
                    notice = "Guest approved."
                elif action == "collab-reject":
                    manager.reject(form["participant"])
                    notice = "Guest rejected."
                elif action == "collab-role":
                    role = form["role"]
                    if role not in GUEST_ROLES:
                        invalid("Choose Viewer or Collaborator.", "WSB001")
                    manager.set_role(form["participant"], role)
                    notice = "Participant role updated."
                elif action == "collab-remove":
                    manager.remove(form["participant"])
                    notice = "Participant removed."
                elif action == "collab-invite":
                    expiry = self._collab_int(
                        form["expiry_hours"], "invitation expiry in hours",
                        MIN_INVITE_HOURS, MAX_INVITE_HOURS)
                    manager.add_invite(expiry)
                    notice = "Invitation created."
                elif action == "collab-revoke":
                    manager.revoke_invite(form["digest"])
                    notice = "Invitation revoked."
                elif action == "collab-chat":
                    text = form["text"]
                    if not text.strip():
                        invalid("Write a message before sending.", "WSB001")
                    if len(text) > MAX_CHAT_CHARS:
                        invalid(f"Keep messages within {MAX_CHAT_CHARS} characters.", "WSB001")
                    manager.send_chat(text)
                    notice = "Message sent to the room."
                elif action == "collab-end":
                    manager.end()
                    notice = "Collaboration session ended."
                else:  # pragma: no cover - ACTION_FIELDS gates the action names
                    invalid("Unknown collaboration action.", "WSB001")
            except CollabError as exc:
                invalid(f"Collaboration action could not finish: {exc}", "WSB001")
            return "collaboration", notice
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
            # Row checkboxes submit one value per selected attempt; deduplicate
            # defensively. The operations layer still rejects duplicate IDs
            # for direct callers.
            selected = list(dict.fromkeys(selected))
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
        body = ('<h1 class="text-xl sm:text-2xl font-bold m-0">Workspace action unavailable</h1>'
                f'<div role="alert" class="oee-alert text-sm"><p class="m-0">{esc(message)}</p></div>')
        if draft is not None:
            body += ('<p class="text-sm m-0 oee-muted">Copy your draft before reopening the note.</p>'
                     + field("draft", "Unsaved Markdown text", value=draft, multiline=True,
                             label_class="block text-xs font-semibold",
                             control_class="w-full p-3 text-xs leading-relaxed"))
        return status, self.page("Workspace action unavailable", body)
