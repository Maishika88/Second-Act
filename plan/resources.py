"""The vetted resource list (resources/resources.csv) and how a plan uses it.

Safety rule: a link is in the list only if an official government page
vouches for it. Each row says which page ("vouched_by") and when it was
checked. For example, every regulator comes from ontario.ca's list of
regulated professions, and every community program from ontario.ca's
Women's Economic Security Program page.

Claude never writes a link or phone number into the plan. It picks a resource
by its id, and the app shows that row's name, link and phone number. A step
that names an id we didn't offer is dropped (plan/builder.py, check_plan).

Kinds of resource:
- service:   official phone lines (also the chat's referral list)
- finder:    government search tools that list services near her, by city
- tool:      free government tools (resume builder, job alerts, language test)
- program:   government programs (training funding, OSAP, adult learning)
- source:    our 18 cited official pages
- regulator: the licensing body for a regulated profession or trade
- community: community organizations running government-funded programs
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from intake.flow import situation

CSV_PATH = Path(__file__).resolve().parent.parent / "resources" / "resources.csv"

# Which resource tags each of her goals calls for.
GOAL_TAGS = {
    "Finding a job": {"job", "community"},
    "Feeling more confident": {"confidence", "job"},
    "Building skills": {"skills", "language"},
    "Knowing my rights and benefits": {"rights"},
    "Not sure yet": {"job", "skills"},
}
# ...and each challenge.
CHALLENGE_TAGS = {
    "Credential recognition": {"credentials"},
    "Language": {"language"},
    "Cost of training": {"skills"},
    "Canadian experience": {"job", "community"},
    "Confidence": {"confidence"},
    "Childcare": {"rights"},
    "Caring duties": {"rights", "community"},
    "Hours I can work": {"job"},
}
MAX_OFFERED = 30  # resources offered to Claude for one plan


@dataclass(frozen=True)
class Resource:
    id: str
    kind: str
    name: str
    for_what: str
    url: str
    phone: str
    situations: str
    tags: str
    keywords: str
    vouched_by: str
    checked: str

    def tag_set(self) -> set[str]:
        return {t for t in self.tags.split(";") if t}

    def fits_situation(self, sit: str) -> bool:
        return self.situations in ("all", "") or sit in self.situations.split(";")


@lru_cache(maxsize=1)
def load_resources(path: Path = CSV_PATH) -> dict[str, Resource]:
    with path.open(encoding="utf-8", newline="") as f:
        return {r["id"]: Resource(**r) for r in csv.DictReader(f)}


def _stems(text: str) -> set[str]:
    """First 5 letters of each longer word, so 'nurse' matches 'nursing'."""
    return {w[:5] for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 4}


def matching_regulators(field: str) -> list[Resource]:
    """Regulators whose profession shares a word with her field ('Civil engineering' -> PEO)."""
    wanted = _stems(field)
    found = []
    for r in load_resources().values():
        if r.kind == "regulator" and wanted & _stems(r.keywords):
            found.append(r)
    return found


def resources_for(profile: dict) -> list[Resource]:
    """The resources to offer Claude for her plan, most relevant first."""
    sit = situation(profile) or "other"
    goals = profile.get("goals", {}).get("choices", [])
    challenges = profile.get("challenges", {}).get("choices", [])
    tags = set().union(*(GOAL_TAGS.get(g, set()) for g in goals), *(CHALLENGE_TAGS.get(c, set()) for c in challenges))
    tags |= {"job"}  # everyone is getting back to work

    everything = [r for r in load_resources().values() if r.fits_situation(sit)]
    picked: list[Resource] = []

    def take(rs):
        for r in rs:
            if r not in picked:
                picked.append(r)

    # 1. Her regulator, if her field is regulated (or she isn't sure).
    field = profile.get("field", {}).get("text", "")
    regulated = profile.get("regulated", {}).get("choices", [])
    if field and (not regulated or regulated[0] in ("Yes", "Not sure")):
        take(matching_regulators(field))
    # 2. Official services, finders, tools and programs that match her goals.
    take(r for r in everything if r.kind in ("service", "finder", "tool", "program") and r.tag_set() & tags)
    # 3. Our source pages for her situation.
    take(r for r in everything if r.kind == "source" and r.situations not in ("all", ""))
    # 4. Community training programs for women, if she wants skills or a job.
    if tags & {"skills", "job"}:
        take(r for r in everything if r.kind == "community" and ("general" in r.tags or _stems(field) & _stems(r.name)))
    # 5. The always-useful ones, last.
    take(load_resources()[i] for i in ("employment-ontario-line", "211-ontario"))
    return picked[:MAX_OFFERED]


def resources_block(resources: list[Resource]) -> str:
    """The offered resources as text for Claude: id, name, what it's for."""
    lines = [f"- {r.id}: {r.name}. {r.for_what}." for r in resources]
    return "<resources>\n" + "\n".join(lines) + "\n</resources>"
