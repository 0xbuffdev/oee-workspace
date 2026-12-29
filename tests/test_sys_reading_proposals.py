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
# Number of distinct sources, course-only decisions and linked assessments.
PROPOSALS = {
    "SYS1": (29, {"7.1", "7.3", "7.4", "7.5"}, {2, 3, 4, 5}),
    "SYS2": (43, {"7.6", "8.3", "9.1", "9.3", "9.5"}, {1, 2, 3, 4}),
}


class SYSReadingProposals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = load_reader()
        cls.proposals = {}
        for code in PROPOSALS:
            draft = EDITORIAL / f"{code}-{RELEASE}-DRAFT.json"
            review = EDITORIAL / f"{code}-{RELEASE}-REVIEW.md"
            cls.proposals[code] = draft, json.loads(draft.read_bytes()), review

    def test_only_registered_release_and_course_are_visible(self):
        for code, (path, _, _) in self.proposals.items():
            self.assertEqual(operations.reading_preview_path(code, RELEASE), path)
        self.assertNotIn("SYS10", self.reader.preview_paths(RELEASE))
        self.assertEqual(self.reader.preview_paths("2026.11.1"), {})
        for code in ("SYS10", "SYS01", "../SYS1", "APP1"):
            self.assertIsNone(operations.reading_preview_path(code, RELEASE))

    def test_review_and_index_reconcile_every_lesson(self):
        check = self.reader.Check()
        catalog = self.reader.validate_catalog(check)
        index = INDEX.read_text(encoding="utf-8")
        counts = Counter()
        for code, (path, draft, review) in self.proposals.items():
            with self.subTest(course=code):
                self.assertTrue(self.reader.validate_map_shape(draft, catalog, check, path.name),
                                check.errors)
                self.assertEqual(draft["status"], "draft")
                self.assertEqual(draft["curriculum"]["course"], code)
                self.assertEqual(draft["curriculum"]["releaseId"], RELEASE)
                record = review.read_text(encoding="utf-8")
                data = path.read_bytes().replace(b"\r\n", b"\n")
                self.assertIn(sha256(data).hexdigest(), record)
                for key in ("courseSha256", "manifestSha256"):
                    self.assertIn(draft["curriculum"][key], record)
                entries = {}
                for module in draft["modules"]:
                    self.assertEqual(module["coverage"], "partial")
                    for item in module["resources"]:
                        key = f'{module["number"]}.{item["lesson"]["number"]}'
                        self.assertNotIn(key, entries)
                        entries[key] = item
                sources, course_only, _ = PROPOSALS[code]
                self.assertEqual(len({item["resource"] for item in entries.values()}), sources)
                self.assertIn("1.1", entries)
                rows = list(decisions(review))
                self.assertEqual(len({r[0] for r in rows}), len(rows))
                self.assertEqual({r[0] for r in rows if r[2] == "Course"}, course_only)
                starts = len(entries)
                for key, title, state, rid, note in rows:
                    counts[state] += 1
                    if state == "Course":
                        self.assertEqual(rid, "—")
                        self.assertIn(f"{code}-AS", note)
                        continue
                    self.assertEqual(state, "Start")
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
                line = next(s for s in index.splitlines() if s.startswith(f"| [{code}]"))
                self.assertIn(review.name, line)
                self.assertIn(path.name, line)
                self.assertEqual([int(v) for v in line.strip("|").split("|")[2:]],
                                 [len(rows), starts, len(course_only), 0, 0, starts])
        self.assertEqual(counts, {"Start": 83, "Course": 9})
        self.assertFalse(check.errors)

    def test_review_cannot_skip_the_free_first_lesson(self):
        path, draft, _ = self.proposals["SYS2"]
        candidate = deepcopy(draft)
        candidate["status"] = "reviewed"
        candidate["modules"][0]["resources"].pop(0)
        check = self.reader.Check()
        self.assertFalse(self.reader.validate_map_shape(
            candidate, self.reader.validate_catalog(check), check, path.name))
        self.assertTrue(any("first SYS lesson needs a free start" in e for e in check.errors))
        self.assertTrue(any("require verified recommendations" in e for e in check.errors))

    @unittest.skipUnless(os.getenv("OEE_TEST_SIGNED_RELEASE") == "1", "signed release required")
    def test_signed_lessons_and_required_assessments(self):
        runtime = os.getenv("OEE_BROWSER_TEST_RUNTIME")
        store = Path(runtime) / "store" if runtime else None
        for code, (_, draft, review) in self.proposals.items():
            with self.subTest(course=code):
                checked = self.reader.check_pinned_map(draft, LOCK, store)
                expected = [(f"{n}.{lesson['ordinal']}", lesson["title"].split("**")[1])
                            for n, module in checked["modules"].items()
                            for lesson in module["lessons"]]
                self.assertEqual([(r[0], r[1]) for r in decisions(review)], expected)
                assessments = set()
                for module in draft["modules"]:
                    current = checked["modules"][module["number"]]
                    for entry in module["resources"]:
                        outcomes = set(entry["outcomeIds"])
                        self.assertTrue(outcomes)
                        self.assertLessEqual(outcomes, set(current["outcomeIds"]))
                        self.assertTrue(entry["assessmentIds"])
                        for aid in entry["assessmentIds"]:
                            assessments.add(aid)
                            assessment = checked["assessments"][aid]
                            self.assertTrue(assessment["required"])
                            self.assertLessEqual(outcomes, set(assessment["outcomeIds"]))
                self.assertEqual(assessments, {f"{code}-AS{n}" for n in PROPOSALS[code][2]})
