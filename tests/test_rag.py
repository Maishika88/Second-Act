"""Tests for the fetch and search steps. Run from the project folder:

    python -m unittest discover tests

They use small sample files in tests/fixtures, so they need no internet.
"""

import csv
import unittest
from pathlib import Path

from rag.search import SourceIndex, expand_query, load_passages, split_passages, tokenize
from scripts.fetch_sources import extract_main_text

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"


class ExtractTextTests(unittest.TestCase):
    def setUp(self):
        html = (FIXTURES / "sample_page.html").read_text(encoding="utf-8")
        self.text = extract_main_text(html)

    def test_keeps_main_content_with_headings(self):
        self.assertIn("## Sample leave page", self.text)
        self.assertIn("## Second section", self.text)

    def test_only_tidies_spacing_and_keeps_words(self):
        self.assertIn("This is a sample paragraph for tests.", self.text)

    def test_drops_menus_footer_and_scripts(self):
        for unwanted in ["Menu item", "Footer text", "var x"]:
            self.assertNotIn(unwanted, self.text)

    def test_nested_blocks_are_not_saved_twice(self):
        self.assertEqual(self.text.count("A list item with a paragraph inside."), 1)


class SearchTests(unittest.TestCase):
    def setUp(self):
        # The sample corpus is tiny, so its scores are much lower than the real
        # one's; a small cut-off still checks "no shared words = not covered".
        self.index = SourceIndex(load_passages(FIXTURES / "text"), min_score=0.1)

    def test_passages_keep_heading_and_citation_details(self):
        p = next(p for p in self.index.passages if p.heading == "Parental leave")
        self.assertEqual(p.source_id, "sample-leave")
        self.assertIn("https://example.org/leave", p.citation())
        self.assertIn("retrieved 2026-11-07", p.citation())

    def test_finds_the_right_source(self):
        cases = {
            "How long is parental leave?": "sample-leave",
            "Can I get my old job back after leave?": "sample-leave",
            "bridging program for internationally trained nurse": "sample-training",
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                results = self.index.search(question)
                self.assertTrue(results, "no results")
                self.assertEqual(results[0].source_id, expected)

    def test_unrelated_question_is_not_covered(self):
        self.assertEqual(self.index.search("best pizza toppings"), [])

    def test_long_sections_are_split_without_crossing_headings(self):
        body = "## Big section\n" + "\n".join(["word " * 40] * 10)
        passages = split_passages({"id": "x", "title": "X"}, body)
        self.assertGreater(len(passages), 1)
        self.assertTrue(all(p.heading == "Big section" for p in passages))

    def test_glossary_adds_official_words_and_keeps_hers(self):
        words = expand_query("How much does daycare cost?")
        self.assertIn("daycare", words)
        self.assertIn("child", words)
        self.assertIn("care", words)

    def test_menu_heading_becomes_page_title_and_page_details_are_dropped(self):
        body = "## On this page Skip this page navigation\nOpening text.\n## Page details\nDate modified: 2026-01-01"
        passages = split_passages({"id": "x", "title": "Real title"}, body)
        self.assertEqual([p.heading for p in passages], ["Real title"])

    def test_stopwords_are_ignored(self):
        self.assertEqual(tokenize("How is the leave?"), ["leave"])


class SourceListTests(unittest.TestCase):
    def test_source_list_is_complete(self):
        with (ROOT / "sources" / "sources.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 18)
        ids = [r["id"] for r in rows]
        self.assertEqual(len(ids), len(set(ids)), "ids must be unique")
        for r in rows:
            self.assertTrue(r["url"].startswith("https://"), r["id"])
            self.assertTrue(r["title"] and r["publisher"] and r["licence"], r["id"])


class TestQuestionTests(unittest.TestCase):
    """Checks the saved test questions themselves, so a typo can't make a score wrong."""

    def test_every_answer_phrase_is_really_on_its_page(self):
        for name in ("questions.csv", "questions_heldout.csv"):
            with (ROOT / "tests" / name).open(encoding="utf-8", newline="") as f:
                questions = list(csv.DictReader(f))
            for q in questions:
                if q["type"] != "answer":
                    continue
                with self.subTest(file=name, id=q["id"]):
                    pages = ""
                    for source in q["expected_source"].split(";"):
                        page = ROOT / "sources" / "text" / f"{source}.txt"
                        self.assertTrue(page.exists(), f"no saved text for {source}")
                        pages += page.read_text(encoding="utf-8")
                    for phrase in filter(None, q["must_contain"].split("|")):
                        self.assertIn(phrase, pages)


if __name__ == "__main__":
    unittest.main()
