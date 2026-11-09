"""The intake's logic, kept apart from the screen so it can be tested.

Her answers live in a "profile": a plain dict from question key to answer.
Each answer is a dict with two parts:
    {"choices": ["Childcare", "Language"], "text": "my shifts change weekly"}
"choices" holds the buttons she picked, "text" anything she typed. A typed-only
question (like her name) uses only "text".

Nothing here touches Streamlit or the internet, so tests/test_intake.py can
check the whole flow in a fraction of a second.
"""

from __future__ import annotations

import re

from intake.questions import BY_KEY, CHAPTERS, QUESTIONS, RATHER_NOT_SAY, SITUATIONS, Question


def answer(choices: list[str] | None = None, text: str = "") -> dict:
    return {"choices": list(choices or []), "text": text.strip()}


def situation(profile: dict) -> str | None:
    """Her situation's short name (parental, newcomer, caregiving, other), or None."""
    picked = profile.get("situation", {}).get("choices", [])
    if picked and picked[0] in SITUATIONS:
        return SITUATIONS[picked[0]]
    if picked == [RATHER_NOT_SAY]:
        return "other"
    return None


def applies(q: Question, profile: dict) -> bool:
    """Should this question be asked, given her answers so far?"""
    if q.show_if is not None and situation(profile) not in q.show_if:
        return False
    if q.also_if is not None:
        earlier_key, needed = q.also_if
        if needed not in profile.get(earlier_key, {}).get("choices", []):
            return False
    return True


def visible_questions(profile: dict) -> list[Question]:
    """The questions that apply to her, in order (facts included)."""
    return [q for q in QUESTIONS if applies(q, profile)]


def current_question(profile: dict) -> Question | None:
    """The next question she hasn't answered, or None when the intake is done."""
    for q in visible_questions(profile):
        if not q.is_fact and q.key not in profile:
            return q
    return None


def is_complete(profile: dict) -> bool:
    return current_question(profile) is None


def progress_line(q: Question) -> str:
    return f"Getting to know you · {q.chapter} of {len(CHAPTERS)}: {CHAPTERS[q.chapter]}"


def format_answer(ans: dict) -> str:
    """How her answer reads back to her, e.g. 'Childcare, Language: my shifts change weekly'."""
    choices = ", ".join(ans.get("choices", []))
    text = ans.get("text", "")
    if choices and text:
        return f"{choices}: {text}"
    return choices or text or "Skipped"


def summary_rows(profile: dict) -> list[tuple[str, str, str]]:
    """(question key, label, answer) for every answered question that still applies.

    If she changes her situation, answers to the old situation's follow-ups
    drop out of the summary (and out of what Claude sees) automatically.
    """
    return [
        (q.key, q.label, format_answer(profile[q.key]))
        for q in visible_questions(profile)
        if not q.is_fact and q.key in profile
    ]


def first_name(profile: dict) -> str:
    return profile.get("name", {}).get("text", "")


def profile_for_claude(profile: dict) -> str:
    """Her answers as short lines, to give Claude along with the system prompt."""
    lines = [f"- {label}: {value}" for key, label, value in summary_rows(profile) if key != "name"]
    return "What she told us in the intake:\n" + "\n".join(lines)


# ---- Privacy checks (Tiny's rule: first name only; city, never house or unit number) ----

def check_name(text: str) -> tuple[str, str]:
    """Return (name to keep, a gentle note or '')."""
    text = text.strip()
    if not text:
        return "", ""
    words = text.split()
    if len(words) > 1:
        return words[0][:40], f"I'll just use {words[0][:40]}. A first name is all I need."
    return text[:40], ""


def check_city(text: str) -> str:
    """Return a warning if the city answer looks like it has a house or unit number."""
    if re.search(r"\d", text):
        return "Please leave out house and unit numbers (and postal codes). A city or town, or a street name, is enough."
    return ""


# ---- Short acknowledgements: one specific line before the next question ----

SITUATION_ACKS = {
    "parental": "Thanks. Coming back after a leave is a big shift, and you have rights that protect your job.",
    "newcomer": "Thanks. Moving countries and rebuilding a career is a lot to carry. Let's make it practical.",
    "caregiving": "Thanks. Coming back after caring for someone takes a lot. Let's make this practical.",
    "other": "Thanks for telling me. I'll do my best to point you to the right help.",
}


def acknowledgement(q: Question, ans: dict, profile: dict) -> str:
    """One short line reflecting her answer, or '' when none is needed.

    These are fixed sentences for now. Once the API key is in, Claude can write
    a more personal line from the same answer.
    """
    if RATHER_NOT_SAY in ans.get("choices", []) or not (ans.get("choices") or ans.get("text")):
        return "That's fine, we can skip that."
    if q.key == "name":
        return f"Nice to meet you, {ans['text']}."
    if q.key == "situation":
        return SITUATION_ACKS.get(situation(profile) or "other", "")
    if q.key == "time_away" and "More than 3 years" in ans["choices"]:
        return "Three years or more is common, and skills you used while away still count."
    if q.key == "experience" and ans["choices"] and ans["choices"][0] in ("6 to 10", "More than 10"):
        return "That's real depth. The plan will aim at roles that match it, not entry level."
    if q.key == "challenges":
        return "Thank you. The plan will work around these, not ignore them."
    return ""
