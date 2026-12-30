"""Check SYS proposals against their review records and the signed course."""
from collections import Counter, defaultdict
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
    "SYS2": (66, {"9.1", "9.3", "9.5"}, {1, 2, 3, 4}),
    "SYS10": (43, {"9.2", "9.5", "9.7"}, {1, 2, 3, 4, 5}),
    "SYS3": (44, {"9.1", "9.2", "9.3"}, {1, 2, 3, 4, 5}),
    "SYS4": (60, {"9.2", "9.3", "9.4"}, {2, 3, 4, 5, 6}),
    "SYS5": (49, {"10.2", "10.3", "10.5"}, {1, 2, 3, 4}),
    "SYS6": (47, {"10.2", "10.3", "10.5"}, {1, 2, 3, 4, 5}),
    "SYS7": (58, {"9.2", "9.3", "9.4"}, {1, 2, 3, 4}),
    "SYS8": (73, {"9.3", "9.4", "9.5"}, {2, 3, 4, 6}),
    "SYS9": (72, {"7.3", "8.5", "8.6"}, {1, 2, 3, 4, 5, 6}),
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
        self.assertEqual({code for code in self.reader.preview_paths(RELEASE)
                          if code.startswith("SYS")}, {f"SYS{n}" for n in range(1, 11)})
        self.assertEqual(self.reader.preview_paths("2026.11.1"), {})
        for code in ("SYS11", "SYS010", "SYS01", "../SYS1", "APP1"):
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
                entries = defaultdict(list)
                for module in draft["modules"]:
                    self.assertEqual(module["coverage"], "partial")
                    for item in module["resources"]:
                        key = f'{module["number"]}.{item["lesson"]["number"]}'
                        entries[key].append(item)
                sources, course_only, _ = PROPOSALS[code]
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
        self.assertEqual(counts, {"Start": 534, "Course": 31})
        self.assertFalse(check.errors)

    def test_sys9_guide_distinguishes_the_two_silent_stops(self):
        _, draft, _ = self.proposals["SYS9"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        rows = renderer.readings(draft["modules"][3], catalog, lesson=4)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "Try it yourself"])
        self.assertIn("before append", rows[0]["instruction"])
        self.assertIn("stored in the first run and known in the second", rows[1]["instruction"])
        self.assertIn("loss of power", rows[2]["instruction"])
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 4.4 ", 1)[1].split("### 4.5 ", 1)[0]
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys8_guide_keeps_capacity_and_delivery_decisions_connected(self):
        _, draft, _ = self.proposals["SYS8"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        rows = renderer.readings(draft["modules"][2], catalog, lesson=6)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "Try it yourself"])
        self.assertEqual([row["mapping"]["assessmentIds"] for row in rows],
                         [["SYS8-AS6"], ["SYS8-AS2"], ["SYS8-AS6"]])
        self.assertIn("two seconds to start", rows[0]["instruction"])
        self.assertIn("30, 30 and 40 reads", rows[1]["instruction"])
        self.assertIn("90 completions and 60 refusals", rows[2]["instruction"])
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 3.6 ", 1)[1].split("### 3.7 ", 1)[0]
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys7_guide_preserves_the_arrival_example(self):
        _, draft, _ = self.proposals["SYS7"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        rows = renderer.readings(draft["modules"][1], catalog, lesson=3)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "Try it yourself"])
        self.assertIn("0, 4, 8, 12, 16 and 20 ms", rows[0]["instruction"])
        self.assertIn("12, 14, 16, 18, 20 and 22 ms", rows[1]["instruction"])
        self.assertIn("0, 12, 14, 16, 18 and 20 ms", rows[2]["instruction"])
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 2.3 ", 1)[1].split("### 2.4 ", 1)[0]
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys6_guide_keeps_the_current_term_example_in_order(self):
        _, draft, _ = self.proposals["SYS6"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        rows = renderer.readings(draft["modules"][4], catalog, lesson=4)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "Try it yourself"])
        self.assertIn("Figure 8", rows[1]["locator"])
        self.assertIn("Index 2 has two copies", rows[2]["instruction"])
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 5.4 ", 1)[1].split("### 5.5 ", 1)[0]
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys5_markdown_keeps_storage_models_distinct(self):
        _, draft, review = self.proposals["SYS5"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        revision = "99b3c03b3284f5886f9ef9a4ef703d57373e61be"
        self.assertIn(revision, review.read_text(encoding="utf-8"))
        root = "https://github.com/google/leveldb/"
        urls = {row["item"]["access"]["url"] for module in draft["modules"]
                for row in renderer.readings(module, catalog)}
        pinned = {url for url in urls if url.startswith(root)}
        self.assertEqual(len(pinned), 5)
        self.assertTrue(all(url.startswith(f"{root}blob/{revision}/") for url in pinned))
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 5.3 ", 1)[1].split("### 5.4 ", 1)[0]
        rows = renderer.readings(draft["modules"][4], catalog, lesson=3)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "Try it yourself"])
        self.assertIn("Split it", rows[0]["instruction"])
        self.assertIn("merge into", rows[1]["instruction"])
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys4_mio_sources_and_short_write_comparison(self):
        _, draft, review = self.proposals["SYS4"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        revision = "50ee78de7497f10b941772a94625b9b6b61facba"
        self.assertIn(revision, review.read_text(encoding="utf-8"))
        root = "https://github.com/tokio-rs/mio/"
        sources = {row["item"]["access"]["url"] for module in draft["modules"]
                   for row in renderer.readings(module, catalog)
                   if row["item"]["access"]["url"].startswith(root)}
        self.assertEqual(len(sources), 7)
        for url in sources:
            self.assertTrue(url.startswith(f"{root}blob/{revision}/"), url)
        rows = renderer.readings(draft["modules"][1], catalog, lesson=5)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "Try it yourself"])
        self.assertIn("offset two", rows[0]["instruction"])
        self.assertIn("short write", rows[1]["instruction"])
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 2.5 ", 1)[1].split("### 2.6 ", 1)[0]
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys3_markdown_keeps_the_reading_order_for_each_lesson(self):
        _, draft, _ = self.proposals["SYS3"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        expected = defaultdict(list)
        for module in draft["modules"]:
            for row in renderer.readings(module, catalog):
                key = f'{module["number"]}.{row["lesson"]}'
                expected[key].append(f'- **{row["cue"]}.** {row["instruction"]}')
        actual = {}
        for section in guide.split("\n### ")[1:]:
            key = section.split(" ", 1)[0]
            self.assertNotIn(key, actual)
            actual[key] = [line for line in section.splitlines() if line.startswith("- **")]
        self.assertEqual(actual, expected)

    def test_sys10_source_links_share_one_revision_and_keep_cow_separate(self):
        _, draft, review = self.proposals["SYS10"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        revision = "9b9ab5e130a120210c540a20a6ba288a952cb3d5"
        self.assertIn(revision, review.read_text(encoding="utf-8"))
        root = "https://github.com/mit-pdos/xv6-riscv/"
        urls = [row["item"]["access"]["url"] for module in draft["modules"]
                for row in renderer.readings(module, catalog)]
        sources = {url for url in urls if url.startswith(root)}
        self.assertEqual(len(sources), 17)
        for url in sources:
            self.assertTrue(url.startswith(f"{root}blob/{revision}/kernel/"), url)
        rows = renderer.readings(draft["modules"][3], catalog, lesson=4)
        self.assertEqual([row["cue"] for row in rows], ["Start here", "See it work"])
        self.assertTrue(rows[0]["item"]["access"]["url"].endswith("/kernel/vm.c"))
        self.assertIn("extension", rows[1]["instruction"])
        self.assertTrue(rows[1]["item"]["access"]["url"].endswith("/labs/cow.html"))
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        self.assertLess(guide.index(rows[0]["instruction"]), guide.index(rows[1]["instruction"]))

    def test_sys2_supplements_follow_one_start_in_both_views(self):
        _, draft, _ = self.proposals["SYS2"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 1.3 ", 1)[1].split("### 1.4 ", 1)[0]
        rows = renderer.readings(draft["modules"][0], catalog, lesson=3)
        self.assertEqual([row["cue"] for row in rows],
                         ["Start here", "See it work", "See it work", "Try it yourself"])
        self.assertEqual([row["item"]["id"] for row in rows],
                         ["R569", "R570", "R538", "R525"])
        for row in rows:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]

    def test_sys2_rejects_a_second_start_or_a_start_after_practice(self):
        path, draft, _ = self.proposals["SYS2"]
        for change in ("duplicate", "late"):
            with self.subTest(change=change):
                candidate = deepcopy(draft)
                items = candidate["modules"][0]["resources"]
                if change == "duplicate":
                    items[1]["purpose"] = "Start here. Read this example."
                else:
                    items[0], items[1] = items[1], items[0]
                check = self.reader.Check()
                self.assertFalse(self.reader.validate_map_shape(
                    candidate, self.reader.validate_catalog(check), check, path.name))
                self.assertTrue(any("put one start before" in e for e in check.errors))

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
                if code == "SYS9":
                    self.assertEqual({oid for module in draft["modules"]
                                      for entry in module["resources"] for oid in entry["outcomeIds"]},
                                     {f"SYS9-O{n}" for n in range(1, 15)})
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
