"""What a good plan looks like for each goal and each situation.

A plan mixes up to MAX_TRACKS "tracks", one per goal she picked, plus the
steps her situation needs. Each track is a list of building blocks: the steps
an employment counsellor would expect to see. Claude fills in the details for
her (her field, her city, the resources we offer), so the plan is specific,
but its shape is something we designed and can explain.

Edit these lists to change what plans contain. They are plain text on purpose.
"""

from __future__ import annotations

from intake.flow import situation

MAX_TRACKS = 3

GOAL_TRACKS = {
    "Finding a job": [
        "Name 2 or 3 target job titles that fit her field and experience, and look each one up",
        "Refresh her resume, with one honest, confident line explaining the career pause",
        "Set up job alerts for those titles",
        "Book a free appointment with an employment counsellor near her",
        "One networking conversation a week (a former colleague, a community group, a professional association)",
        "A weekly application target that fits the hours she has (for example 3 a week)",
        "Practise answers to common interview questions, including about the career pause",
        "Follow up on every application after one week",
    ],
    "Feeling more confident": [
        "Write down 3 strengths and skills she used during her time away (organising, budgeting, caring, advocating)",
        "Prepare and say out loud a 60-second introduction about who she is and what she wants",
        "One low-pressure conversation in her field each week",
        "Join a free workshop or group (Employment Ontario or a community program)",
        "Keep a short weekly 'wins' note, however small",
        "Re-connect with 2 people from her past work",
    ],
    "Building skills": [
        "Compare 3 job postings for her target role and list the skills she's missing",
        "Look at free or funded training options and check whether she's eligible",
        "Enrol in one short course or program",
        "Block regular study hours in her week",
        "Add the new skill to her resume as soon as she starts",
    ],
    "Knowing my rights and benefits": [
        "Read the official page that covers her situation and note the key dates",
        "Make a short checklist of what to confirm (leave end date, return to the same or similar job, benefits)",
        "Call the right official line with her questions written down",
        "Keep copies of letters and dates in one folder",
    ],
    "Not sure yet": [
        "Look at job trends for jobs that interest her",
        "Talk to a free career counsellor about options",
        "Try 2 possible directions in small ways (an information session, a short course, a conversation)",
        "Pick one direction by day 60",
    ],
}

SITUATION_STEPS = {
    "parental": [
        "Arrange childcare to start before her first day back, and check the lower fees under the child care agreement",
        "Set up the routine for her first weeks back (drop-off, pick-up, a backup if her child is sick)",
    ],
    "newcomer": [
        "If her profession is regulated, contact the licensing body for her profession about the steps for internationally trained people",
        "Get help with credential recognition (Global Experience Ontario for non-health professions)",
        "Find free newcomer employment services near her",
        "Build Canadian experience: volunteering, bridge training, mentoring or a related job",
    ],
    "caregiving": [
        "Turn the caregiving years into skills on her resume (scheduling, advocacy, budgeting, coordination)",
        "Look for flexible or part-time roles if she still has caring duties",
        "If she's still caring, check family caregiver leave and EI caregiving benefits",
    ],
}


# Parental leave: the plan's timeline depends on when she goes back (Tiny,
# Nov 21: she may not have 90 days before she returns).
RETURN_TIMELINES = {
    "Within a month": (
        "She goes back to work within a month. Days 1-30 is 'before your first day': only what must be ready "
        "by then. Days 31-60 and 61-90 are her first two months back: settling in, checking in, then her own goals. "
        "No long research or courses before she returns."
    ),
    "1 to 3 months": (
        "She goes back in 1 to 3 months, so her return falls inside this plan. Put what must be ready before her "
        "first day in Days 1-30, and fit her goals around the return date."
    ),
    "More than 3 months": (
        "She has more than 3 months before she goes back, so this whole plan happens while she's still on leave. "
        "Keep the pace gentle and build towards the return: skills, confidence and contacts first, "
        "return arrangements in Days 61-90."
    ),
    "Not decided yet": (
        "She hasn't decided when to go back. Make choosing a return date one of the first steps, then plan around it."
    ),
}
BY_EMPLOYER = {
    "Same employer": "Confirm her return date and schedule with her manager or HR, in writing",
    "Something new": "Start looking early enough that a new job can line up with the end of her leave",
    "Not sure yet": "Decide whether to go back to her employer or look for something new, and by when",
}
PARENTAL_NOTE = (
    "She has probably read about her leave already. Don't open the plan with leave rules: include a right or "
    "benefit only where a step needs it, at the point she needs it."
)


def _choice(profile: dict, key: str) -> str:
    choices = profile.get(key, {}).get("choices", [])
    return choices[0] if choices else ""


def situation_steps(profile: dict) -> list[str]:
    """The steps her situation needs, adjusted to her answers."""
    sit = situation(profile) or ""
    steps = list(SITUATION_STEPS.get(sit, []))
    if sit == "parental":
        employer = BY_EMPLOYER.get(_choice(profile, "same_employer"))
        if employer:
            steps.insert(0, employer)
        if _choice(profile, "ei_benefits") == "Yes":
            steps.append("Check what happens to her EI benefits when she goes back")
    return steps


def timeline_for(profile: dict) -> str:
    """How her 90 days line up with her return, if she's on parental leave."""
    if situation(profile) != "parental":
        return ""
    return " ".join(x for x in (RETURN_TIMELINES.get(_choice(profile, "return_when"), ""), PARENTAL_NOTE) if x)


def tracks_for(profile: dict) -> list[str]:
    """Her goals that have a track, in her order, at most MAX_TRACKS."""
    goals = [g for g in profile.get("goals", {}).get("choices", []) if g in GOAL_TRACKS]
    return (goals or ["Finding a job"])[:MAX_TRACKS]


def tracks_block(profile: dict) -> str:
    """The building blocks for her plan, as text for Claude."""
    parts = []
    for goal in tracks_for(profile):
        parts.append(f"Track: {goal}\n" + "\n".join(f"- {b}" for b in GOAL_TRACKS[goal]))
    steps = situation_steps(profile)
    if steps:
        parts.append("Her situation also needs:\n" + "\n".join(f"- {s}" for s in steps))
    timeline = timeline_for(profile)
    if timeline:
        parts.insert(0, f"Her timeline: {timeline}")
    return "<plan_building_blocks>\n" + "\n\n".join(parts) + "\n</plan_building_blocks>"
