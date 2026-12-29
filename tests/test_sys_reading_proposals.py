"""Check SYS proposals against their review records and the signed course."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from oee_workspace import operations
from oee_workspace.evidence import load_reader
from test_sef_reading_proposals import decisions

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "oee-curriculum.lock.json"
RELEASE = "2026.12.1"
EDITORIAL = ROOT / "resources" / "editorial"
INDEX = EDITORIAL / f"SYS-{RELEASE}.md"
DRAFT = EDITORIAL / f"SYS1-{RELEASE}-DRAFT.json"
REVIEW = EDITORIAL / f"SYS1-{RELEASE}-REVIEW.md"


class SYSReadingProposals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = load_reader()
        cls.draft = json.loads(DRAFT.read_bytes())
        cls.rows = list(decisions(REVIEW))

    def test_only_registered_release_and_course_are_visible(self):
        self.assertEqual(operations.reading_preview_path("SYS1", RELEASE), DRAFT)
        self.assertNotIn("SYS2", self.reader.preview_paths(RELEASE))
        self.assertEqual(self.reader.preview_paths("2026.11.1"), {})
        for code in ("SYS2", "SYS01", "../SYS1", "APP1"):
            self.assertIsNone(operations.reading_preview_path(code, RELEASE))

    def test_review_and_index_reconcile_every_lesson(self):
        check = self.reader.Check()
        catalog = self.reader.validate_catalog(check)
        self.assertTrue(self.reader.validate_map_shape(self.draft, catalog, check, DRAFT.name),
                        check.errors)
        self.assertFalse(check.errors)
        self.assertEqual(self.draft["status"], "draft")
        self.assertEqual(self.draft["curriculum"]["course"], "SYS1")
        self.assertEqual(self.draft["curriculum"]["releaseId"], RELEASE)
        record = REVIEW.read_text(encoding="utf-8")
        self.assertIn(sha256(DRAFT.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), record)
        for key in ("courseSha256", "manifestSha256"):
            self.assertIn(self.draft["curriculum"][key], record)
        entries = {}
        for module in self.draft["modules"]:
            self.assertEqual(module["coverage"], "partial")
            for item in module["resources"]:
                key = f'{module["number"]}.{item["lesson"]["number"]}'
                self.assertNotIn(key, entries)
                entries[key] = item
        self.assertEqual(len({item["resource"] for item in entries.values()}), 29)
        self.assertEqual(Counter(r[2] for r in self.rows), {"Start": 34, "Course": 4})
        self.assertEqual(len({r[0] for r in self.rows}), 38)
        self.assertIn("1.1", entries)
        for key, title, state, rid, note in self.rows:
            if state == "Course":
                self.assertEqual(rid, "—")
                self.assertIn("SYS1-AS", note)
                continue
            item = entries.pop(key)
            self.assertEqual(item["lesson"]["title"].split("**")[1], title)
            self.assertEqual(item["resource"], rid)
            self.assertEqual(item["verification"], "review-needed")
            self.assertTrue(item["purpose"].startswith("Start here. "))
            self.assertEqual(catalog[rid]["access"]["mode"], "free")
            self.assertIn(catalog[rid]["access"]["url"], note)
            self.assertIn(item["part"]["titles"][0], note)
            self.assertIn(item["purpose"].removeprefix("Start here. "), note)
        self.assertFalse(entries)
        index = INDEX.read_text(encoding="utf-8")
        line = next(s for s in index.splitlines() if s.startswith("| [SYS1]"))
        self.assertIn(REVIEW.name, line)
        self.assertIn(DRAFT.name, line)
        self.assertTrue(line.endswith("| 38 | 34 | 4 | 0 | 0 | 34 |"))

    def test_review_cannot_skip_the_free_first_lesson(self):
        candidate = deepcopy(self.draft)
        candidate["status"] = "reviewed"
        candidate["modules"][0]["resources"].pop(0)
        check = self.reader.Check()
        self.assertFalse(self.reader.validate_map_shape(
            candidate, self.reader.validate_catalog(check), check, DRAFT.name))
        self.assertTrue(any("first SYS lesson needs a free start" in e for e in check.errors))
        self.assertTrue(any("require verified recommendations" in e for e in check.errors))

    @unittest.skipUnless(os.getenv("OEE_TEST_SIGNED_RELEASE") == "1", "signed release required")
    def test_signed_lessons_and_required_assessments(self):
        runtime = os.getenv("OEE_BROWSER_TEST_RUNTIME")
        store = Path(runtime) / "store" if runtime else None
        checked = self.reader.check_pinned_map(self.draft, LOCK, store)
        expected = [(f"{n}.{lesson['ordinal']}", lesson["title"].split("**")[1])
                    for n, module in checked["modules"].items() for lesson in module["lessons"]]
        self.assertEqual([(r[0], r[1]) for r in self.rows], expected)
        assessments = set()
        for module in self.draft["modules"]:
            current = checked["modules"][module["number"]]
            for entry in module["resources"]:
                outcomes = set(entry["outcomeIds"])
                self.assertTrue(outcomes)
                self.assertLessEqual(outcomes, set(current["outcomeIds"]))
                for aid in entry["assessmentIds"]:
                    assessments.add(aid)
                    assessment = checked["assessments"][aid]
                    self.assertTrue(assessment["required"])
                    self.assertLessEqual(outcomes, set(assessment["outcomeIds"]))
        self.assertEqual(assessments, {f"SYS1-AS{n}" for n in (2, 3, 4, 5)})
