"""Tests for the vetted resource list, plan tracks and the plan scorecard.

Run from the project folder:

    python -m unittest discover tests
"""

import json
import re
import unittest
from pathlib import Path

from intake.flow import answer
from plan.quality import score
from plan.resources import load_resources, matching_regulators, resources_for, resources_block
from plan.tracks import MAX_TRACKS, tracks_block, tracks_for
from rag.referrals import is_official

ROOT = Path(__file__).resolve().parent.parent
PERSONAS = {p["id"]: {k: answer(v.get("choices"), v.get("text", "")) for k, v in p["answers"].items()}
            for p in json.loads((ROOT / "personas" / "personas.json").read_text(encoding="utf-8"))["personas"]}
KINDS = {"service", "finder", "tool", "program", "source", "regulator", "community"}


class ResourceListTests(unittest.TestCase):
    """The safety rules for every row of resources/resources.csv."""

    def test_every_row_is_complete(self):
        for r in load_resources().values():
            with self.subTest(r.id):
                self.assertIn(r.kind, KINDS)
                self.assertTrue(r.name and r.for_what)
                self.assertRegex(r.url, r"^https?://")
                self.assertRegex(r.checked, r"^\d{4}-\d{2}-\d{2}$")

    def test_every_link_is_vouched_for_by_an_official_page_or_our_vetted_lists(self):
        for r in load_resources().values():
            with self.subTest(r.id):
                self.assertTrue(is_official(r.vouched_by) or r.vouched_by.startswith(("research doc", "our vetted source list")),
                                r.vouched_by)

    def test_regulators_and_community_programs_come_from_ontario_ca_lists(self):
        for r in load_resources().values():
            if r.kind == "regulator":
                self.assertEqual(r.vouched_by, "https://www.ontario.ca/page/work-your-profession-or-trade")
            if r.kind == "community":
                self.assertEqual(r.vouched_by, "https://www.ontario.ca/page/womens-economic-security-program-wesp")

    def test_phone_lines_are_on_official_domains(self):
        for r in load_resources().values():
            if r.kind == "service":
                self.assertTrue(is_official(r.url), r.url)

    def test_ids_are_simple(self):
        for rid in load_resources():
            self.assertRegex(rid, r"^[a-z0-9-]+$")


class SelectionTests(unittest.TestCase):
    def ids(self, persona):
        return [r.id for r in resources_for(PERSONAS[persona])]

    def test_regulator_matching(self):
        names = lambda field: {r.name for r in matching_regulators(field)}  # noqa: E731
        self.assertIn("Professional Engineers Ontario", names("Civil engineering"))
        self.assertIn("College of Nurses of Ontario", names("nurse"))
        self.assertIn("Ontario College of Teachers", names("High school teacher"))
        self.assertEqual(names("Marketing"), set())

    def test_lin_gets_her_regulator_and_newcomer_services(self):
        ids = self.ids("lin")
        for expected in ("reg-professional-engineers-ontario", "geo", "ircc-newcomer-services", "eo-appointment"):
            self.assertIn(expected, ids)

    def test_amara_gets_rights_lines(self):
        ids = self.ids("amara")
        for expected in ("esa-info-centre", "service-canada-ei", "src-esa-parental-leave", "src-childcare-agreement"):
            self.assertIn(expected, ids)
        self.assertNotIn("geo", ids)  # newcomer-only

    def test_joy_gets_training_options(self):
        ids = self.ids("joy")
        for expected in ("better-jobs-ontario-page", "src-micro-credentials", "eo-appointment"):
            self.assertIn(expected, ids)

    def test_never_more_than_thirty(self):
        for persona in PERSONAS:
            self.assertLessEqual(len(resources_for(PERSONAS[persona])), 30)

    def test_block_lists_ids_not_links(self):
        block = resources_block(resources_for(PERSONAS["lin"]))
        self.assertIn("- reg-professional-engineers-ontario: Professional Engineers Ontario.", block)
        self.assertNotIn("http", block)  # Claude never sees or copies links


class TrackTests(unittest.TestCase):
    def test_tracks_follow_her_goals_up_to_three(self):
        many = {"goals": answer(["Finding a job", "Feeling more confident", "Building skills",
                                 "Knowing my rights and benefits"])}
        self.assertEqual(len(tracks_for(many)), MAX_TRACKS)
        self.assertEqual(tracks_for({}), ["Finding a job"])

    def test_block_has_goal_tracks_and_situation_steps(self):
        block = tracks_block(PERSONAS["amara"])
        self.assertIn("Track: Knowing my rights and benefits", block)
        self.assertIn("Track: Feeling more confident", block)
        self.assertIn("Confirm her return date and schedule with her manager", block)  # same employer
        self.assertIn("Her timeline: She goes back to work within a month", block)

    def test_parental_plan_follows_when_she_goes_back(self):
        base = {"situation": answer(["Returning after parental leave"])}
        for when, expected in [("Within a month", "before your first day"),
                               ("More than 3 months", "while she's still on leave"),
                               ("Not decided yet", "choosing a return date")]:
            with self.subTest(when):
                self.assertIn(expected, tracks_block({**base, "return_when": answer([when])}))
        self.assertIn("Don't open the plan with leave rules", tracks_block(base))

    def test_new_job_seekers_get_a_search_step_not_a_talk_with_hr(self):
        block = tracks_block({"situation": answer(["Returning after parental leave"]),
                              "same_employer": answer(["Something new"])})
        self.assertIn("line up with the end of her leave", block)
        self.assertNotIn("manager or HR", block)

    def test_other_situations_get_no_return_timeline(self):
        self.assertNotIn("Her timeline", tracks_block(PERSONAS["lin"]))


class ScoreTests(unittest.TestCase):
    def test_scorecard(self):
        plan = {"stages": [{"milestone": "By day 30...", "steps": [
            {"first_task": "Call", "resource": "geo", "done_when": "Booked", "sources": [1]},
            {"first_task": "", "resource": "", "done_when": "x", "sources": []},
        ]}]}
        s = score(plan, dropped=1)
        self.assertEqual((s["steps"], s["with_first_task_pct"], s["with_resource_pct"], s["cited_pct"], s["dropped"]),
                         (2, 50, 50, 50, 1))


if __name__ == "__main__":
    unittest.main()
