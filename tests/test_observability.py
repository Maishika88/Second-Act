"""Tests for the event log (observability). Run from the project folder:

    python -m unittest discover tests

The most important tests are the privacy ones: a made-up persona with unusual
words ("Zyxname", "Zyxcity"...) goes through the whole app, and we check that
none of those words ended up in the log. If someone later logs her answers by
mistake, these tests fail.

Claude is replaced by a fake, so the tests need no API key and cost nothing.
"""

import json
import os
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from streamlit.testing.v1 import AppTest

from observability import events
from observability.events import (
    estimate_cost,
    log_claude_call,
    log_event,
    log_intake_answer,
    log_search,
    read_events,
)
from intake.flow import answer
from rag.search import Passage

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ["Zyxname", "Zyxfield", "Zyxcity", "zyxnote", "zyxquestion"]


class LogTestCase(unittest.TestCase):
    """Every test writes to its own temporary log, never to logs/events.jsonl."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "events.jsonl"
        self.env = mock.patch.dict(os.environ, {"SECOND_ACT_LOG_FILE": str(self.log)})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def raw_log(self) -> str:
        return self.log.read_text(encoding="utf-8") if self.log.exists() else ""

    def assertNoSecrets(self):
        text = self.raw_log().lower()
        for word in SECRETS:
            self.assertNotIn(word.lower(), text, f"'{word}' leaked into the event log")


class PrivacyRuleTests(LogTestCase):
    def test_committed_settings_never_log_question_text(self):
        settings = tomllib.loads((ROOT / "settings.toml").read_text())
        self.assertFalse(settings["observability"]["log_question_text"])

    def test_personal_fields_are_refused(self):
        for field in ("name", "city", "text", "answer", "message"):
            with self.assertRaises(ValueError, msg=field):
                log_event("intake_answer", "s1", **{field: "Zyxname"})
        self.assertEqual(self.raw_log(), "")  # nothing was written

    def test_question_text_is_dropped_by_default(self):
        record = log_event("search", "s1", question_chars=11, question_text="zyxquestion")
        self.assertNotIn("question_text", record)
        self.assertNoSecrets()

    def test_question_text_kept_only_when_switched_on(self):
        with mock.patch.dict(events.OBS, {"log_question_text": True}):
            record = log_event("search", "s1", question_text="mat leave?")
        self.assertEqual(record["question_text"], "mat leave?")

    def test_intake_answer_logs_shape_not_content(self):
        record = log_intake_answer("s1", "challenges", answer(["Childcare", "I'd rather not say"], "zyxnote"))
        self.assertEqual(record["n_choices"], 2)
        self.assertTrue(record["typed"])
        self.assertTrue(record["rather_not_say"])
        self.assertNoSecrets()
        self.assertNotIn("Childcare", self.raw_log())


class ModelSettingsTests(unittest.TestCase):
    def test_no_sampling_settings_for_sonnet_5_5(self):
        # Claude Sonnet 5.5 returns an error for a non-default temperature, top_p or top_k.
        settings = tomllib.loads((ROOT / "settings.toml").read_text())
        for key in ("temperature", "top_p", "top_k"):
            self.assertNotIn(key, settings["model"])


class EventTests(LogTestCase):
    def test_each_event_is_one_json_line(self):
        log_event("session_start", "s1")
        log_event("intake_confirmed", "s1", n_answered=9)
        lines = self.raw_log().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(json.loads(lines[1])["n_answered"], 9)
        self.assertEqual([e["event"] for e in read_events(self.log)], ["session_start", "intake_confirmed"])

    def test_search_logs_sources_and_scores(self):
        p = Passage(source_id="esa-parental-leave", title="t", url="u", page_updated="d", retrieved="d", heading="How long", text="...", score=8.1)
        record = log_search("s1", "zyxquestion how long", [p], ms=3.2, min_score=5.0)
        self.assertFalse(record["not_covered"])
        self.assertEqual(record["results"][0]["source_id"], "esa-parental-leave")
        self.assertEqual(record["top_score"], 8.1)
        self.assertTrue(log_search("s1", "mortgage", [], ms=1.0, min_score=5.0)["not_covered"])
        self.assertNoSecrets()

    def test_cost_estimate(self):
        # 1,000 tokens in at $2 per million + 500 out at $10 per million = $0.007
        self.assertEqual(estimate_cost("claude-sonnet-5-5", 1000, 500), 0.007)
        self.assertIsNone(estimate_cost("a-model-with-no-price", 1000, 500))

    def test_claude_call_and_error(self):
        response = SimpleNamespace(
            usage=SimpleNamespace(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0),
            stop_reason="end_turn",
            _request_id="req_1",
        )
        ok = log_claude_call("s1", "claude-sonnet-5-5", 1800.0, response=response)
        self.assertEqual((ok["event"], ok["cost_usd"], ok["ms"]), ("claude_call", 0.007, 1800.0))
        err = log_claude_call("s1", "claude-sonnet-5-5", 90.0, error=TimeoutError())
        self.assertEqual((err["event"], err["error_type"]), ("claude_error", "TimeoutError"))


def fake_claude(*args, **kwargs):
    """Stands in for anthropic.Anthropic: replies 'Hello!' with made-up token counts."""
    reply = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="Hello! What would help most this week?")],
        usage=SimpleNamespace(input_tokens=1200, output_tokens=80, cache_read_input_tokens=0),
        stop_reason="end_turn",
        _request_id="req_fake",
    )
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))


class WholeAppTests(LogTestCase):
    """A made-up persona goes through the real app; the log must hold no secrets."""

    def submit(self, text=None, pick=None):
        at = self.at
        if text is not None:
            at.text_input[0].input(text)
        if pick is not None:
            at.button_group[0].set_value(pick)
        next(b for b in at.button if b.label == "Continue").click()
        at.run()

    def test_persona_walkthrough_logs_events_but_no_personal_words(self):
        with mock.patch("anthropic.Anthropic", fake_claude):
            self.at = AppTest.from_file("../app.py", default_timeout=30)
            self.at.secrets["ANTHROPIC_API_KEY"] = "not-a-real-key"
            self.at.run()
            self.submit(text="Zyxname Lastname")
            self.submit(pick="Looking for jobs as a newcomer to Canada")
            self.submit(pick="1 to 3 years")
            self.submit(pick="Yes")
            self.submit(pick="A job that matches my experience")
            self.submit(pick="Yes")
            self.submit(pick="Not working")
            self.submit(text="Zyxfield")
            self.submit(pick="More than 10")
            self.submit(pick=["Finding a job"])
            self.submit(pick=["Credential recognition"], text="zyxnote")
            self.submit(text="12 Zyxcity St")  # refused: has a number
            self.submit(text="Zyxcity")
            next(b for b in self.at.button if b.label == "Yes, that's right").click()
            self.at.run()
            self.at.chat_input[0].set_value("zyxquestion: how long is mat leave?").run()

        self.assertFalse(self.at.exception)
        kinds = [e["event"] for e in read_events(self.log)]
        self.assertEqual(kinds[0], "session_start")
        self.assertIn("intake_refused", kinds)
        self.assertIn("intake_confirmed", kinds)
        self.assertEqual(kinds.count("intake_answer"), 12)
        call = next(e for e in read_events(self.log) if e["event"] == "claude_call")
        self.assertEqual(call["output_tokens"], 80)
        self.assertGreater(call["cost_usd"], 0)
        self.assertEqual(len({e["session"] for e in read_events(self.log)}), 1)
        self.assertNoSecrets()


if __name__ == "__main__":
    unittest.main()
