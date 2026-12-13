"""Check the December editorial proposal without promoting it to a learner map."""
from __future__ import annotations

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
        self.assertEqual(links[1, 1][0]["resource"], "R97")
        self.assertEqual(links[1, 6][0]["resource"], "R98")
        self.assertEqual({r["resource"] for r in links[8, 5]}, {"R99", "R100"})
        for entry in links[8, 5]:
            self.assertEqual(entry["outcomeIds"], ["SEF1-O8"])
            self.assertEqual(entry["assessmentIds"], ["SEF1-AS4"])
        expected = {(m, i) for m, size in enumerate((6, 5, 4, 6, 4, 6, 6, 5), 1)
                    for i in range(1, size + 1)}
        self.assertEqual(expected - links.keys(), {(6, 6)})
        self.assertIn("6.6", self.mapping["modules"][5]["gap"])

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
