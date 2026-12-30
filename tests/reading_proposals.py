"""Shared reading proposal checks for program indexes and signed courses."""
from collections import Counter, defaultdict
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


class ProposalChecks:
    """Programs supply course expectations and the two lesson totals."""

    @classmethod
    def setUpClass(cls):
        cls.reader = load_reader()
        cls.proposals = {}
        for code in cls.expected:
            draft = EDITORIAL / f"{code}-{RELEASE}-DRAFT.json"
            review = EDITORIAL / f"{code}-{RELEASE}-REVIEW.md"
            cls.proposals[code] = draft, json.loads(draft.read_bytes()), review

    def test_only_registered_release_and_course_are_visible(self):
        for code, (path, _, _) in self.proposals.items():
            self.assertEqual(operations.reading_preview_path(code, RELEASE), path)
        self.assertEqual({code for code in self.reader.preview_paths(RELEASE)
                          if code.startswith(self.program)}, set(self.expected))
        self.assertEqual(self.reader.preview_paths("2026.11.1"), {})
        for code in self.unregistered:
            self.assertIsNone(operations.reading_preview_path(code, RELEASE))

    def test_review_and_index_reconcile_every_lesson(self):
        check = self.reader.Check()
        catalog = self.reader.validate_catalog(check)
        index = (EDITORIAL / f"{self.program}-{RELEASE}.md").read_text(encoding="utf-8")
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
                entries = defaultdict(list)
                for module in draft["modules"]:
                    self.assertEqual(module["coverage"], "partial")
                    for item in module["resources"]:
                        key = f'{module["number"]}.{item["lesson"]["number"]}'
                        entries[key].append(item)
                sources, course_only, _ = self.expected[code]
                links = [item for group in entries.values() for item in group]
                self.assertEqual(len({item["resource"] for item in links}), sources)
                self.assertIn("1.1", entries)
                rows = list(decisions(review))
                self.assertEqual(len({r[0] for r in rows}), len(rows))
                self.assertEqual({r[0] for r in rows if r[2] == "Course"}, course_only)
                starts = sum(self.reader.reading_instruction(item)[0] == "Start here"
                             for item in links)
                self.assertEqual(starts, len(entries))
                for key, title, state, rid, note in rows:
                    counts[state] += 1
                    if state == "Course":
                        self.assertNotIn(key, entries)
                        self.assertEqual(rid, "—")
                        self.assertIn(f"{code}-AS", note)
                        continue
                    self.assertEqual(state, "Start")
                    items = entries.pop(key)
                    self.assertEqual([item["resource"] for item in items], rid.split(", "))
                    for position, item in enumerate(items):
                        self.assertEqual(item["lesson"]["title"].split("**")[1], title)
                        self.assertEqual(item["verification"], "review-needed")
                        cue, instruction = self.reader.reading_instruction(item)
                        self.assertEqual(cue == "Start here", position == 0)
                        access = catalog[item["resource"]]["access"]
                        self.assertEqual(access["mode"], "free")
                        self.assertIn(access["url"], note)
                        self.assertIn(item["part"]["titles"][0], note)
                        self.assertIn(instruction, note)
                        note = note.split(instruction, 1)[1]
                self.assertFalse(entries)
                line = next(s for s in index.splitlines() if s.startswith(f"| [{code}]"))
                self.assertIn(review.name, line)
                self.assertIn(path.name, line)
                self.assertEqual([int(v) for v in line.strip("|").split("|")[2:]],
                                 [len(rows), starts, len(course_only), 0, 0, len(links)])
        self.assertEqual(counts, self.totals)
        self.assertFalse(check.errors)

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
                if code in self.outcome_counts:
                    self.assertEqual({oid for module in draft["modules"]
                                      for entry in module["resources"] for oid in entry["outcomeIds"]},
                                     {f"{code}-O{n}" for n in range(1, self.outcome_counts[code] + 1)})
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
                self.assertEqual(assessments, {f"{code}-AS{n}" for n in self.expected[code][2]})
