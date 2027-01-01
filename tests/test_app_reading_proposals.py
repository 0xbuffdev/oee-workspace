"""Check APP preview boundaries and local exercises."""
from copy import deepcopy
import unittest

from oee_workspace import operations
from reading_proposals import ProposalChecks


class APPReadingProposals(ProposalChecks, unittest.TestCase):
    program = "APP"
    totals = {"Start": 1097, "Course": 20}
    expected = {
        "APP1": (103, {"14.4"}, {1, 2, 3, 4}),
        "APP17": (76, {"10.5"}, {1, 2, 3, 4, 5}),
        "APP18": (113, {"12.5"}, {1, 2, 3, 4, 5}),
        "APP19": (60, {"10.5"}, {1, 2, 3, 4, 5}),
        "APP4": (95, {"12.5"}, {2, 3, 4, 5, 6, 7}),
        "APP2": (117, {"12.7"}, {1, 2, 3, 5, 6, 7}),
        "APP21": (68, {"11.5"}, {1, 2, 3, 4, 5}),
        "APP20": (85, {"13.5"}, {1, 2, 3, 4, 6, 7}),
        "APP3": (83, {"14.5"}, {1, 2, 3, 4, 5, 6, 7}),
        "APP5": (67, {"13.5"}, {1, 2, 3, 4, 5, 6, 7}),
        "APP6": (84, {"12.5"}, {1, 2, 3, 4, 5, 6, 7}),
        "APP7": (81, {"12.5"}, {1, 2, 3, 4, 5, 6, 7}),
        "APP8": (103, {"15.5"}, {1, 2, 3, 4, 5, 7, 8}),
        "APP9": (74, {"7.1", "7.3", "7.4", "7.6"}, set(range(1, 9))),
        "APP10": (110, {"13.1", "13.4", "13.6"}, set(range(1, 7))),
    }
    outcome_counts = {
        "APP1": 14, "APP17": 12, "APP18": 11, "APP19": 12, "APP4": 13, "APP2": 15,
        "APP21": 12, "APP20": 17, "APP3": 16, "APP5": 16, "APP6": 16, "APP7": 16, "APP8": 16, "APP9": 16,
        "APP10": 15,
    }
    unregistered = ("APP11", "APP01", "../APP1", "APP1/1")

    def test_review_requires_a_free_first_lesson(self):
        path, draft, _ = self.proposals["APP1"]
        candidate = deepcopy(draft)
        candidate["status"] = "reviewed"
        candidate["modules"][0]["resources"].pop(0)
        check = self.reader.Check()
        self.assertFalse(self.reader.validate_map_shape(
            candidate, self.reader.validate_catalog(check), check, path.name))
        self.assertTrue(any("first APP lesson needs a free start" in e for e in check.errors))

    def test_guide_distinguishes_delivery_from_selector_matching(self):
        _, draft, _ = self.proposals["APP1"]
        renderer = operations.guide_renderer()
        catalog = renderer.load_catalog()
        readings = renderer.readings(draft["modules"][13], catalog, lesson=2)
        self.assertEqual([row["cue"] for row in readings],
                         ["Start here", "See it work", "Try it yourself"])
        example = readings[1]["instruction"]
        for observation in ("404", "#time instead of #times", "200", "0px"):
            self.assertIn(observation, example)
        guide = renderer.render(draft, catalog, {"originCommit": "0" * 40})
        lesson = guide.split("### 14.2 ", 1)[1].split("### 14.3 ", 1)[0]
        for row in readings:
            card = f'**{row["cue"]}.** {row["instruction"]}'
            self.assertIn(card, lesson)
            lesson = lesson.split(card, 1)[1]
