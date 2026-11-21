"""Tests for cited answers (rag/answer.py and the chat in app.py).

Run from the project folder:

    python -m unittest discover tests

Claude is replaced by a fake that cites [1], so the tests need no API key.
They check that the sources reach Claude, that only cited sources are shown
under the answer, and that the saved chat keeps her plain words.
"""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from streamlit.testing.v1 import AppTest

from rag.answer import cited_sources, messages_for_claude, search_query, sources_block
from rag.search import Passage


def passage(n: int, updated: str = "2026-02-11") -> Passage:
    return Passage(
        source_id=f"src{n}",
        title=f"Title {n}",
        url=f"https://www.ontario.ca/page/{n}",
        page_updated=updated,
        retrieved="2026-11-06",
        heading=f"Heading {n}",
        text=f"Passage text {n}.",
    )


class SearchQueryTests(unittest.TestCase):
    def test_a_full_question_is_searched_on_its_own(self):
        q = "How long is parental leave in Ontario?"
        self.assertEqual(search_query(q, ["Something earlier entirely"]), q)

    def test_a_short_follow_up_borrows_the_previous_question(self):
        self.assertEqual(
            search_query("What about EI?", ["How long is parental leave?", "Is engineering regulated?"]),
            "Is engineering regulated? What about EI?",
        )

    def test_a_short_first_question_is_searched_as_it_is(self):
        self.assertEqual(search_query("mat leave?", []), "mat leave?")


class SourcesBlockTests(unittest.TestCase):
    def test_passages_are_numbered_with_dates_and_links(self):
        block = sources_block([passage(1), passage(2, updated="not shown")])
        self.assertTrue(block.startswith("<sources>") and block.endswith("</sources>"))
        self.assertIn("[1] Title 1 > Heading 1", block)
        self.assertIn("Page updated: 2026-02-11. Link: https://www.ontario.ca/page/1", block)
        self.assertIn("[2] Title 2 > Heading 2", block)
        self.assertIn("Page updated: date not shown.", block)

    def test_no_passages_says_so(self):
        self.assertIn("No passage in our official sources matched", sources_block([]))


class MessagesForClaudeTests(unittest.TestCase):
    def test_sources_go_on_the_last_question_only_and_the_chat_is_unchanged(self):
        chat = [
            {"role": "user", "content": "first question"},
            {"role": "assistant", "content": "first answer [1]", "sources": [{"n": 1}]},
            {"role": "user", "content": "second question"},
        ]
        sent = messages_for_claude(chat, [passage(1)])
        self.assertEqual(sent[0], {"role": "user", "content": "first question"})
        self.assertEqual(sent[1], {"role": "assistant", "content": "first answer [1]"})  # no extra keys
        self.assertTrue(sent[2]["content"].startswith("<sources>"))
        self.assertTrue(sent[2]["content"].endswith("Her question: second question"))
        self.assertEqual(chat[2]["content"], "second question")  # saved chat keeps her words


class CitedSourcesTests(unittest.TestCase):
    def test_only_numbers_in_the_reply_are_kept(self):
        ps = [passage(1), passage(2), passage(3)]
        cited = cited_sources("Yes [3]. Also this [1][3].", ps)
        self.assertEqual([n for n, _ in cited], [1, 3])

    def test_numbers_beyond_the_list_are_ignored(self):
        self.assertEqual(cited_sources("See [7].", [passage(1)]), [])

    def test_no_citations_means_no_sources(self):
        self.assertEqual(cited_sources("My official sources don't cover that.", [passage(1)]), [])


class FakeClaude:
    """Stands in for anthropic.Anthropic. Remembers what it was sent; replies citing [1]."""

    sent: list = []

    def __init__(self, *args, **kwargs):
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        FakeClaude.sent.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="Yes, it is regulated [1]. What would help next?")],
            usage=SimpleNamespace(input_tokens=1500, output_tokens=60, cache_read_input_tokens=0),
            stop_reason="end_turn",
            _request_id="req_fake",
        )


class WholeAppTests(unittest.TestCase):
    """A made-up persona finishes the intake and asks a question in the real app."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["SECOND_ACT_LOG_FILE"] = str(Path(self.tmp.name) / "events.jsonl")
        FakeClaude.sent = []

    def tearDown(self):
        os.environ.pop("SECOND_ACT_LOG_FILE", None)
        self.tmp.cleanup()

    def submit(self, text=None, pick=None):
        at = self.at
        if text is not None:
            at.text_input[0].input(text)
        if pick is not None:
            at.button_group[0].set_value(pick)
        next(b for b in at.button if b.label == "Continue").click()
        at.run()

    def test_question_gets_sources_and_shows_the_cited_one(self):
        with mock.patch("anthropic.Anthropic", FakeClaude):
            self.at = AppTest.from_file("../app.py", default_timeout=30)
            self.at.secrets["ANTHROPIC_API_KEY"] = "not-a-real-key"
            self.at.run()
            self.submit(text="Ada")
            self.submit(pick="Looking for jobs as a newcomer to Canada")
            self.submit(pick="1 to 3 years")
            self.submit(pick="Yes")
            self.submit(pick="A job that matches my experience")
            self.submit(pick="Yes")
            self.submit(pick="Not working")
            self.submit(text="Engineering")
            self.submit(pick="More than 10")
            self.submit(pick=["Finding a job"])
            self.submit(pick=["Credential recognition"])
            self.submit(text="Toronto")
            next(b for b in self.at.button if b.label == "Yes, that's right").click()
            self.at.run()
            self.at.chat_input[0].set_value("Is engineering a regulated profession in Ontario?").run()

        self.assertFalse(self.at.exception)
        # Two calls: the quick rewrite (small model), then the answer.
        self.assertEqual([c["model"] for c in FakeClaude.sent], ["claude-haiku-5-5", "claude-sonnet-5-5"])
        # Claude was sent the sources with her question, and our citation rules.
        last = FakeClaude.sent[-1]
        self.assertIn("<sources>", last["messages"][-1]["content"])
        self.assertIn("[1] Work in your profession or trade", last["messages"][-1]["content"])
        self.assertIn("Official sources and citations", last["system"])
        # Only the cited source is listed under the answer.
        self.assertEqual(self.at.expander[-1].label, "Sources used (1)")
        self.assertIn("Work in your profession or trade", self.at.expander[-1].markdown[0].value)
        # The saved chat keeps her plain question, without the sources block.
        self.assertEqual(self.at.session_state.messages[0]["content"],
                         "Is engineering a regulated profession in Ontario?")


if __name__ == "__main__":
    unittest.main()
