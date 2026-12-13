"""Offline comparison of both signed releases for the official smoke test only."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS = ROOT / "tests/fixtures/2026.11.1"
LOCK = "oee-curriculum.lock.json"
CHANGED = set("""
SEF1 SEF2 SEF4 SEF5 SEF6 SEF7 SEF9 SEF10 SEF11
APP2 APP4 APP8 APP14 APP16 APP20 SYS1 SYS4 SYS8 AI1 AI3
""".split())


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


def install_previous(folder, assets, store, installer):
    from oee_toolkit.release_archive import install_verified_archive

    key_name = "oee-steward-ed25519-public.pem"
    # November has the same approved steward key. Never take a trust root
    # from the historical fixture or expose it as an installer selection.
    digest = "57441494eb69c2ff9cb3f6029c8adc3c6a56f8c6ecabc43196c9b686e5959a6c"
    read = installer["software_selection"]()["verified_asset"]
    archive = read(folder / "oee-curriculum-2026.11.1.tar", 3768320,
                   "931b30209a2727717af331f4fd46bfc8e637c94c4d1d95d08d6ffeee753c78d2")
    claims = read(folder / "oee-curriculum-2026.11.1.attestation.json", 216,
                  "03399b3a7b1f049ff2e09481d59dc58cc239e29130aace248e3358487d922203")
    signature = read(folder / "oee-curriculum-2026.11.1.sig", 64,
                     "8e2230b570ef555892bd387c141a7d948b4ca9f94179d0db2f6b4587befc3b47")
    install_verified_archive(archive, digest, claims, signature, assets[key_name], store)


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
            if source.release_id == "2026.12.1":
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

    renderer = runpy.run_path(str(ROOT / "scripts/render-resource-guides.py"))
    mapping = json.loads((PREVIOUS / "SEF1.json").read_bytes())
    checker = renderer["load_checker"]()
    findings = checker.Check()
    catalog = checker.validate_catalog(findings)
    require(checker.validate_map_shape(mapping, catalog, findings, "November SEF1")
            and not findings.errors, "invalid archived map or catalog")
    verified = checker.check_pinned_map(mapping, PREVIOUS / LOCK, store)
    text = renderer["render"](mapping, renderer["load_catalog"](), verified["source"])
    require(text == (PREVIOUS / "SEF1.md").read_text(encoding="utf-8"),
            "November reading plan changed")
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
    for option in ("artifacts", "previous", "store"):
        parser.add_argument("--" + option, required=True, type=Path)
    args = parser.parse_args()
    installer = runpy.run_path(str(ROOT / "scripts/install-official-curriculum.py"))
    installer["software_selection"]()["verify_toolkit"]()
    assets = installer["read_and_hash_assets"](args.artifacts)
    installer["verify_official_signature"](assets)
    verify_rejections(assets, installer)
    install_previous(args.previous, assets, args.store, installer)
    consumer = runpy.run_path(str(ROOT / "scripts/verify-oee-export.py"))
    checker = runpy.run_path(str(ROOT / "scripts/verify-assessment-context.py"))
    verify_guide(args.store, consumer)
    old = inventory(PREVIOUS / LOCK, args.store, consumer, checker)
    new = inventory(ROOT / LOCK, args.store, consumer, checker)
    require(list(old) == list(new) and len(new) == 76, "catalog order changed")
    for code in new:
        require(old[code]["course"] != new[code]["course"]
                and old[code]["membership"] == new[code]["membership"]
                and old[code]["prerequisites"] == new[code]["prerequisites"],
                f"{code} unexpected source, membership or prerequisite change")
    changes = {code: sorted(set(new[code]["required"]) - set(old[code]["required"]))
               for code in new if new[code]["required"] != old[code]["required"]}
    require(changes.keys() == CHANGED and sum(map(len, changes.values())) == 30,
            "assessment replacements changed")
    for courses, outcomes in ((old, 1205), (new, 1234)):
        require(sum(c["outcomes"] for c in courses.values()) == outcomes
                and sum(len(c["required"]) for c in courses.values()) == 456
                and sum(len(c["prerequisites"]) for c in courses.values()) == 169,
                "unexpected outcome, assessment or prerequisite count")
    comparison = sha256(checker["canonical"]([old, new])).hexdigest()
    # The two reviewed sets of per-course context digests bind the exact
    # assessment IDs, outcome links and documents, including linked briefs.
    require(comparison == "257ee341aa7d5a00d4133967a4eb237a83ee93fa566a076119697f78c0d8b4e7",
            "per-course inventory differs from the reviewed signed pair")
    print(json.dumps({"programs": 5, "courses": len(new), "prerequisiteEdges": 169,
                      "outcomes": 1234, "requiredAssessments": 456, "newIds": changes,
                      "comparisonSha256": comparison}))


if __name__ == "__main__":
    main()
