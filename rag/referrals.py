"""Official services to refer her to when our sources don't cover her question.

This is the ONE list of referrals in the app. It is used in two places:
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

from dataclasses import dataclass
from urllib.parse import urlparse

# Government and publicly funded sites we allow links to.
OFFICIAL_DOMAINS = ("ontario.ca", "canada.ca", "hrlsc.on.ca", "211ontario.ca")


@dataclass(frozen=True)
class Referral:
    topic: str
    name: str
    phone: str
    url: str


REFERRALS = [
    Referral("Leaves, pay and rights at work", "Ontario Employment Standards Information Centre",
             "1-800-531-5551", "https://www.ontario.ca/document/your-guide-employment-standards-act-0"),
    Referral("Employment Insurance (EI) benefits", "Service Canada",
             "1-800-206-7218", "https://www.canada.ca/en/services/benefits/ei.html"),
    Referral("Job search help, training and career services", "Employment Ontario",
             "1-800-387-5656", "https://www.ontario.ca/page/employment-ontario"),
    Referral("Discrimination at work, including family status", "Human Rights Legal Support Centre",
             "1-866-625-5179", "https://www.hrlsc.on.ca"),
    Referral("Immigration, citizenship and sponsorship", "Immigration, Refugees and Citizenship Canada (IRCC)",
             "", "https://www.canada.ca/en/immigration-refugees-citizenship.html"),
    Referral("Anything else, including local community services", "211 Ontario",
             "dial 2-1-1", "https://211ontario.ca"),
]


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
