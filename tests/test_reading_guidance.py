"""Keep reading plans optional and consistent across the browser and study guide."""
import copy
import html
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from oee_workspace import browser, operations
from oee_workspace.evidence import EvidenceIssue
from test_resource_map_v3 import validator
from test_toolkit_consumer import valid_map


class ReadingGuidanceTests(unittest.TestCase):
    def setUp(self):
        self.guide = operations.guide_renderer()
        self.mapping = valid_map()
        self.mapping["status"] = "reviewed"
        self.module = self.mapping["modules"][0]
        self.first = self.module["resources"][0]
        self.first.update(purpose="Start here. Predict the result. Stop at line two.",
                          verification="verified")
        self.record = {"id": "R1", "title": "A <small> example",
                       "access": {"mode": "free", "url": "https://example.org/one"},
                       "verification": {"status": "verified"}}
        self.catalog = {"R1": (self.record, "resources/catalog/online/R1.json")}

    def errors(self):
        findings = validator.Check()
        validator.validate_map_shape(self.mapping, {k: v[0] for k, v in self.catalog.items()},
                                     findings, "test")
        return findings.errors

    def add_reference(self, lesson=1):
        row = copy.deepcopy(self.first)
        row.update(resource="R2", purpose="Reference. Check the last line.")
        row["lesson"]["number"] = lesson
        self.module["resources"].append(row)
        record = copy.deepcopy(self.record)
        record.update(id="R2", title="Reference book", access={
            "mode": "mixed", "url": "https://example.org/book",
            "freeMaterialsUrl": "https://example.org/extra", "notes": "Chapter one is free."})
        self.catalog["R2"] = (record, "resources/catalog/books/R2.json")
        return row

    def panel(self, lesson=1):
        with patch.object(operations, "reviewed_resource_map", return_value=(self.mapping, "")), \
                patch.object(operations, "guide_renderer", return_value=self.guide), \
                patch.object(self.guide, "load_catalog", return_value=self.catalog):
            view = operations.topic_resources("SEF1", {}, 1, lesson, lock=None, store=None)
        page = object.__new__(browser.Browser)
        with patch.object(browser.Browser, "topic_resource_view", return_value=view):
            return page.resources({}, {})

    def test_reading_panel_uses_plain_coverage_and_named_links(self):
        page = self.panel()
        # Coverage is explained in plain words, never shown as the raw map term.
        self.assertIn("some lessons use the course text only", page)
        self.assertNotIn("· partial", page)
        # The first reading keeps its online cue and names its resource.
        self.assertIn(">Open reading<span", page)
        self.assertIn("(online)</span>", page)
        self.assertIn('aria-label="Open reading: A &lt;small&gt; example"', page)
        # Long instructions follow the same width cap as notes prose.
        self.assertIn("oee-prose", page)
        self.assertEqual(browser.coverage_wording("mapped"), "every lesson has a reading")
        self.assertEqual(browser.coverage_wording("unmapped"), "no readings yet")
        self.assertEqual(browser.coverage_wording("unknown"), "see each lesson below")

    def test_approved_plan_links_course_module_and_lesson(self):
        self.add_reference()
        identity = self.mapping["curriculum"]
        course = {"courseSha256": identity["courseSha256"], "modules": [
            {"number": 1, "title": "Observe", "lessons": [
                {"ordinal": 1, "title": "Compare"}, {"ordinal": 2, "title": "Record"}]}]}
        page = browser.Browser(SimpleNamespace(root=Path("."), scope="/local/",
                                              selection={"lock": None, "store": None}))
        with patch.object(page, "study") as study, \
                patch.object(operations, "reviewed_resource_map", return_value=(self.mapping, "")), \
                patch.object(operations, "guide_renderer", return_value=self.guide), \
                patch.object(self.guide, "load_catalog", return_value=self.catalog):
            study.return_value.outline.return_value = {"course": course, "state": {"source": identity}}
            index = page.get("readings/SEF1")[1]
            self.assertIn("Sources in this course (2)", index)
            self.assertIn("A &lt;small&gt; example", index)
            self.assertIn('href="/local/readings/SEF1/1"', index)
            self.assertNotIn("Preview only", index)
            module = page.get("readings/SEF1/1")[1]
            self.assertIn("Predict the result.", module)
            self.assertIn("Open free materials", module)
            self.assertIn('href="/local/topic/SEF1/1/1"', module)
            lesson = page.get("readings/SEF1/1/2")[1]
            self.assertIn("Use the course text", lesson)
            self.assertNotIn("Reference book", lesson)
            self.assertIsNone(page.get("readings/SEF1/1/3"))
            self.assertIsNone(page.get("readings/SEF1/2"))

    def test_preview_rejects_wrong_status_course_and_content(self):
        identity = dict(self.mapping["curriculum"])
        self.assertIsNone(operations.reading_preview_path("../SEF1", "2026.12.1"))
        self.assertIsNone(operations.reading_preview_path("SEF1", "../../outside"))
        with patch.object(operations, "reading_preview_path", return_value=Path("draft")), \
                patch.object(operations, "check_resource_map", return_value={"mapping": self.mapping}):
            for field in ("status", "course", "courseSha256", "manifestSha256", "releaseId"):
                with self.subTest(field=field), self.assertRaises(EvidenceIssue):
                    self.mapping["status"] = "reviewed" if field == "status" else "draft"
                    self.mapping["curriculum"] = {**identity, field: "incorrect"}
                    operations.course_readings(Path("."), "SEF1", identity, preview=True,
                                               lock=None, store=None)

    def test_reviewed_partial_plan_cannot_include_unverified_material(self):
        self.assertFalse(self.errors())
        entry = self.add_reference()
        entry["verification"] = "review-needed"
        self.assertTrue(self.errors())
        entry["verification"] = "verified"
        self.catalog["R2"][0]["verification"]["status"] = "review-needed"
        self.assertTrue(self.errors())

    def test_missing_cues_are_rejected_before_review_and_rendering(self):
        for status in ("draft", "reviewed"):
            self.mapping["status"] = status
            for purpose in (None, "Background", "Read this. Compare the results.",
                            "Reference.", "Reference.  ", "Reference.Read the last line."):
                with self.subTest(status=status, purpose=purpose):
                    self.first["purpose"] = purpose
                    self.assertTrue(any("reading cue" in error for error in self.errors()))
                    with self.assertRaisesRegex(EvidenceIssue, "reading cue"):
                        self.panel()
                    with self.assertRaisesRegex(ValueError, "reading cue"):
                        self.guide.render(self.mapping, self.catalog, {"originCommit": "a" * 40})

    def test_explicit_cue_survives_both_views(self):
        extra = self.add_reference()
        for cue in ("See it work", "Try it yourself", "Go deeper", "Reference"):
            with self.subTest(cue=cue):
                extra["purpose"] = f"{cue}. Check the last line."
                self.assertFalse(self.errors())
                self.assertIn(f">{cue}</span>", self.panel())
                guide = self.guide.render(self.mapping, self.catalog, {"originCommit": "a" * 40})
                self.assertIn(f"**{cue}.** Check the last line.", guide)

    def test_first_topic_needs_a_specific_free_start(self):
        for access in ({"mode": "free"}, {"mode": "free", "url": "https://user@host/"},
                       {"mode": "paid", "url": "https://example.org/book"},
                       {"mode": "mixed", "freeMaterialsUrl": "https://example.org/extra"}):
            with self.subTest(access=access):
                self.record["access"] = access
                self.assertTrue(self.errors())

    def test_no_duplicate_or_late_start(self):
        later = self.add_reference()
        self.module["resources"].reverse()
        self.assertTrue(self.errors())
        self.module["resources"].reverse()
        later["purpose"] = "Start here. Read this."
        self.catalog["R2"][0]["access"]["mode"] = "free"
        self.assertTrue(self.errors())

    def test_supplements_alone_cannot_open_a_course(self):
        for purpose in ("Reference. Look this up.", "Start here.", "Read it."):
            with self.subTest(purpose=purpose):
                self.first["purpose"] = purpose
                self.assertTrue(self.errors())

    def test_later_reference_only_topic_stays_partial(self):
        self.add_reference(2)
        self.assertFalse(self.errors())
        self.module["coverage"] = "mapped"
        self.assertTrue(self.errors())
        self.module["coverage"] = "partial"
        page = self.panel(2)
        self.assertIn(self.guide.SUPPLEMENT, page)
        self.assertNotIn("Start here", page)
        self.assertNotIn("https://example.org/one", page)
        self.assertIn("Use the course text", self.panel(3))

    def test_guide_and_topic_share_instructions_access_and_order(self):
        self.add_reference()
        self.assertFalse(self.errors())
        page = self.panel()
        self.assertIn("A &lt;small&gt; example", page)
        self.assertIn('rel="noreferrer noopener external"', page)
        self.assertLess(page.index("<details"), page.index(self.module["gap"]))
        guide = self.guide.render(self.mapping, self.catalog, {"originCommit": "a" * 40})
        for output in (html.unescape(page), guide):
            self.assertLess(output.index("Start here"), output.index("Reference book"))
            for expected in ("Partly free", "Chapter one is free.", "https://example.org/one",
                             "https://example.org/extra", "Predict the result. Stop at line two.",
                             self.guide.CHECKED, self.module["gap"]):
                self.assertIn(expected, output)

    def test_module_reference_follows_first_reading_and_paid_label_is_clear(self):
        extra = self.add_reference()
        del extra["lesson"]
        self.module["resources"].reverse()
        self.catalog["R2"][0]["access"] = {"mode": "paid"}
        self.assertFalse(self.errors())
        page = self.panel()
        self.assertLess(page.index("Start here"), page.index("Paid"))
        self.assertIn("Whole module", page)
        self.assertIn("No web link", page)
