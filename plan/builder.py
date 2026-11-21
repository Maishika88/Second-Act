"""The 90-day plan: built from her intake answers and our official sources.

Same RAG pattern as the chat (rag/answer.py), applied to a whole plan:

1. plan_queries(): turn her answers into a few searches in official words,
   one for her situation, one per challenge and goal she picked.
2. gather_passages(): run those searches and keep the best passages
   (no duplicates, at most MAX_PASSAGES), numbered [1], [2], ...
3. build_plan(): Claude writes the plan from those passages only, as
   STRUCTURED DATA (PLAN_SCHEMA): three stages, each with a few steps, and each
   step lists the passage numbers it relies on, or an official service.
4. check_plan(): code, not AI, checks every step. A step that cites a passage
   we didn't give, or a service that isn't on our official list
   (rag/referrals.py), is dropped. So the plan can't quietly point her to a
   made-up program.

Why structured data instead of free text: the app can lay every plan out the
same way, check every citation in code (step 4), and offer a download later.
"""

from __future__ import annotations

import json

from intake.flow import situation
from rag.answer import sources_block
from rag.referrals import REFERRALS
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
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "action": {"type": "string"},
                                "why": {"type": "string"},
                                "sources": {"type": "array", "items": {"type": "integer"}},
                                "service": {"type": "string"},
                            },
                            "required": ["action", "why", "sources", "service"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["days", "focus", "steps"],
                "additionalProperties": False,
            },
        },
        "check_in": {"type": "string"},
    },
    "required": ["intro", "stages", "check_in"],
    "additionalProperties": False,
}

PLAN_INSTRUCTIONS = """Make her a personal 90-day plan for getting back to work.

- Three stages, in order: "Days 1-30" (get ready), "Days 31-60" (build and apply), "Days 61-90" (act and follow up). Each stage has a short focus line and 3 or 4 steps.
- Base it on what she told us in the intake: her situation, goals, challenges, field and experience. Address what she said is hard for her.
- Each step is one concrete action she can take this month, written to her ("Update your resume..."), plus one short line on why it helps.
- "sources": the numbers of the passages in <sources> that the step relies on. Any step that names a program, right, benefit, amount, rule or eligibility MUST list the passages that say so, and must say only what they say.
- "service": if a step sends her to a service, use the exact name of one service from the official list in your instructions, otherwise "". Never name any other organization, website or phone number.
- Practical steps (resume, networking, practising interviews, building confidence) need no sources: use [] and "".
- "intro": one or two warm sentences to her, by first name if we have it. "check_in": one short question about what she'd like to adjust.
- Don't promise outcomes. Don't give legal, financial or immigration advice."""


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


def plan_request(passages: list[Passage], changes: list[str]) -> str:
    """What we send Claude, after the system prompt (which already has her intake answers)."""
    text = f"{sources_block(passages)}\n\n{PLAN_INSTRUCTIONS}"
    if changes:
        text += "\n\nSince her last plan, she told us this changed. Adjust the plan to fit:\n"
        text += "\n".join(f"- {c}" for c in changes)
    return text


def build_plan(client, system: str, passages: list[Passage], changes: list[str], settings: dict):
    """Ask Claude for the plan. Returns (plan dict or None, response, error). Never raises."""
    response = None
    try:
        response = client.messages.create(
            model=settings["model"],
            max_tokens=settings["max_tokens"],
            system=system,
            messages=[{"role": "user", "content": plan_request(passages, changes)}],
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


def check_plan(plan: dict, passages: list[Passage]) -> tuple[dict, int]:
    """Drop any step that cites a passage we didn't give or an unofficial service.

    Returns (checked plan, number of steps dropped). Stages are put in order
    and an empty stage is removed.
    """
    official = {r.name for r in REFERRALS}
    dropped = 0
    stages = []
    for stage in sorted(plan.get("stages", []), key=lambda s: STAGES.index(s["days"]) if s.get("days") in STAGES else 9):
        steps = []
        for step in stage.get("steps", []):
            cited = step.get("sources", [])
            service = step.get("service", "")
            if any(not (1 <= n <= len(passages)) for n in cited) or (service and service not in official):
                dropped += 1
                continue
            steps.append({**step, "sources": sorted(set(cited))})
        if steps:
            stages.append({**stage, "steps": steps})
    return {**plan, "stages": stages}, dropped


def cited_in_plan(plan: dict) -> list[int]:
    """Every passage number the checked plan uses, in order."""
    return sorted({n for stage in plan["stages"] for step in stage["steps"] for n in step["sources"]})
