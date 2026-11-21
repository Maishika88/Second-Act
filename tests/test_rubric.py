"""Tests for the plan rubric (plan/rubric.py) and the plan text file.

Run from the project folder:

    python -m unittest discover tests
"""

import csv
import tempfile
import unittest
from pathlib import Path

from plan.quality import as_text
from plan.rubric import COLUMNS, RUBRIC, SCORES_CSV, add_missing_personas, persona_ids, read_scores, summarize
from rag.search import Passage


def row(persona, scorer="TN", **scores):
    return {"persona": persona, "scorer": scorer, **{k: str(v) for k, v in scores.items()}}


class RubricTests(unittest.TestCase):
    def test_averages_and_low_scores(self):
        full = {key: 4 for key, _ in RUBRIC}
        rows = [row("lin", **full), row("joy", **{**full, "accurate": 2}, notes="EI amount not on page")]
        s = summarize(rows)
        self.assertEqual(s["per_question"]["accurate"], 3.0)
        self.assertEqual(s["per_plan"]["lin (TN)"], 4.0)
        self.assertEqual(s["scored"], 10)
        self.assertEqual(s["low"], [("joy (TN)", "accurate", 2, "EI amount not on page")])

    def test_blank_scores_are_skipped_and_bad_ones_refused(self):
        self.assertEqual(summarize([row("lin", fits_her="")])["scored"], 0)
        with self.assertRaises(ValueError):
            summarize([row("lin", fits_her="7")])

    def test_score_sheet_gets_a_row_per_persona_and_keeps_existing_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scores.csv"
            with path.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=COLUMNS, restval="")
                w.writeheader()
                w.writerow(row("lin", fits_her=5))
            added = add_missing_personas(path)
            self.assertNotIn("lin", added)
            rows = read_scores(path)
            self.assertEqual(sorted(r["persona"] for r in rows), sorted(persona_ids()))
            self.assertEqual(next(r for r in rows if r["persona"] == "lin")["fits_her"], "5")

    def test_committed_score_sheet_has_the_rubric_columns(self):
        with SCORES_CSV.open(newline="") as f:
            self.assertEqual(next(csv.reader(f)), COLUMNS)


class PlanTextTests(unittest.TestCase):
    def test_plan_file_lists_the_cited_pages_to_check(self):
        p = Passage("src1", "Parental leave", "https://www.ontario.ca/x", "2026-01-01", "2026-11-06", "Reinstatement", "t")
        step = {"action": "Ask HR", "why": "w", "first_task": "Email", "time": "10 min", "done_when": "Sent",
                "sources": [1], "resource": ""}
        plan = {"intro": "Hi.", "check_in": "How does the 90-day plan feel?",
                "stages": [{"days": "Days 1-30", "focus": "f", "milestone": "m", "steps": [step]}]}
        text = as_text(plan, [p])
        self.assertIn("[1] Parental leave > Reinstatement (https://www.ontario.ca/x)", text)


if __name__ == "__main__":
    unittest.main()
