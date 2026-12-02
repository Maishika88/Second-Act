"""Tests for the intake. Run from the project folder:

    python -m unittest discover tests

The first group checks the flow logic (which question comes next). The second
group drives the real app screen with Streamlit's built-in tester, AppTest,
which clicks buttons the way she would, with no browser and no API key.
"""

import os
import tempfile
import unittest

from streamlit.testing.v1 import AppTest

from intake.flow import (
    answer,
    check_city,
    check_name,
    current_question,
    is_complete,
    profile_for_claude,
    summary_rows,
)
from intake.data_note import data_note
from intake.questions import QUESTIONS, RATHER_NOT_SAY
from rag.search import default_index

# Keep test clicks out of your real event log (logs/events.jsonl).
os.environ.setdefault("SECOND_ACT_LOG_FILE", os.path.join(tempfile.gettempdir(), "second-act-test-events.jsonl"))


def answered_keys(profile):
    return [key for key, _, _ in summary_rows(profile)]


class FlowTests(unittest.TestCase):
    def walk(self, situation_button, pick=None):
        """Answer every question with its first button (or typed text) and
        return the order the questions were asked in."""
        pick = pick or {}
        profile, asked = {}, []
        while (q := current_question(profile)) is not None:
            asked.append(q.key)
            if q.key == "situation":
                profile[q.key] = answer([situation_button])
            elif q.key in pick:
                profile[q.key] = answer([pick[q.key]])
            elif q.options:
                profile[q.key] = answer([q.options[0]])
            else:
                profile[q.key] = answer(text="Sample")
            self.assertLess(len(asked), 40, "the intake never ended")
        return profile, asked

    def test_starts_with_name_then_situation(self):
        self.assertEqual(current_question({}).key, "name")
        self.assertEqual(current_question({"name": answer(text="Amina")}).key, "situation")

    def test_newcomer_gets_only_newcomer_follow_ups(self):
        _, asked = self.walk("Looking for jobs as a newcomer to Canada", {"working_now": "Not working"})
        self.assertIn("work_eligible", asked)
        self.assertIn("job_goal", asked)
        self.assertNotIn("same_sector", asked)  # only asked if she is working
        self.assertNotIn("same_employer", asked)
        self.assertNotIn("return_when", asked)
        self.assertNotIn("still_caring", asked)

    def test_newcomer_who_is_working_gets_same_sector(self):
        _, asked = self.walk(
            "Looking for jobs as a newcomer to Canada",
            {"working_now": "Working, but below my experience"},
        )
        self.assertIn("same_sector", asked)

    def test_parental_and_caregiving_follow_ups(self):
        _, parental = self.walk("Returning after parental leave")
        self.assertEqual(
            [k for k in parental if k in ("same_employer", "return_when", "ei_benefits", "child_under_6")],
            ["same_employer", "return_when", "ei_benefits", "child_under_6"],
        )
        _, caring = self.walk("Returning after caring for a family member")
        self.assertIn("still_caring", caring)
        self.assertNotIn("work_eligible", caring)

    def test_other_asks_for_a_sentence(self):
        _, asked = self.walk("Other")
        self.assertIn("situation_other", asked)

    def test_follow_ups_come_before_field_and_city_is_last(self):
        _, asked = self.walk("Returning after parental leave")
        self.assertLess(asked.index("child_under_6"), asked.index("field"))
        self.assertEqual(asked[-1], "city")

    def test_changing_situation_drops_old_follow_ups(self):
        profile, _ = self.walk("Returning after parental leave")
        self.assertTrue(is_complete(profile))
        profile["situation"] = answer(["Looking for jobs as a newcomer to Canada"])
        self.assertNotIn("same_employer", answered_keys(profile))  # hidden from summary and Claude
        self.assertEqual(current_question(profile).key, "work_eligible")  # new follow-ups get asked

    def test_profile_for_claude_leaves_out_the_name(self):
        profile, _ = self.walk("Returning after parental leave")
        profile["name"] = answer(text="Amina")
        text = profile_for_claude(profile)
        self.assertNotIn("Amina", text)
        self.assertIn("Situation: Returning after parental leave", text)

    def test_every_choice_question_can_be_skipped(self):
        # The screen adds "I'd rather not say" to every button list; make sure
        # no question already has it (it would show twice).
        for q in QUESTIONS:
            self.assertNotIn(RATHER_NOT_SAY, q.options, q.key)


class PrivacyTests(unittest.TestCase):
    def test_name_keeps_first_word_only(self):
        self.assertEqual(check_name("Amina Yusuf")[0], "Amina")
        self.assertEqual(check_name("Amina"), ("Amina", ""))

    def test_city_with_numbers_is_refused(self):
        self.assertTrue(check_city("12 King St, Unit 4"))
        self.assertEqual(check_city("Mississauga"), "")


class FactTests(unittest.TestCase):
    def test_every_early_fact_points_at_a_real_saved_passage(self):
        passages = {(p.source_id, p.heading) for p in default_index().passages}
        for q in QUESTIONS:
            if q.is_fact:
                self.assertIn(q.fact, passages, f"{q.key}: passage not found in sources/text")


class DataNoteTests(unittest.TestCase):
    def test_ai_off_says_nothing_leaves_the_tab(self):
        note = data_note(ai_on=False)
        self.assertIn("nothing you type leaves this tab", note)
        self.assertNotIn("United States", note)

    def test_ai_on_says_where_data_goes_with_sources(self):
        note = data_note(ai_on=True)
        self.assertIn("Anthropic's Claude API", note)
        self.assertIn("United States", note)
        self.assertIn("platform.claude.com/docs/en/manage-claude/data-residency", note)

    def test_both_versions_ask_her_not_to_type_identifying_details(self):
        for ai_on in (False, True):
            self.assertIn("Social Insurance Number", data_note(ai_on))


class AppScreenTests(unittest.TestCase):
    def setUp(self):
        self.at = AppTest.from_file("../app.py", default_timeout=30).run()

    def submit(self, text=None, pick=None):
        at = self.at
        if text is not None:
            at.text_input[0].input(text)
        if pick is not None:
            at.button_group[0].set_value(pick)
        next(b for b in at.button if b.label == "Continue").click()
        at.run()

    def test_first_screen_shows_the_data_note_open(self):
        self.assertIn("Please don't type", self.at.info[0].value)
        note = self.at.expander[0]
        self.assertEqual(note.label, "About your information")
        self.assertIn("public web pages", " ".join(m.value for m in note.markdown))

    def test_first_screen_asks_for_name(self):
        self.assertFalse(self.at.exception)
        self.assertIn("What would you like me to call you?", self.at.chat_message[0].markdown[0].value)

    def test_full_newcomer_intake_reaches_summary(self):
        self.submit(text="Amina Yusuf")
        self.assertEqual(self.at.session_state.profile["name"]["text"], "Amina")
        self.submit(pick="Looking for jobs as a newcomer to Canada")
        self.submit(pick="1 to 3 years")
        self.submit(pick="Yes")  # eligible
        self.submit(pick="A job that matches my experience")
        self.submit(pick="Yes")  # regulated
        self.submit(pick="Not working")
        # The early fact (Canadian experience rule) is now on screen, word for word.
        shown = " ".join(m.value for m in self.at.markdown)
        self.assertIn("requirements related to Canadian experience", shown)
        self.submit(text="Accounting")
        self.submit(pick="More than 10")
        self.submit(pick=["Finding a job", "Building skills"])
        self.submit(pick=["Credential recognition"], text="evenings are hard")
        self.submit(text="12 King St")  # refused: has a number
        self.assertNotIn("city", self.at.session_state.profile)
        self.submit(text="Mississauga")
        shown = " ".join(m.value for m in self.at.markdown)
        self.assertIn("Did I get that right?", shown)
        self.assertIn("Credential recognition: evenings are hard", shown)
        self.assertFalse(self.at.exception)

    def test_empty_continue_shows_a_gentle_warning(self):
        self.submit(text="Amina")
        self.submit()  # no button picked, nothing typed
        self.assertEqual(len(self.at.warning), 1)
        self.assertNotIn("situation", self.at.session_state.profile)


if __name__ == "__main__":
    unittest.main()
