"""Check the December editorial proposal without promoting it to a learner map."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from oee_workspace import operations
from oee_workspace.evidence import load_reader

ROOT = Path(__file__).resolve().parents[1]
DRAFT = ROOT / "resources/editorial/SEF1-2026.12.1-DRAFT.json"
REVIEW = DRAFT.with_name("SEF1-2026.12.1-REVIEW.md")
LOCK = ROOT / "oee-curriculum.lock.json"


class DecemberResources(unittest.TestCase):
    def setUp(self):
        self.mapping = json.loads(DRAFT.read_bytes())
        self.reader = load_reader()

    def test_optional_references_and_explicit_gaps(self):
        findings = self.reader.Check()
        catalog = self.reader.validate_catalog(findings)
        self.assertTrue(self.reader.validate_map_shape(
            self.mapping, catalog, findings, DRAFT.name), findings.errors)
        self.assertFalse(findings.errors)
        self.assertEqual(self.mapping["status"], "draft")
        self.assertEqual(len(findings.warnings), 8)
        links = {}
        for module in self.mapping["modules"]:
            self.assertEqual(module["coverage"], "partial")
            for entry in module["resources"]:
                key = module["number"], entry["lesson"]["number"]
                links.setdefault(key, []).append(entry)
                self.assertEqual(entry["verification"], "review-needed")
                self.assertEqual(catalog[entry["resource"]]["access"]["mode"], "free")
        self.assertEqual([r["resource"] for r in links[1, 1]], ["R101", "R269", "R97"])
        self.assertEqual(links[1, 2][0]["resource"], "R101")
        self.assertEqual([r["resource"] for r in links[1, 6]], ["R102", "R98"])
        self.assertEqual({r["resource"] for r in links[8, 5]}, {"R99", "R100"})
        for entry in links[8, 5]:
            self.assertEqual(entry["outcomeIds"], ["SEF1-O8"])
            self.assertEqual(entry["assessmentIds"], ["SEF1-AS4"])
        self.assertIn("6.6", self.mapping["modules"][5]["gap"])

    def test_first_steps_reach_the_assigned_pages(self):
        catalog = self.reader.validate_catalog(self.reader.Check())
        readings = {(m["number"], e["lesson"]["number"]): e
                    for m in self.mapping["modules"] for e in m["resources"]
                    if e["purpose"].startswith("Start here.")}
        for key, page in {
            (1, 1): "whats-the-big-picture.md#solution-to-card-puzzles",
            (1, 3): "getting-started.md#why-does-adding-one-more-dot-double-the-number-of-possible-patterns",
            (1, 4): "numbers.md#representing-whole-numbers-in-binary",
            (1, 5): "text.md#ascii",
            (2, 1): "DIGI_3.html#xtocid91603", (2, 3): "DIGI_3.html#xtocid91603",
            (3, 3): "DIGI_9.html#xtocid92146",
            (4, 2): "DIGI_9.html#xtocid92141", (4, 3): "DIGI_9.html#xtocid92142",
            (6, 1): "program-instructions.md",
        }.items():
            record = catalog[readings[key]["resource"]]
            self.assertTrue(record["access"]["url"].endswith("/" + page), key)
        self.assertEqual({catalog[e["resource"]]["verification"]["status"]
                          for m in self.mapping["modules"] for e in m["resources"]},
                         {"verified"})
        self.assertIn("Complete a truth table", readings[2, 4]["part"]["titles"][0])

    def test_review_counts_lessons_once_and_separates_supplements(self):
        review = REVIEW.read_text(encoding="utf-8")
        self.assertIn(sha256(DRAFT.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), review)
        decisions = {}
        links = {}
        for module in self.mapping["modules"]:
            for row in module["resources"]:
                key = f"{module['number']}.{row['lesson']['number']}"
                links.setdefault(key, []).append(row)
        for line in review.splitlines():
            if not line.startswith("| ") or not line[2:3].isdigit():
                continue
            key, topic, decision, sources, reason = (v.strip() for v in line.strip("|").split("|"))
            self.assertNotIn(key, decisions)
            self.assertTrue(topic and reason)
            self.assertIn(decision, ("Start", "Gap", "Course"))
            decisions[key] = decision
            entries = links.get(key, [])
            self.assertEqual(sources, ", ".join(r["resource"] for r in entries) or "—")
            starts = [i for i, r in enumerate(entries) if r["purpose"].startswith("Start here.")]
            self.assertEqual(starts, [0] if decision == "Start" else [], key)
            if decision == "Course":
                self.assertFalse(entries, key)
        self.assertEqual(len(decisions), 42)
        self.assertEqual(decisions["1.1"], "Start")
        self.assertEqual(decisions["6.6"], "Course")
        self.assertEqual(decisions["6.5"], "Start")
        self.assertEqual({key for key, value in decisions.items() if value == "Course"},
                         {"6.2", "6.3", "6.4", "6.6", "7.2"})
        self.assertIn(f"{sum(map(len, links.values()))} optional references", review)
        for key, entries in links.items():
            self.assertEqual(len(entries), len({row["resource"] for row in entries}), key)
        self.assertTrue(links.keys() <= decisions.keys())
        for label, total in (("Start", 37), ("Course", 5), ("Gap", 0)):
            self.assertEqual(list(decisions.values()).count(label), total)

    def test_draft_cannot_attach_or_publish_even_if_misplaced(self):
        with tempfile.TemporaryDirectory() as folder:
            maps = Path(folder)
            (maps / "SEF").mkdir()
            (maps / "SEF/SEF1.json").write_bytes(DRAFT.read_bytes())
            with patch.object(operations, "MAPS", maps):
                guide, notice = operations.study_guide("SEF1", {}, LOCK, None)
                self.assertIsNone(guide)
                self.assertIn("not reviewed", notice)
            renderer = operations.guide_renderer()
            with patch.object(renderer, "MAPPINGS", maps):
                with self.assertRaisesRegex(ValueError, "unreviewed_map"):
                    list(renderer.outputs("SEF1", LOCK, None))

    @unittest.skipUnless(os.getenv("OEE_TEST_SIGNED_RELEASE") == "1",
                         "requires installed signed curriculum and Toolkit")
    def test_every_locator_and_outcome_pair_matches_signed_source(self):
        runtime = os.getenv("OEE_BROWSER_TEST_RUNTIME")
        store = Path(runtime) / "store" if runtime else None
        checked = self.reader.check_pinned_map(self.mapping, LOCK, store)
        review = REVIEW.read_text(encoding="utf-8")
        expected = {f"{number}.{lesson['ordinal']}": lesson["title"].split("**")[1]
                    for number, module in checked["modules"].items()
                    for lesson in module["lessons"]}
        actual = {line.split("|")[1].strip(): line.split("|")[2].strip()
                  for line in review.splitlines() if line.startswith("| ") and line[2:3].isdigit()}
        self.assertEqual(actual, expected)
        for module in self.mapping["modules"]:
            source = checked["modules"][module["number"]]
            for entry in module["resources"]:
                with self.subTest(module=module["number"], resource=entry["resource"]):
                    outcomes = set(entry["outcomeIds"])
                    self.assertLessEqual(outcomes, set(source["outcomeIds"]))
                    for assessment in entry["assessmentIds"]:
                        target = checked["assessments"][assessment]
                        self.assertTrue(target["required"])
                        self.assertLessEqual(outcomes, set(target["outcomeIds"]))


if __name__ == "__main__":
    unittest.main()
