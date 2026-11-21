"""Cited answers: the "augmented generation" half of RAG.

rag/search.py finds passages. This file turns them into what Claude sees and
what she sees:

1. search_query(): what to search for. Usually her latest question; a short
   follow-up ("what about EI?") also gets her previous question, so the
   search knows the topic.
2. sources_block(): the passages, numbered [1], [2], ..., with title, section,
   page date and link, wrapped in <sources> tags.
3. messages_for_claude(): the chat so far, with the sources added to her
   latest message only. The saved chat keeps her plain words, so old sources
   don't pile up and the next search starts fresh.
4. cited_sources(): which numbers Claude actually used in its reply, so the
   app shows only those under the answer.

The rules for HOW Claude uses the sources (cite every fact, say "not covered"
when they don't answer the question) are in prompts/system.md.

Everything here is plain Python with no API calls, so it is fully tested in
tests/test_answer.py without a key.
"""

from __future__ import annotations

import re

from rag.search import Passage

# A follow-up this short probably leans on the previous question for its topic.
FOLLOW_UP_WORDS = 6


def search_query(question: str, earlier_questions: list[str]) -> str:
    """Her question, plus her previous one when this one is a short follow-up."""
    if earlier_questions and len(question.split()) <= FOLLOW_UP_WORDS:
        return f"{earlier_questions[-1]} {question}"
    return question


def sources_block(passages: list[Passage]) -> str:
    """The passages Claude may use, numbered so it can cite them as [1], [2]."""
    if not passages:
        return "<sources>\nNo passage in our official sources matched this question.\n</sources>"
    parts = []
    for i, p in enumerate(passages, 1):
        updated = p.page_updated if p.page_updated != "not shown" else "date not shown"
        parts.append(
            f"[{i}] {p.title} > {p.heading}\n"
            f"Page updated: {updated}. Link: {p.url}\n"
            f"{p.text}"
        )
    return "<sources>\n" + "\n\n".join(parts) + "\n</sources>"


def messages_for_claude(messages: list[dict], passages: list[Passage]) -> list[dict]:
    """The chat for Claude: plain text throughout, sources added to the last question."""
    plain = [{"role": m["role"], "content": m["content"]} for m in messages]
    last = plain[-1]
    last["content"] = f"{sources_block(passages)}\n\nHer question: {last['content']}"
    return plain


def cited_sources(reply: str, passages: list[Passage]) -> list[tuple[int, Passage]]:
    """The passages whose number appears in the reply as [n], in number order."""
    used = {int(n) for n in re.findall(r"\[(\d+)\]", reply)}
    return [(i, p) for i, p in enumerate(passages, 1) if i in used]
