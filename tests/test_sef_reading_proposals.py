"""Reconcile editorial proposals without attaching them to study folders."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest

from oee_workspace.evidence import load_reader

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "oee-curriculum.lock.json"
EDITORIAL = ROOT / "resources" / "editorial"
RELEASE = "2026.12.1"


def decisions(path):
    in_decisions = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Lesson | Topic | Decision |"):
            in_decisions = True
        elif not line.startswith("|"):
            in_decisions = False
        elif in_decisions and not line.startswith("| ---"):
            yield [field.strip() for field in line.strip("|").split("|")]


class SEFReadingProposals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = load_reader()
        cls.proposals = {}
        for number in range(2, 12):
            code = f"SEF{number}"
            path = EDITORIAL / f"{code}-{RELEASE}-DRAFT.json"
            review = path.with_name(f"{code}-{RELEASE}-REVIEW.md")
            cls.proposals[code] = (path, json.loads(path.read_bytes()), review)

    def test_review_matches_draft_and_free_sources(self):
        check = self.reader.Check()
        catalogue = self.reader.validate_catalog(check)
        index = (EDITORIAL / f"SEF-{RELEASE}.md").read_text(encoding="utf-8")
        for code, (path, draft, review) in self.proposals.items():
            with self.subTest(course=code):
                self.assertTrue(self.reader.validate_map_shape(
                    draft, catalogue, check, path.name), check.errors)
                self.assertEqual(draft["status"], "draft")
                self.assertEqual(draft["curriculum"]["course"], code)
                self.assertEqual(draft["curriculum"]["releaseId"], RELEASE)
                record = review.read_text(encoding="utf-8")
                self.assertIn(sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), record)
                for key in ("courseSha256", "manifestSha256"):
                    self.assertIn(draft["curriculum"][key], record)
                rows = list(decisions(review))
                by_lesson = {key: (title, state, rid, note) for key, title, state, rid, note in rows}
                self.assertEqual(len(rows), len(by_lesson))
                counts = Counter()
                for module in draft["modules"]:
                    links = {entry["lesson"]["number"]: entry for entry in module["resources"]}
                    self.assertEqual(len(links), len(module["resources"]))
                    for key, (title, state, rid, note) in by_lesson.items():
                        number, lesson = map(int, key.split("."))
                        if number != module["number"]:
                            continue
                        self.assertIn(state, ("Start", "Course", "Gap"))
                        counts[state] += 1
                        if state == "Gap":
                            self.assertRegex(module["gap"], rf"(?<![\d.]){number}\.{lesson}(?!\d)")
                        entry = links.pop(lesson, None)
                        if entry is None:
                            self.assertEqual(state, "Course")
                            self.assertEqual(rid, "—")
                            self.assertTrue(note)
                            continue
                        self.assertNotEqual(state, "Course")
                        counts["links"] += 1
                        counts["supplements"] += int(state == "Gap")
                        self.assertEqual(entry["resource"], rid)
                        self.assertEqual(title, entry["lesson"]["title"].split("**")[1])
                        self.assertEqual(entry["verification"], "review-needed")
                        self.assertEqual(entry["purpose"].startswith("Start here."), state == "Start")
                        access = catalogue[rid]["access"]
                        self.assertEqual(access["mode"], "free")
                        self.assertIn(access["url"], note)
                        self.assertIn(entry["part"]["titles"][0], note)
                        self.assertIn(entry["purpose"].split(". ", 1)[1], note)
                    self.assertFalse(links)
                self.assertEqual(sum(counts[k] for k in ("Start", "Course", "Gap")), len(rows))
                line = next(line for line in index.splitlines() if line.startswith(f"| [{code}]"))
                self.assertIn(review.name, line)
                self.assertIn(path.name, line)
                self.assertEqual([int(x) for x in line.strip("|").split("|")[2:]],
                                 [len(rows)] + [counts[k] for k in
                                  ("Start", "Course", "Gap", "supplements", "links")])
        self.assertFalse(check.errors)

    @unittest.skipUnless(os.getenv("OEE_TEST_SIGNED_RELEASE") == "1", "signed release required")
    def test_all_lesson_decisions_and_assessment_links_against_release(self):
        runtime = os.getenv("OEE_BROWSER_TEST_RUNTIME")
        store = Path(runtime) / "store" if runtime else None
        for code, (_, draft, review) in self.proposals.items():
            with self.subTest(course=code):
                checked = self.reader.check_pinned_map(draft, LOCK, store)
                expected = [(f"{n}.{lesson['ordinal']}", lesson["title"].split("**")[1])
                            for n, module in checked["modules"].items()
                            for lesson in module["lessons"]]
                self.assertEqual([(row[0], row[1]) for row in decisions(review)], expected)
                for module in draft["modules"]:
                    current = checked["modules"][module["number"]]
                    for entry in module["resources"]:
                        outcomes = set(entry["outcomeIds"])
                        self.assertLessEqual(outcomes, set(current["outcomeIds"]))
                        for aid in entry["assessmentIds"]:
                            assessment = checked["assessments"][aid]
                            self.assertTrue(assessment["required"])
                            self.assertLessEqual(outcomes, set(assessment["outcomeIds"]))

    def test_sef11_first_reading_and_investigation_scope(self):
        _, draft, review = self.proposals["SEF11"]
        rows = list(decisions(review))
        self.assertEqual(len(rows), 65)
        self.assertEqual({key for key, _, kind, _, _ in rows if kind != "Start"},
                         {"9.1", "9.5"})
        first = draft["modules"][0]["resources"][0]
        self.assertEqual(first["lesson"]["number"], 1)
        self.assertEqual(first["role"], "practice")
        self.assertIn("ungraded", first["purpose"])
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef3_first_readings_preserve_course_only_lessons(self):
        _, draft, review = self.proposals["SEF3"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 63, "Course": 8})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"},
                         {"2.7", "6.5", "9.1", "9.7", "10.8", "11.3", "11.4", "11.6"})
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef4_starts_link_to_sections_and_preserve_the_course_contract(self):
        _, draft, review = self.proposals["SEF4"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 71, "Course": 3})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"},
                         {"8.1", "8.2", "8.6"})
        self.assertNotIn("pythonds3/index.html", review.read_text(encoding="utf-8"))
        insertion = next(note for key, _, _, _, note in rows if key == "3.5")
        self.assertIn("/Trees/SearchTreeImplementation.html", insertion)
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef5_starts_preserve_review_and_handoff_requirements(self):
        _, draft, review = self.proposals["SEF5"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 50, "Course": 4})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"},
                         {"5.7", "6.1", "6.6", "6.7"})
        notes = {key: note for key, _, _, _, note in rows}
        self.assertIn("git restore --staged -- report.txt", notes["1.3"])
        self.assertIn("local simulation", notes["1.8"])
        self.assertIn("pull_request_target", notes["4.6"])
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef8_starts_link_to_sections_and_preserve_independent_work(self):
        _, draft, review = self.proposals["SEF8"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 53, "Course": 2})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"},
                         {"7.1", "7.6"})
        notes = {key: note for key, _, _, _, note in rows}
        for root in ("textbooks.math.gatech.edu/ila/", "openintro-ims.netlify.app/",
                     "docs.python.org/3.11/tutorial/"):
            self.assertNotIn(f"](https://{root})", review.read_text(encoding="utf-8"))
        self.assertIn("random.Random(7)", notes["3.8"])
        self.assertIn("approximate 95%", notes["4.3"])
        self.assertIn("fails the count check", notes["4.4"])
        self.assertIn("exhausted budget", notes["6.9"])
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef6_starts_keep_the_integration_and_defense_in_the_course(self):
        _, draft, review = self.proposals["SEF6"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 95, "Course": 5})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"},
                         {"10.1", "10.3", "10.4", "10.7", "10.8"})
        notes = {key: note for key, _, _, _, note in rows}
        self.assertIn("-std=c11", notes["1.2"])
        self.assertIn("supplied report only", notes["2.10"])
        self.assertIn("before access", notes["3.4"])
        self.assertIn("Do not evaluate", notes["3.11"])
        self.assertIn("before it calls the allocator", notes["4.9"])
        self.assertIn("No trailing data", notes["6.1"])
        for _, _, kind, rid, note in rows:
            if kind == "Start":
                self.assertNotIn(rid, {"B48", "B51", "B53", "R128", "R202"})
                self.assertNotIn("/split/)", note)
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef7_starts_preserve_course_boundaries_and_local_practice(self):
        _, draft, review = self.proposals["SEF7"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 73, "Course": 5})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"},
                         {"1.12", "5.12", "6.10", "7.1", "7.9"})
        notes = {key: note for key, _, _, _, note in rows}
        self.assertIn("POSIX.1-2024", notes["1.10"])
        self.assertIn("saved errno", notes["2.5"])
        self.assertIn("on paper", notes["4.10"])
        self.assertIn("127.0.0.1", notes["5.5"])
        self.assertIn("4097", notes["5.11"])
        self.assertIn("SO_ERROR", notes["6.3"])
        self.assertIn("original deadline", notes["6.9"])
        for _, _, kind, rid, _ in rows:
            if kind == "Start":
                self.assertNotIn(rid, {"B4", "B52", "B53"})
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef9_readings_keep_independent_work_in_the_signed_course(self):
        _, draft, review = self.proposals["SEF9"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 77, "Course": 18})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"}, {
            "3.6", "4.8", "5.5", "5.6", "6.12", "7.5", "7.6", "7.7", "7.10",
            "7.11", "7.12", "8.2", "8.8", "9.1", "9.3", "9.6", "9.7", "9.8",
        })
        notes = {key: note for key, _, _, _, note in rows}
        self.assertIn('1,"A,B"', notes["1.7"])
        self.assertIn("before any file changes", notes["5.4"])
        self.assertIn("Informational", notes["6.7"])
        self.assertIn("0D 0A", notes["6.8"])
        self.assertIn("fitted", notes["7.2"])
        self.assertIn("without granting access", notes["7.8"])
        self.assertIn('""go""', notes["8.3"])
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_sef10_keeps_entry_and_independent_work_in_the_course(self):
        _, draft, review = self.proposals["SEF10"]
        rows = list(decisions(review))
        self.assertEqual(Counter(row[2] for row in rows), {"Start": 35, "Course": 12})
        self.assertEqual({key for key, _, kind, _, _ in rows if kind == "Course"}, {
            "1.1", "1.3", "1.7", "3.3", "5.1", "5.9", "5.10",
            "6.1", "6.2", "6.6", "6.7", "6.8",
        })
        self.assertTrue(all(module["coverage"] == "partial" and module["gap"]
                            for module in draft["modules"]))

    def test_program_counts_one_free_start_per_lesson_with_readings(self):
        catalog = self.reader.validate_catalog(self.reader.Check())
        totals = Counter()
        for number in range(1, 12):
            code = f"SEF{number}"
            with self.subTest(course=code):
                path = EDITORIAL / f"{code}-{RELEASE}-DRAFT.json"
                draft = json.loads(path.read_bytes())
                self.assertEqual(draft["status"], "draft")
                review = EDITORIAL / f"{code}-{RELEASE}-REVIEW.md"
                rows = list(decisions(review))
                self.assertEqual(len(rows), len({row[0] for row in rows}))
                totals.update(row[2] for row in rows)
                starts = Counter()
                linked = set()
                for module in draft["modules"]:
                    for item in module["resources"]:
                        key = f'{module["number"]}.{item["lesson"]["number"]}'
                        linked.add(key)
                        totals["links"] += 1
                        if item["purpose"].startswith("Start here."):
                            self.assertEqual(catalog[item["resource"]]["access"]["mode"], "free")
                            starts[key] += 1
                self.assertEqual(starts, Counter(row[0] for row in rows if row[2] == "Start"))
                self.assertEqual(linked, set(starts))
        self.assertEqual(totals, {"Start": 690, "Course": 66, "links": 700})

    @unittest.skipUnless(os.getenv("OEE_TEST_SIGNED_RELEASE") == "1", "signed release required")
    def test_capstone_requires_all_ten_prior_courses(self):
        runtime = os.getenv("OEE_BROWSER_TEST_RUNTIME")
        store = Path(runtime) / "store" if runtime else None
        export = self.reader.read_pinned_export(LOCK, store, "SEF10")
        self.assertCountEqual(export["course"]["prerequisites"],
                              [f"SEF{n}" for n in range(1, 12) if n != 10])
