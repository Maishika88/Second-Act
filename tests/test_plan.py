"""Tests for the 90-day plan (plan/builder.py) and the three personas.

Run from the project folder:

    python -m unittest discover tests

No API key needed: Claude is faked. What these check:
- each persona's plan searches find the right official pages;
- the code check drops any step citing an unknown passage or an unofficial service;
- the request to Claude asks for structured output and carries the sources;
- the whole app: a persona clicks "Make my 90-day plan" and sees the plan.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from streamlit.testing.v1 import AppTest

from intake.flow import answer
from plan.builder import (
    PLAN_INSTRUCTIONS,
    PLAN_SCHEMA,
    STEP_SCHEMA,
    STAGES,
    build_plan,
    check_plan,
    cited_in_plan,
    gather_passages,
    plan_queries,
    plan_request,
)
from rag.search import Passage, default_index

ROOT = Path(__file__).resolve().parent.parent
PERSONAS = json.loads((ROOT / "personas" / "personas.json").read_text(encoding="utf-8"))["personas"]


def persona_profile(persona: dict) -> dict:
    return {k: answer(v.get("choices"), v.get("text", "")) for k, v in persona["answers"].items()}


def passage(n: int) -> Passage:
    return Passage(f"src{n}", f"Title {n}", f"https://www.ontario.ca/{n}", "2026-01-01", "2026-11-06",
                   f"Heading {n}", f"Text {n}.")


def step(action="Do a thing", sources=(), resource=""):
    return {"action": action, "why": "It helps.", "first_task": "Open the page",
            "done_when": "You have a date", "sources": list(sources), "resource": resource}


def offered(*ids):
    from plan.resources import load_resources
    return [load_resources()[i] for i in ids]


class PersonaSearchTests(unittest.TestCase):
    """Each persona's plan should draw on the official pages for her situation."""

    EXPECTED = {
        "amara": {"esa-parental-leave", "childcare-agreement"},
        "lin": {"jobbank-newcomers", "work-in-profession", "esa-job-postings"},
        "joy": {"better-jobs-ontario", "micro-credentials"},
        "nadia": {"esa-parental-leave", "childcare-agreement", "ei-maternity-parental"},
        "rosa": {"employment-ontario", "better-jobs-ontario"},
    }

    def test_each_persona_gets_her_key_pages(self):
        index = default_index()
        for persona in PERSONAS:
            with self.subTest(persona=persona["id"]):
                found = {p.source_id for p in gather_passages(index, persona_profile(persona))}
                self.assertTrue(self.EXPECTED[persona["id"]] <= found, found)

    def test_each_persona_answers_the_whole_intake_with_real_button_labels(self):
        from intake.flow import current_question
        from intake.questions import BY_KEY
        for persona in PERSONAS:
            with self.subTest(persona=persona["id"]):
                profile = persona_profile(persona)
                self.assertIsNone(current_question(profile))
                for key, ans in profile.items():
                    for choice in ans["choices"]:
                        self.assertIn(choice, BY_KEY[key].options)

    def test_at_most_ten_passages_and_two_per_page(self):
        index = default_index()
        for persona in PERSONAS:
            passages = gather_passages(index, persona_profile(persona))
            self.assertLessEqual(len(passages), 10)
            ids = [p.source_id for p in passages]
            self.assertTrue(all(ids.count(i) <= 2 for i in ids), ids)

    def test_queries_follow_her_answers(self):
        lin = persona_profile(next(p for p in PERSONAS if p["id"] == "lin"))
        queries = plan_queries(lin)
        self.assertIn("Civil engineering regulated profession licence", queries)
        self.assertTrue(any("credential recognition" in q for q in queries))


class NoTimeEstimateTests(unittest.TestCase):
    def test_steps_have_no_time_estimate(self):
        # Tiny, Nov 21: we can't know how long a step takes her, so we don't guess.
        self.assertNotIn("time", STEP_SCHEMA["properties"])
        self.assertNotIn("min\"", PLAN_INSTRUCTIONS)


class CheckPlanTests(unittest.TestCase):
    def plan(self, *stages):
        return {"intro": "Hi.", "check_in": "What would you change?", "stages": list(stages)}

    def test_good_steps_are_kept(self):
        raw = self.plan({"days": "Days 1-30", "focus": "Get ready", "steps": [
            step(sources=[2, 1, 2]), step("Call them", resource="eo-appointment"), step("Update resume")]})
        checked, dropped = check_plan(raw, [passage(1), passage(2)], offered("eo-appointment"))
        self.assertEqual(dropped, 0)
        self.assertEqual(checked["stages"][0]["steps"][0]["sources"], [1, 2])  # sorted, no repeats
        self.assertEqual(cited_in_plan(checked), [1, 2])

    def test_a_step_citing_a_passage_we_did_not_give_is_dropped(self):
        raw = self.plan({"days": "Days 1-30", "focus": "f", "steps": [step(sources=[3]), step(sources=[0]), step()]})
        checked, dropped = check_plan(raw, [passage(1), passage(2)], [])
        self.assertEqual(dropped, 2)
        self.assertEqual(len(checked["stages"][0]["steps"]), 1)

    def test_a_step_naming_a_resource_we_did_not_offer_is_dropped(self):
        raw = self.plan({"days": "Days 1-30", "focus": "f", "steps": [
            step(resource="best-jobs-agency-inc"),  # made up
            step(resource="geo"),  # real, but not offered for this plan
            step(resource="eo-appointment"), step()]})
        checked, dropped = check_plan(raw, [], offered("eo-appointment"))
        self.assertEqual(dropped, 2)

    def test_stages_are_ordered_and_empty_ones_removed(self):
        raw = self.plan(
            {"days": "Days 61-90", "focus": "c", "steps": [step()]},
            {"days": "Days 31-60", "focus": "b", "steps": [step(sources=[9])]},  # all dropped
            {"days": "Days 1-30", "focus": "a", "steps": [step()]},
        )
        checked, _ = check_plan(raw, [passage(1)], [])
        self.assertEqual([s["days"] for s in checked["stages"]], ["Days 1-30", "Days 61-90"])


GOOD_PLAN = {
    "intro": "Hi Lin, here is a plan built around your engineering experience.",
    "stages": [
        {"days": d, "focus": f"Focus {i}", "milestone": f"By day {30 * i}, you'll have done {i}.",
         "steps": [step(f"Step {i}a", sources=[1]), step(f"Step {i}b", resource="reg-professional-engineers-ontario")]}
        for i, d in enumerate(STAGES, 1)
    ],
    "check_in": "Would you like to adjust anything?",
}


def fake_client(text=None, error=None):
    sent = []

    def create(**kwargs):
        sent.append(kwargs)
        if error:
            raise error
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)])

    return SimpleNamespace(messages=SimpleNamespace(create=create), sent=sent)


class BuildPlanTests(unittest.TestCase):
    SETTINGS = {"model": "claude-sonnet-5-5", "max_tokens": 8000, "effort": "medium"}

    def test_asks_for_structured_output_with_sources_and_returns_the_plan(self):
        client = fake_client(json.dumps(GOOD_PLAN))
        plan, _, error = build_plan(client, "system", {}, [passage(1)], offered("geo"), [], self.SETTINGS)
        self.assertIsNone(error)
        self.assertEqual(plan, GOOD_PLAN)
        sent = client.sent[0]
        self.assertEqual(sent["extra_body"]["output_config"]["format"]["schema"], PLAN_SCHEMA)
        content = sent["messages"][0]["content"]
        self.assertIn("[1] Title 1 > Heading 1", content)
        self.assertIn("- geo: Global Experience Ontario.", content)
        self.assertIn("<plan_building_blocks>", content)

    def test_changes_she_told_us_are_included(self):
        text = plan_request({}, [passage(1)], [], ["I found part-time childcare"])
        self.assertIn("- I found part-time childcare", text)

    def test_bad_json_or_an_error_gives_no_plan_and_does_not_raise(self):
        plan, _, error = build_plan(fake_client("not json"), "s", {}, [], [], [], self.SETTINGS)
        self.assertIsNone(plan)
        self.assertIsNotNone(error)
        plan, _, error = build_plan(fake_client(error=TimeoutError()), "s", {}, [], [], [], self.SETTINGS)
        self.assertIsNone(plan)
        self.assertIsInstance(error, TimeoutError)


class FakeClaude:
    """Replies with GOOD_PLAN to the plan request, and plain text otherwise."""

    def __init__(self, *args, **kwargs):
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        is_plan = "output_config" in kwargs.get("extra_body", {}) and "format" in kwargs["extra_body"]["output_config"]
        text = json.dumps(GOOD_PLAN) if is_plan else "Hello [1]."
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            usage=SimpleNamespace(input_tokens=3000, output_tokens=900, cache_read_input_tokens=0),
            stop_reason="end_turn",
            _request_id="req_fake",
        )


class WholeAppPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SECOND_ACT_LOG_FILE"] = str(Path(self.tmp.name) / "events.jsonl")

    def tearDown(self):
        os.environ.pop("SECOND_ACT_LOG_FILE", None)
        self.tmp.cleanup()

    def test_make_my_plan_shows_three_stages(self):
        lin = next(p for p in PERSONAS if p["id"] == "lin")
        with mock.patch("anthropic.Anthropic", FakeClaude):
            at = AppTest.from_file("../app.py", default_timeout=30)
            at.secrets["ANTHROPIC_API_KEY"] = "not-a-real-key"
            at.session_state["profile"] = persona_profile(lin)  # her intake, already answered
            at.session_state["confirmed"] = True
            at.run()
            next(b for b in at.button if b.label == "Make my 90-day plan").click()
            at.run()

        self.assertFalse(at.exception)
        headings = [m.value for m in at.markdown if m.value.startswith("#### ")]
        self.assertEqual(headings, [f"#### {d}: Focus {i}" for i, d in enumerate(STAGES, 1)])
        self.assertEqual(at.session_state["plan"]["intro"], GOOD_PLAN["intro"])
        self.assertTrue(any(e.label.startswith("Sources used") for e in at.expander))
        self.assertEqual(len(at.checkbox), 6)  # a tick box per step
        page = " ".join(m.value for m in at.markdown)
        self.assertIn("**Start with:** Open the page", page)
        self.assertIn("[Professional Engineers Ontario](http://www.peo.on.ca/)", page)  # from the CSV
        self.assertEqual([x.value for x in at.success][:1], ["By day 30, you'll have done 1."])
        log = (Path(self.tmp.name) / "events.jsonl").read_text()
        self.assertIn('"event": "plan"', log)
        self.assertNotIn("Civil engineering", log)  # her answers never reach the log
        self.assertNotIn("Focus 1", log)  # nor the plan's text


if __name__ == "__main__":
    unittest.main()
