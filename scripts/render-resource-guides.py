#!/usr/bin/env python3
"""Render portable Markdown guides from the public OEE resource catalogue.

No third-party dependencies. Course identities use the one verified offline
Toolkit v2 export through the existing Workspace resource checker.
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import re
import tempfile
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPPINGS = ROOT / "resources" / "mappings"
CATALOG = ROOT / "resources" / "catalog"
GUIDES = ROOT / "resources" / "guides"
CATALOG_URL = "https://github.com/0xbuffdev/oee-workspace/blob/main/"


def load_catalog():
    result = {}
    for path in sorted(CATALOG.rglob("*.json")):
        item = json.loads(path.read_text(encoding="utf-8"))
        rid = item["id"]
        if rid in result:
            raise ValueError("Duplicate resource: " + rid)
        result[rid] = (item, path.relative_to(ROOT).as_posix())
    return result


def describe_part(part):
    kind = part["type"]
    if kind in ("chapters", "projects"):
        noun = "Chapter" if kind == "chapters" else "Project"
        nums = part["numbers"]
        return (noun if len(nums) == 1 else noun + "s") + " " + ", ".join(str(n) for n in nums)
    if kind in ("section-titles", "topics"):
        noun = "Sections" if kind == "section-titles" else "Topics"
        return noun + " " + ", ".join("“" + title + "”" for title in part["titles"])
    if kind == "section-range":
        return "Sections “" + part["start"] + "” through “" + part["end"] + "”"
    raise ValueError("Unknown locator type: " + str(kind))


ACCESS = {"free": "Free", "mixed": "Partly free", "paid": "Paid"}
SUPPLEMENT = "These readings give extra detail. Start with the course text for this topic."
CHECKED = "Reviewers checked the sources and sections. Reading alone earns no credit."


def readings(module, catalog, lesson=None):
    """Keep the same lesson order, labels and instructions in both views."""
    rows = []
    for entry in module["resources"]:
        number = entry.get("lesson", {}).get("number")
        if lesson is not None and number not in (None, lesson):
            continue
        item, path = catalog[entry["resource"]]
        cue, instruction = load_checker().reading_instruction(entry)
        rows.append({
            "item": item, "mapping": entry, "path": path, "lesson": number,
            "locator": describe_part(entry["part"]), "access": ACCESS[item["access"]["mode"]],
            "cue": cue or "Reference", "instruction": instruction,
            "checked": CHECKED if entry["verification"] == "verified" else "Review pending",
        })
    # Module-wide references follow the readings chosen for the individual topic.
    return sorted(rows, key=lambda row: (row["lesson"] is None, row["lesson"] or 0))


def access_label(item):
    access = item["access"]
    links = []
    if access.get("url"):
        links.append("[Official source](" + access["url"] + ")")
    if access.get("freeMaterialsUrl"):
        links.append("[Free companion materials](" + access["freeMaterialsUrl"] + ")")
    if not links:
        links.append("No public source link recorded")
    return ACCESS[access["mode"]] + " · " + " · ".join(links)


def render(mapping, catalog, source):
    canon = mapping["curriculum"]
    course = canon["course"]
    url = "https://github.com/" + canon["repository"] + "/blob/" + source["originCommit"] + "/" + canon["path"]
    lines = [
        "# " + course + " — Resource study guide",
        "",
        "[Open the course](" + url + "). It lists the work you need to submit. "
        "The readings below are optional. You can study without buying a book.",
        "",
        CHECKED if mapping["status"] == "reviewed" else "Draft for review only.",
        "",
        "**Curriculum release:** " + canon["releaseId"],
        "",
        "**Manifest SHA-256:** " + canon["manifestSha256"],
        "",
        "**Map status:** " + mapping["status"].capitalize(),
    ]
    for module in mapping["modules"]:
        lines.extend(["", f"## Module {module['number']} — {module['title']}", "",
                      "**Module coverage:** " + module["coverage"].capitalize()])
        previous = object()
        for row in readings(module, catalog):
            entry, item = row["mapping"], row["item"]
            number = row["lesson"]
            if number != previous:
                heading = (f"{module['number']}.{number} {entry['lesson']['title']}"
                           if number is not None else "For the whole module")
                lines.extend(["", "### " + heading])
                if number is not None and row["cue"] != "Start here":
                    lines.extend(["", SUPPLEMENT])
                previous = number
            edition = " (edition " + str(item["edition"]) + ")" if item.get("edition") else ""
            lines.extend([
                "",
                f"- **{row['cue']}.** {row['instruction']}",
                f"  - {item['title']}{edition}. {row['locator']}",
                "  - " + access_label(item),
                "  - [Catalogue record](" + CATALOG_URL + row["path"] + ")",
            ])
            if item["access"].get("notes"):
                lines.append("  - " + item["access"]["notes"])
        if module.get("gap"):
            lines.extend(["", "**Notes on this module:** " + module["gap"]])
    lines.extend([
        "", "## Keeping notes", "",
        "Use `resources.md` to record which edition you used or what you read instead. "
        "Keep your work for each assessment with the evidence the course asks for.", "",
    ])
    return "\n".join(lines)


@functools.lru_cache(maxsize=1)
def load_checker():
    spec = importlib.util.spec_from_file_location(
        "oee_workspace_guide_resource_checker", ROOT / "scripts" / "check-resources.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def outputs(course_filter, lock, store):
    catalog = load_catalog()
    checker = load_checker()
    found = False
    for path in sorted(MAPPINGS.rglob("*.json")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("unsafe resource map entry")
        mapping = json.loads(path.read_text(encoding="utf-8"))
        findings = checker.Check()
        if not checker.validate_map_shape(mapping, {k: v[0] for k, v in catalog.items()},
                                          findings, str(path)):
            raise ValueError("invalid resource map: " + "; ".join(findings.errors[:3]))
        code = mapping["curriculum"]["course"]
        if course_filter and code != course_filter:
            continue
        found = True
        if mapping.get("status") != "reviewed":
            raise ValueError(
                f"unreviewed_map: {code} resource map must be reviewed before "
                "publishing a study guide"
            )
        verified = checker.check_pinned_map(
            mapping, lock or Path.cwd() / "oee-curriculum.lock.json", store)
        program = re.match(r"^[A-Z]+", code).group()
        yield GUIDES / program / (code + ".md"), render(mapping, catalog, verified["source"])
    if course_filter and not found:
        raise ValueError("No public resource map exists for " + course_filter)


def verified_guide_path(path: Path, *, create: bool = False) -> None:
    """Reject symlink redirection for repository-owned generated guides."""
    if GUIDES.is_symlink():
        raise ValueError("unsafe guide root: symlink")
    if create and not GUIDES.exists():
        GUIDES.mkdir()
    if GUIDES.exists() and not GUIDES.is_dir():
        raise ValueError("guide root is not a directory")
    parent = path.parent
    if parent.parent != GUIDES or not re.fullmatch(r"[A-Z]{2,4}", parent.name):
        raise ValueError("guide output must use its canonical program directory")
    if parent.is_symlink():
        raise ValueError("unsafe guide directory: symlink")
    if create and not parent.exists():
        parent.mkdir()
    if parent.exists() and not parent.is_dir():
        raise ValueError("guide destination parent is not a directory")
    if path.is_symlink():
        raise ValueError("unsafe guide output: symlink")


def atomic_write_guide(path: Path, content: str) -> None:
    """Atomically update a repository-owned generated guide, never a learner log."""
    verified_guide_path(path, create=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        # Recheck before the commit step; os.replace does not follow a target symlink.
        verified_guide_path(path)
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--write", action="store_true", help="regenerate all committed guides")
    modes.add_argument("--check", action="store_true", help="verify all guides match their mappings")
    modes.add_argument("--stdout", action="store_true", help="print one course guide")
    parser.add_argument("--course", help="course code (required with --stdout)")
    parser.add_argument("--lock", type=Path, default=None,
                        help="reviewed OEE curriculum lock (current directory by default)")
    parser.add_argument("--store", type=Path, default=None,
                        help="existing trusted installed-release store")
    args = parser.parse_args()
    if args.stdout and not args.course:
        parser.error("--stdout requires --course")
    if args.course and not re.fullmatch(r"[A-Z]{2,4}[1-9][0-9]*", args.course):
        parser.error("invalid course code")
    if args.check and args.course:
        parser.error("--check validates all guides; omit --course")
    try:
        results = list(outputs(args.course, args.lock, args.store))
        if args.stdout:
            if len(results) != 1:
                raise ValueError("Expected exactly one mapped course")
            sys.stdout.write(results[0][1])
            return 0
        expected = set()
        errors = []
        for path, content in results:
            expected.add(path)
            verified_guide_path(path, create=args.write)
            if args.write:
                atomic_write_guide(path, content)
                print("Generated " + str(path.relative_to(ROOT)))
            elif not path.is_file() or path.read_text(encoding="utf-8") != content:
                errors.append("Guide missing or stale: " + str(path.relative_to(ROOT)))
        if args.check:
            if GUIDES.is_symlink():
                raise ValueError("unsafe guide root: symlink")
            for path in sorted(GUIDES.rglob("*.md")):
                if path.is_symlink():
                    errors.append("Unsafe symlinked guide: " + str(path.relative_to(ROOT)))
                elif path not in expected:
                    errors.append("Unmapped guide: " + str(path.relative_to(ROOT)))
            for error in errors:
                print("ERROR: " + error, file=sys.stderr)
            print(f"Guide check: {len(results)} mapped course(s), {len(errors)} issue(s)")
        return 1 if errors else 0
    except (ValueError, KeyError, OSError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
