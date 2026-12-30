"""Check SYS reading proposals and their rendered examples."""
from collections import defaultdict
from copy import deepcopy
import unittest

from oee_workspace import operations
from reading_proposals import ProposalChecks


class SYSReadingProposals(ProposalChecks, unittest.TestCase):
    program = "SYS"
    totals = {"Start": 534, "Course": 31}
    outcome_counts = {"SYS9": 14}
    unregistered = ("SYS11", "SYS010", "SYS01", "../SYS1")
    # Number of distinct sources, course-only decisions and linked assessments.
    expected = {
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
