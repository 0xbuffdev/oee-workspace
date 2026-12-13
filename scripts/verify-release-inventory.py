"""Verify every signed course and its navigation and assessment context offline."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT / "tests/fixtures/2026.11.1"
LOCK = "oee-curriculum.lock.json"


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def verify_rejections(assets, installer):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    wrong_key = Ed25519PublicKey.from_public_bytes(bytes(range(32))).public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    tar = "oee-curriculum-2026.12.1.tar"
    archive = assets[tar]
    altered = bytes([archive[0] ^ 1]) + archive[1:]
    for name, alternative in [("oee-steward-ed25519-public.pem", wrong_key), (tar, altered)]:
        try:
            installer["verify_official_signature"]({**assets, name: alternative})
        except ValueError:
            continue
        raise AssertionError("accepted altered " + name)


def inventory(lock, store, consumer, checker):
    from oee_toolkit.assessment_context import export_assessment_context
    from oee_toolkit.navigation import export_navigation
    from oee_toolkit.release_source import export_release_course, resolve_release

    source = resolve_release(lock, store)
    navigation = export_navigation(source)
    hashes = checker["manifest_hashes"](navigation["source"], source.manifest)
    programs = navigation["programs"]
    require([(p["code"], len(p["courses"])) for p in programs] ==
            [("SEF", 11), ("APP", 21), ("SYS", 10), ("AI", 20), ("SEC", 14)],
            "unexpected program order or sizes")
    courses = {}
    expected = consumer["load_lock"](lock)
    for program in programs:
        for course in program["courses"]:
            code = course["code"]
            export = export_release_course(source, code)
            checked = consumer["check_export"](export, expected)
            context = export_assessment_context(source, code)
            checker["check_context"](context, export, hashes)
            require(code not in courses and checked["course"] == code
                    and course["courseSha256"] == checked["source"]["courseSha256"]
                    and course["prerequisites"] == export["course"]["prerequisites"]
                    and course["status"] == export["course"]["status"] == "draft",
                    f"{code} navigation disagrees with export")
            for module, row in zip(course["modules"], export["modules"], strict=True):
                require(all(module[k] == row[k] for k in ("number", "title", "outcomeIds"))
                        and [lesson["ordinal"] for lesson in module["lessons"]] ==
                        [lesson["ordinal"] for lesson in row["lessons"]],
                        f"{code} module or lesson locators changed")
            require(context["applicability"] == "manual-resolution-required"
                    and context["reviewedRanges"] == [], f"{code} unexpected index")
            courses[code] = {
                "prerequisites": course["prerequisites"],
                "membership": course["membership"],
                "outcomes": len(checked["outcomes"]),
                "required": [a["id"] for a in export["assessments"] if a["required"]],
                "course": course["courseSha256"],
                "context": context["contextSha256"],
            }
    return courses


def verify_guide(store, consumer):
    from oee_toolkit.release_source import export_release_course, resolve_release

    mapping = json.loads((PREVIOUS / "SEF1.json").read_bytes())
    current = export_release_course(resolve_release(ROOT / LOCK, store), "SEF1")
    checked = consumer["check_export"](current, consumer["load_lock"](ROOT / LOCK))
    try:
        consumer["check_map"](mapping, checked)
    except consumer["ContractError"] as error:
        require(error.code == "WSX013", "expected a release identity mismatch")
    else:
        raise AssertionError("November resource map accepted on December source")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("artifacts", "store"):
        parser.add_argument("--" + option, required=True, type=Path)
    args = parser.parse_args()
    installer = runpy.run_path(str(ROOT / "scripts/install-official-curriculum.py"))
    installer["software_selection"]()["verify_toolkit"]()
    assets = installer["read_and_hash_assets"](args.artifacts)
    installer["verify_official_signature"](assets)
    verify_rejections(assets, installer)
    consumer = runpy.run_path(str(ROOT / "scripts/verify-oee-export.py"))
    checker = runpy.run_path(str(ROOT / "scripts/verify-assessment-context.py"))
    verify_guide(args.store, consumer)
    courses = inventory(ROOT / LOCK, args.store, consumer, checker)
    require(len(courses) == 76 and sum(c["outcomes"] for c in courses.values()) == 1234
            and sum(len(c["required"]) for c in courses.values()) == 456
            and sum(len(c["prerequisites"]) for c in courses.values()) == 169,
            "unexpected course, outcome, assessment or prerequisite count")
    # Pin each course's membership, prerequisites, content and assessment context.
    digest = sha256(checker["canonical"](courses)).hexdigest()
    require(digest == "7e3ed82b093355a7b8fc329792c0c94874c777ea4f39d83ceab5ba68bfc7da4e",
            "per-course inventory differs from the reviewed signed release")
    print(json.dumps({"programs": 5, "courses": len(courses), "prerequisiteEdges": 169,
                      "outcomes": 1234, "requiredAssessments": 456, "inventorySha256": digest}))


if __name__ == "__main__":
    main()
