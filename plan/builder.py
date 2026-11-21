"""The 90-day plan: built from her intake answers and our official sources.

Same RAG pattern as the chat (rag/answer.py), applied to a whole plan:

1. plan_queries(): turn her answers into a few searches in official words,
   one for her situation, one per challenge and goal she picked.
2. gather_passages(): run those searches and keep the best passages
   (no duplicates, at most MAX_PASSAGES), numbered [1], [2], ...
3. build_plan(): Claude writes the plan as STRUCTURED DATA (PLAN_SCHEMA):
   three stages of small steps. It gets three things to build from:
   - the passages, which it must cite for any program, right or benefit;
   - the vetted resources for her (plan/resources.py), picked by id;
   - the building blocks for her goals and situation (plan/tracks.py).
   Each step has a first small task, the time it takes, a "done when"
   finish line, and usually one resource (link and phone added by the app).
4. check_plan(): code, not AI, checks every step. A step that cites a passage
   we didn't give, or a resource we didn't offer, is dropped. So the plan
   can't quietly point her to a made-up program or website.

Why structured data instead of free text: the app can lay every plan out the
same way, check every citation in code (step 4), and offer a download later.
"""

from __future__ import annotations

import json

from intake.flow import situation
from plan.resources import Resource, resources_block
from plan.tracks import tracks_block
from rag.answer import sources_block
from rag.search import Passage, SourceIndex

MAX_PASSAGES = 10  # passages Claude may use for the plan
PER_QUERY = 2  # best passages kept from each search
PER_SOURCE = 2  # most passages from any one page

STAGES = ["Days 1-30", "Days 31-60", "Days 61-90"]

# Searches in official words. Kept here, as data, so they're easy to read and change.
SITUATION_QUERIES = {
    "parental": "return to work after pregnancy leave parental leave same job reinstatement",
    "newcomer": "newcomer find a job in Canada credential recognition work in your profession",
    "caregiving": "family caregiver leave return to work training programs",
    "other": "Employment Ontario job search help training",
}
CHALLENGE_QUERIES = {
    "Childcare": "child care fees reduced",
    "Caring duties": "family caregiver leave caregiving benefits",
    "Hours I can work": "Employment Ontario job search help flexible",
    "Cost of training": "free training funding Better Jobs Ontario financial support",
    "Language": "newcomer language skills job search",
    "Canadian experience": "Canadian experience requirement job postings",
    "Credential recognition": "credential recognition regulated profession bridge training",
    "Confidence": "Employment Ontario job search help resume interview",
}
GOAL_QUERIES = {
    "Finding a job": "how to apply for a job resume cover letter",
    "Building skills": "short courses micro-credentials training skills",
    "Knowing my rights and benefits": "employment standards rights leave benefits",
}
EXTRA_BY_SITUATION = {  # rights and benefits that matter most per situation
    "parental": "EI maternity parental benefits",
    "newcomer": "Job Bank newcomers",
    "caregiving": "EI caregiving benefits",
}

STEP_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string"},
        "why": {"type": "string"},
        "first_task": {"type": "string"},
        "time": {"type": "string"},
        "done_when": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "integer"}},
        "resource": {"type": "string"},
    },
    "required": ["action", "why", "first_task", "time", "done_when", "sources", "resource"],
    "additionalProperties": False,
}

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "intro": {"type": "string"},
        "stages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "days": {"type": "string", "enum": STAGES},
                    "focus": {"type": "string"},
                    "steps": {"type": "array", "items": STEP_SCHEMA},
                    "milestone": {"type": "string"},
                },
                "required": ["days", "focus", "steps", "milestone"],
                "additionalProperties": False,
            },
        },
        "check_in": {"type": "string"},
    },
    "required": ["intro", "stages", "check_in"],
    "additionalProperties": False,
}

PLAN_INSTRUCTIONS = """Make her a personal, detailed 90-day plan for getting back to work. It should feel doable and give her real hope: small, concrete steps, not general advice.

Shape:
- Three stages, in order: "Days 1-30" (get ready), "Days 31-60" (build and apply), "Days 61-90" (act and follow up). Each stage has a short "focus" line, 4 or 5 steps, and a "milestone": one sentence starting "By day 30, you'll have..." (or 60, 90) naming what she will have done.
- Build the steps from <plan_building_blocks>: cover every track and the situation steps across the three stages. Make each one specific to her: her field, her experience, her city, her challenges.

Each step:
- "action": the step, written to her, specific ("Ask 2 former colleagues in marketing for a 20-minute call"), never vague ("Network more").
- "why": one short line on how it helps her.
- "first_task": the very first small thing she can do today or this week, in under 30 minutes, for example "Go to the Employment Ontario appointment page and book a counsellor near Hamilton".
- "time": a realistic estimate for the first task, like "15 min" or "30 min".
- "done_when": a clear finish line she can tick off, like "You have an appointment date".
- "resource": the id of ONE resource from <resources> that helps with this step, or "" if none fits. Use resources often: most steps should have one. Never invent an id, and never write a link, website or phone number yourself; the app adds them from the resource.
- "sources": the numbers of the passages in <sources> the step relies on. Any step that names a program, right, benefit, amount, rule or eligibility MUST list the passages that say so, and say only what they say. Use [] for practical steps.

Also:
- "intro": two warm sentences to her, by first name if we have it, acknowledging her situation and what this plan focuses on.
- "check_in": one short question, to her, about the whole 90-day plan: whether the three stages and the pace over the next three months feel right, or which part she'd like to change. Never ask about "this week" or "your week": this is a three-month plan.
- Don't promise outcomes. Don't give legal, financial or immigration advice. Community programs in <resources> marked as being for women with low incomes: say "if you're eligible"."""


def _choices(profile: dict, key: str) -> list[str]:
    return profile.get(key, {}).get("choices", [])


def plan_queries(profile: dict) -> list[str]:
    """The searches to run for her plan, most important first."""
    sit = situation(profile) or "other"
    queries = [SITUATION_QUERIES.get(sit, SITUATION_QUERIES["other"])]
    if sit in EXTRA_BY_SITUATION:
        queries.append(EXTRA_BY_SITUATION[sit])
    queries += [CHALLENGE_QUERIES[c] for c in _choices(profile, "challenges") if c in CHALLENGE_QUERIES]
    queries += [GOAL_QUERIES[g] for g in _choices(profile, "goals") if g in GOAL_QUERIES]
    field = profile.get("field", {}).get("text", "")
    if field and "Yes" in _choices(profile, "regulated"):
        queries.append(f"{field} regulated profession licence")
    return list(dict.fromkeys(queries))  # drop repeats, keep order


def gather_passages(index: SourceIndex, profile: dict) -> list[Passage]:
    """Best passages across all her searches, at most MAX_PASSAGES.

    No duplicates, and at most PER_SOURCE passages from one page, so the plan
    draws on several programs instead of quoting one page many times.
    """
    seen, per_source, passages = set(), {}, []
    for query in plan_queries(profile):
        taken = 0
        for p in index.search(query, k=6):
            key = (p.source_id, p.heading, p.text)
            if key in seen or per_source.get(p.source_id, 0) >= PER_SOURCE:
                continue
            seen.add(key)
            per_source[p.source_id] = per_source.get(p.source_id, 0) + 1
            passages.append(p)
            taken += 1
            if taken == PER_QUERY:
                break
    return passages[:MAX_PASSAGES]


def plan_request(profile: dict, passages: list[Passage], resources: list[Resource], changes: list[str]) -> str:
    """What we send Claude, after the system prompt (which already has her intake answers)."""
    text = "\n\n".join([sources_block(passages), resources_block(resources), tracks_block(profile), PLAN_INSTRUCTIONS])
    if changes:
        text += "\n\nSince her last plan, she told us this changed. Adjust the plan to fit:\n"
        text += "\n".join(f"- {c}" for c in changes)
    return text


def build_plan(client, system: str, profile: dict, passages: list[Passage], resources: list[Resource],
               changes: list[str], settings: dict):
    """Ask Claude for the plan. Returns (plan dict or None, response, error). Never raises."""
    response = None
    try:
        response = client.messages.create(
            model=settings["model"],
            max_tokens=settings["max_tokens"],
            system=system,
            messages=[{"role": "user", "content": plan_request(profile, passages, resources, changes)}],
            # Structured output: Claude must reply with JSON matching PLAN_SCHEMA.
            extra_body={"output_config": {
                "format": {"type": "json_schema", "schema": PLAN_SCHEMA},
                "effort": settings.get("effort", "medium"),
            }},
        )
        text = next(b.text for b in response.content if b.type == "text")
        return json.loads(text), response, None
    except Exception as err:  # network, bad JSON, anything: the app shows a friendly message
        return None, response, err


def check_plan(plan: dict, passages: list[Passage], resources: list[Resource]) -> tuple[dict, int]:
    """Drop any step that cites a passage we didn't give or a resource we didn't offer.

    Returns (checked plan, number of steps dropped). Stages are put in order
    and an empty stage is removed. This is code, not AI: it can't be talked
    out of the rule.
    """
    offered = {r.id for r in resources}
    dropped = 0
    stages = []
    order = {d: i for i, d in enumerate(STAGES)}
    for stage in sorted(plan.get("stages", []), key=lambda s: order.get(s.get("days"), 9)):
        steps = []
        for step in stage.get("steps", []):
            cited = step.get("sources", [])
            resource = step.get("resource", "")
            if any(not (1 <= n <= len(passages)) for n in cited) or (resource and resource not in offered):
                dropped += 1
                continue
            steps.append({**step, "sources": sorted(set(cited))})
        if steps:
            stages.append({**stage, "steps": steps})
    return {**plan, "stages": stages}, dropped


def cited_in_plan(plan: dict) -> list[int]:
    """Every passage number the checked plan uses, in order."""
    return sorted({n for stage in plan["stages"] for step in stage["steps"] for n in step["sources"]})
