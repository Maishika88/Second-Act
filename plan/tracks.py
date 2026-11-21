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
        "Plan the return conversation with her employer: confirm her return date and her right to the same or a comparable job",
        "Arrange childcare early and check the lower fees under the child care agreement",
        "Check what happens to her EI benefits when she returns",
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


def tracks_for(profile: dict) -> list[str]:
    """Her goals that have a track, in her order, at most MAX_TRACKS."""
    goals = [g for g in profile.get("goals", {}).get("choices", []) if g in GOAL_TRACKS]
    return (goals or ["Finding a job"])[:MAX_TRACKS]


def tracks_block(profile: dict) -> str:
    """The building blocks for her plan, as text for Claude."""
    parts = []
    for goal in tracks_for(profile):
        parts.append(f"Track: {goal}\n" + "\n".join(f"- {b}" for b in GOAL_TRACKS[goal]))
    steps = SITUATION_STEPS.get(situation(profile) or "", [])
    if steps:
        parts.append("Her situation also needs:\n" + "\n".join(f"- {s}" for s in steps))
    return "<plan_building_blocks>\n" + "\n\n".join(parts) + "\n</plan_building_blocks>"
