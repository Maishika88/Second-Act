"""Tests for query rewriting (rag/rewrite.py). No API key needed: Claude is faked.

Run from the project folder:

    python -m unittest discover tests
"""

import unittest
from types import SimpleNamespace

import anthropic

from rag.referrals import REFERRALS, is_official, referral_lines
from rag.rewrite import MAX_WORDS, OFF_TOPIC, fused_search, rewrite_prompt, rewrite_query
from rag.search import Passage


def passage(source_id: str, score: float = 10.0) -> Passage:
    return Passage(source_id, f"Title {source_id}", "https://example.ca", "2026-01-01", "2026-11-06",
                   f"Heading {source_id}", f"Text of {source_id}.", score)


class FakeIndex:
    """Returns fixed result lists: one for her words, one for the rewrite."""

    def __init__(self, results: dict[str, list[Passage]]):
        self.results = results
        self.asked: list[str] = []

    def search(self, question, k=3):
        self.asked.append(question)
        return self.results.get(question, [])[:k]


class FusedSearchTests(unittest.TestCase):
    def test_a_passage_high_in_both_lists_comes_first(self):
        index = FakeIndex({
            "mat leave": [passage("a"), passage("b"), passage("c")],
            "pregnancy leave parental leave": [passage("b"), passage("d")],
        })
        found = fused_search(index, "mat leave", "pregnancy leave parental leave", k=3)
        self.assertEqual([p.source_id for p, _ in found], ["b", "a", "d"])
        self.assertEqual([how for _, how in found], ["both", "her words", "rewrite"])

    def test_a_tie_goes_to_her_own_words(self):
        index = FakeIndex({"q": [passage("mine")], "rewrite": [passage("theirs")]})
        found = fused_search(index, "q", "rewrite", k=2)
        self.assertEqual([p.source_id for p, _ in found], ["mine", "theirs"])

    def test_without_a_rewrite_it_is_the_plain_search(self):
        index = FakeIndex({"q": [passage("a"), passage("b")]})
        found = fused_search(index, "q", None, k=3)
        self.assertEqual([(p.source_id, how) for p, how in found], [("a", "her words"), ("b", "her words")])
        self.assertEqual(index.asked, ["q"])

    def test_a_rewrite_identical_to_her_words_is_not_searched_twice(self):
        index = FakeIndex({"Mat leave": [passage("a")]})
        fused_search(index, "Mat leave", "mat leave", k=3)
        self.assertEqual(index.asked, ["Mat leave"])

    def test_nothing_found_by_either_means_not_covered(self):
        self.assertEqual(fused_search(FakeIndex({}), "mortgage", "home mortgage", k=3), [])


class FakeAPIError(anthropic.APIError):
    """An API error made without a real network request."""

    def __init__(self):
        Exception.__init__(self, "connection failed")


def fake_client(text=None, error=None):
    """A stand-in for anthropic.Anthropic that replies with text, or raises error."""
    sent = []

    def create(**kwargs):
        sent.append(kwargs)
        if error:
            raise error
        return SimpleNamespace(content=[SimpleNamespace(type="thinking", thinking=""),
                                        SimpleNamespace(type="text", text=text)])

    return SimpleNamespace(messages=SimpleNamespace(create=create), sent=sent)


class RewriteQueryTests(unittest.TestCase):
    def test_returns_the_phrase(self):
        client = fake_client("pregnancy leave parental leave length Ontario")
        phrase, response, error = rewrite_query(client, "how long is mat leave", [], "claude-haiku-5-5", 1024)
        self.assertEqual(phrase, "pregnancy leave parental leave length Ontario")
        self.assertIsNotNone(response)
        self.assertIsNone(error)

    def test_earlier_questions_are_sent_for_follow_ups(self):
        client = fake_client("EI maternity parental benefits")
        rewrite_query(client, "what about EI?", ["one", "How long is parental leave?"], "m", 1024)
        content = client.sent[0]["messages"][0]["content"]
        self.assertIn("How long is parental leave?", content)
        self.assertIn("Question: what about EI?", content)

    def test_only_the_first_line_is_kept_and_long_phrases_are_cut(self):
        long = " ".join(f"w{i}" for i in range(40)) + "\nSure, here is more text"
        phrase, _, _ = rewrite_query(fake_client(long), "q", [], "m", 1024)
        self.assertEqual(len(phrase.split()), MAX_WORDS)
        self.assertNotIn("Sure", phrase)

    def test_an_api_error_gives_no_phrase_and_does_not_raise(self):
        err = FakeAPIError()
        phrase, response, error = rewrite_query(fake_client(error=err), "q", [], "m", 1024)
        self.assertEqual((phrase, response, error), (None, None, err))

    def test_an_empty_reply_gives_no_phrase(self):
        phrase, _, _ = rewrite_query(fake_client("   "), "q", [], "m", 1024)
        self.assertIsNone(phrase)


    def test_chatter_before_the_phrase_is_removed(self):
        # Seen in Tiny's run on Nov 21 (question H5).
        for reply in ["Likely about job protection after leave. Search phrase: job-protected leave reinstatement",
                      "Likely about job protection after leave. Search phrase:\njob-protected leave reinstatement"]:
            phrase, _, _ = rewrite_query(fake_client(reply), "q", [], "m", 1024)
            self.assertEqual(phrase, "job-protected leave reinstatement", reply)

    def test_none_means_off_topic(self):
        for reply in ["NONE", "None.", "none"]:
            phrase, _, _ = rewrite_query(fake_client(reply), "best pizza in Toronto?", [], "m", 1024)
            self.assertEqual(phrase, OFF_TOPIC, reply)

    def test_a_refusal_sentence_is_never_searched(self):
        # Seen in Tiny's run on Nov 21: Haiku wrote this instead of a phrase.
        for reply in ["I can't find a match for this topic in the Ontario pages I search.",
                      "I can’t rewrite this one: filing income taxes is outside the topics",
                      "Sorry, that is outside these topics."]:
            phrase, _, _ = rewrite_query(fake_client(reply), "q", [], "m", 1024)
            self.assertEqual(phrase, OFF_TOPIC, reply)

    def test_off_topic_rewrite_is_not_searched(self):
        index = FakeIndex({"mortgage": [passage("a")]})
        fused_search(index, "mortgage", OFF_TOPIC, k=3)
        self.assertEqual(index.asked, ["mortgage"])


class TopicListTests(unittest.TestCase):
    def test_the_gate_lists_every_source_title(self):
        import csv
        from pathlib import Path
        path = Path(__file__).resolve().parent.parent / "sources" / "sources.csv"
        with path.open(encoding="utf-8", newline="") as f:
            titles = [row["title"] for row in csv.DictReader(f)]
        prompt = rewrite_prompt()
        for title in titles:
            self.assertIn(title, prompt)
        self.assertIn("exactly NONE", prompt)


class ReferralTests(unittest.TestCase):
    def test_every_referral_link_is_on_an_official_domain(self):
        for r in REFERRALS:
            self.assertTrue(r.url.startswith("https://"), r.url)
            self.assertTrue(is_official(r.url), r.url)

    def test_lookalike_domains_are_not_official(self):
        for url in ["https://ontario.ca.example.com", "https://fakeontario.ca", "https://canada.ca-help.com"]:
            self.assertFalse(is_official(url), url)

    def test_claude_gets_the_same_list(self):
        from pathlib import Path
        text = (Path(__file__).resolve().parent.parent / "prompts" / "system.md").read_text()
        self.assertIn("{REFERRALS}", text)  # app.py fills this from rag/referrals.py
        for r in REFERRALS:
            self.assertIn(r.url, referral_lines())


if __name__ == "__main__":
    unittest.main()
