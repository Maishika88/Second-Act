"""Query rewriting: turn her words into the words the official pages use.

Why: our search (rag/search.py) matches exact words. She types "mat leave",
makes typos, or asks a short follow-up ("what about EI?"); the official pages
say "pregnancy leave" and "parental leave". On Tiny's 10 unseen questions the
search found the answer only 6 times, and every miss was this word-mismatch
problem.

How, in three steps:
1. rewrite_query(): a small, fast Claude model (Haiku) rewrites her question as
   a short search phrase: spelling fixed, abbreviations spelled out, official
   words added. It must not answer, add topics, or go past about 15 words.
2. fused_search(): we search with BOTH her own words and the rewrite, then
   combine the two result lists by rank ("Reciprocal Rank Fusion", below).
3. If the rewrite fails for any reason, we search her own words only, exactly
   as before. She never sees an error from this step.

Reciprocal Rank Fusion (RRF), in plain words: the two searches give scores on
different scales (a longer rewrite scores higher), so we can't compare scores.
Instead each passage gets points from its POSITION in each list: 1 / (60 + rank).
1st place = 1/61, 2nd = 1/62, and so on. Points from both lists are added up.
A passage near the top of both lists wins; one found by only one search can
still get in, but can't push aside a strong match to her own words. The 60 is
the standard value from the original RRF paper; it keeps any single list from
dominating.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from rag.search import Passage, SourceIndex

RRF_K = 60  # standard constant for Reciprocal Rank Fusion
CANDIDATES = 10  # how many results to take from each search before combining
MAX_WORDS = 25  # a rewrite longer than this is cut (the prompt asks for ~15)

OFF_TOPIC = "NONE"  # what the rewrite returns for a question none of our sources are about

# Refusal sentences Haiku sometimes writes instead of NONE ("I can't rewrite this...").
# Searching such a sentence finds loose matches, so it counts as off-topic too.
REFUSAL = re.compile(r"^(none\b|i can.?t|i cannot|i'm unable|i am unable|sorry)", re.IGNORECASE)

SOURCES_CSV = Path(__file__).resolve().parent.parent / "sources" / "sources.csv"


def source_topics(path: Path = SOURCES_CSV) -> str:
    """The titles of our official sources, one per line. Built from sources.csv,
    so adding a source automatically widens what counts as on-topic."""
    with path.open(encoding="utf-8", newline="") as f:
        return "\n".join(f"- {row['title']}" for row in csv.DictReader(f))


REWRITE_PROMPT = """You rewrite a woman's question as a short search phrase. The phrase is used for keyword search over these official Ontario and Government of Canada pages:
{topics}

Rules:
- Fix spelling mistakes.
- Spell out abbreviations and casual words (for example "mat leave" means pregnancy leave and parental leave).
- Add the official words those pages would use for her topic.
- If her question is a short follow-up, use her earlier questions to fill in the topic.
- Keep her meaning. Do not add a new topic. Do not answer the question.
- Questions about work, job search, careers, skills, confidence, training, leaves, benefits, childcare or working in Canada are on-topic, even if no page above matches exactly.
- If her question has nothing to do with any of those, reply with exactly NONE.
- Otherwise reply with the search phrase only, on one line, at most 15 words."""


@lru_cache(maxsize=1)
def rewrite_prompt() -> str:
    return REWRITE_PROMPT.format(topics=source_topics())


def rewrite_query(client, question: str, earlier_questions: list[str], model: str, max_tokens: int):
    """Ask Claude for a search phrase. Returns (phrase or None, response, error).

    The phrase is OFF_TOPIC ("NONE") when the question is not about anything
    our sources cover. The app then searches nothing, and shows the official
    referral list instead (see rag/referrals.py and app.py).

    The response and error are returned so the app can log tokens and cost, the
    same way as every other Claude call. Never raises: on any problem the phrase
    is None and the app searches her own words only.
    """
    earlier = "\n".join(f"- {q}" for q in earlier_questions[-2:])
    content = f"Earlier questions:\n{earlier}\n\nQuestion: {question}" if earlier else f"Question: {question}"
    try:
        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=rewrite_prompt(),
            messages=[{"role": "user", "content": content}],
            # Low effort: this is a small, simple task, so keep it fast and cheap.
            extra_body={"output_config": {"effort": "low"}},
        )
    except Exception as err:  # any failure (network, key, bad reply): fall back to her words
        return None, None, err
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        return None, response, None
    if REFUSAL.match(text):
        return OFF_TOPIC, response, None
    # Haiku sometimes adds chatter first ("Likely about X. Search phrase: ..."):
    # keep only what comes after the last "phrase:" label, if there is one.
    match = re.search(r"phrase:\s*(.+)", text, re.IGNORECASE | re.DOTALL)
    if match:
        text = match.group(1).strip()
    lines = [ln for ln in text.splitlines() if ln.strip()]
    phrase = " ".join(lines[0].split()[:MAX_WORDS]) if lines else ""
    return (phrase or None), response, None


def fused_search(index: SourceIndex, question: str, rewrite: str | None, k: int) -> list[tuple[Passage, str]]:
    """Search her words and the rewrite, combine by rank. Returns (passage, found_by).

    found_by is "her words", "rewrite" or "both", for the event log and the
    developer dashboard, so we can see how often the rewrite actually helped.
    """
    lists = {"her words": index.search(question, k=CANDIDATES)}
    if rewrite and rewrite != OFF_TOPIC and rewrite.strip().lower() != question.strip().lower():
        lists["rewrite"] = index.search(rewrite, k=CANDIDATES)

    points: dict[tuple[str, str, str], float] = {}
    found: dict[tuple[str, str, str], set[str]] = {}
    best: dict[tuple[str, str, str], Passage] = {}
    for name, results in lists.items():
        for rank, p in enumerate(results, 1):
            key = (p.source_id, p.heading, p.text)
            points[key] = points.get(key, 0.0) + 1.0 / (RRF_K + rank)
            found.setdefault(key, set()).add(name)
            if key not in best or p.score > best[key].score:
                best[key] = p

    ranked = sorted(points, key=lambda key: points[key], reverse=True)[:k]
    return [(best[key], "both" if len(found[key]) == 2 else next(iter(found[key]))) for key in ranked]
