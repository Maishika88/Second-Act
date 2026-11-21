"""Official services to refer her to when our sources don't cover her question.

This is the ONE list of referrals in the app. The services themselves live in
resources/resources.csv (rows of kind "service"), next to every other vetted
resource; this file reads them from there. It is used in two places:
- prompts: Claude's instructions list these services, and Claude may refer her
  only to them (see referral_lines()).
- the app: when no source passage is found (for example, an off-topic
  question), the app itself shows a "Where to get reliable help" box with
  these services. That box is fixed text from this file, not written by AI,
  so the links and phone numbers can't be made up or misspelled.

Rules for adding a service:
- Government of Ontario, Government of Canada, or a publicly funded service.
- Phone numbers from the research doc (checked against the official page).
- Links only on the official domains in OFFICIAL_DOMAINS (a test checks this).
- Click the link and call-check the number before adding it.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

# Government and publicly funded sites we allow links to.
OFFICIAL_DOMAINS = ("ontario.ca", "gov.on.ca", "canada.ca", "jobbank.gc.ca", "hrlsc.on.ca", "211ontario.ca")


@dataclass(frozen=True)
class Referral:
    topic: str
    name: str
    phone: str
    url: str


RESOURCES_CSV = Path(__file__).resolve().parent.parent / "resources" / "resources.csv"


def _load_services() -> list[Referral]:
    """The official phone-line services: rows of kind "service" in resources/resources.csv."""
    with RESOURCES_CSV.open(encoding="utf-8", newline="") as f:
        return [Referral(r["for_what"], r["name"], r["phone"], r["url"])
                for r in csv.DictReader(f) if r["kind"] == "service"]


REFERRALS = _load_services()


def is_official(url: str) -> bool:
    host = urlparse(url).hostname or ""
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)


def referral_lines() -> str:
    """The list as text for Claude's instructions."""
    lines = []
    for r in REFERRALS:
        phone = f", {r.phone}" if r.phone else ""
        lines.append(f"- {r.topic}: {r.name}{phone} ({r.url})")
    return "\n".join(lines)


def referral_markdown() -> str:
    """The list as Markdown for the app's 'Where to get reliable help' box."""
    lines = []
    for r in REFERRALS:
        phone = f" · {r.phone}" if r.phone else ""
        lines.append(f"- **{r.topic}:** [{r.name}]({r.url}){phone}")
    return "\n".join(lines)
