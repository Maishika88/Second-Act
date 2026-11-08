"""Find the passages from our official sources that best answer a question.

This is the "retrieve" step of RAG (retrieval-augmented generation):
1. Load every saved source in sources/text/.
2. Split each one into short passages, keeping the section heading.
3. Rank passages against the question with BM25, a keyword-matching score.
4. Return the best few, each with its source title, link and dates for citing.

Try it from the project folder:

    python -m rag.search "How long is parental leave in Ontario?"

Why keyword search (BM25) first: it needs no extra service or API key, it is
fast, and you can see exactly why a passage matched (it shares words with the
question). If our saved test questions show it missing answers, we can add
meaning-based search (embeddings) later.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

from rag.glossary import GLOSSARY

ROOT = Path(__file__).resolve().parent.parent
TEXT_DIR = ROOT / "sources" / "text"

PASSAGE_WORDS = 150  # aim for passages of about this many words
# Below this score, search returns nothing and the app says "not covered".
# Measured on tests/questions.csv: real answers scored 6.8 and up, unrelated
# questions 3.6 to 11.5. 5.0 drops clearly unrelated questions without hiding
# real answers. It is only a first filter: Claude's instructions are the main
# guard against answering from passages that don't fit.
MIN_SCORE = 5.0

# Sections that are page furniture, not content.
SKIP_HEADINGS = ("Page details",)

# Very common words that say nothing about the topic.
STOPWORDS = set(
    """a an and are as at be been but by can do does for from has have how i if in is it
    its me my of on or our she so than that the their them there they this to was we
    what when where which who why will with you your""".split()
)


@dataclass
class Passage:
    source_id: str
    title: str
    url: str
    page_updated: str
    retrieved: str
    heading: str
    text: str
    score: float = 0.0

    def citation(self) -> str:
        """A short citation line to show under an answer."""
        updated = f"page updated {self.page_updated}, " if self.page_updated != "not shown" else ""
        return f"{self.title} ({updated}retrieved {self.retrieved}): {self.url}"


def tokenize(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in STOPWORDS]


def expand_query(question: str) -> list[str]:
    """Her words plus the official words for them, from rag/glossary.py."""
    words = tokenize(question)
    extra = [GLOSSARY[w] for w in words if w in GLOSSARY]
    return words + tokenize(" ".join(extra))


def parse_source_file(content: str) -> tuple[dict, str]:
    """Split a saved source file into its header fields and its body text."""
    header_text, _, body = content.partition("\n---\n")
    header = {}
    for line in header_text.splitlines():
        key, _, value = line.partition(": ")
        header[key.strip()] = value.strip()
    return header, body


def split_passages(header: dict, body: str) -> list[Passage]:
    """Cut a source into passages of about PASSAGE_WORDS words.

    A passage never crosses a heading, and never cuts a paragraph in half, so
    each one reads as a complete, quotable piece of the official page.
    """
    passages: list[Passage] = []
    heading = header.get("title", "")
    chunk: list[str] = []

    def flush():
        if chunk:
            passages.append(
                Passage(
                    source_id=header.get("id", ""),
                    title=header.get("title", ""),
                    url=header.get("url", ""),
                    page_updated=header.get("page_updated", "not shown"),
                    retrieved=header.get("retrieved", ""),
                    heading=heading,
                    text="\n".join(chunk),
                )
            )
            chunk.clear()

    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            flush()
            heading = line[3:]
            # ontario.ca pages put their opening text under an "On this page"
            # menu heading; the page title describes that text better.
            if heading.startswith("On this page"):
                heading = header.get("title", "")
            continue
        if heading in SKIP_HEADINGS:
            continue
        chunk.append(line)
        if sum(len(c.split()) for c in chunk) >= PASSAGE_WORDS:
            flush()
    flush()
    return passages


def load_passages(text_dir: Path = TEXT_DIR) -> list[Passage]:
    passages: list[Passage] = []
    for path in sorted(text_dir.glob("*.txt")):
        header, body = parse_source_file(path.read_text(encoding="utf-8"))
        passages.extend(split_passages(header, body))
    return passages


class SourceIndex:
    """All passages plus a BM25 index over them, built once and reused."""

    def __init__(self, passages: list[Passage], min_score: float = MIN_SCORE):
        self.passages = passages
        self.min_score = min_score
        # The heading is added to each passage's words, so a question about
        # "parental leave" also matches passages under that heading.
        corpus = [tokenize(p.heading + " " + p.text) for p in passages]
        self.bm25 = BM25Okapi(corpus) if passages else None

    def search(self, question: str, k: int = 3) -> list[Passage]:
        """Return up to k best passages, or an empty list if nothing fits well."""
        if not self.bm25:
            return []
        scores = self.bm25.get_scores(expand_query(question))
        ranked = sorted(zip(scores, self.passages), key=lambda pair: pair[0], reverse=True)
        results = []
        for score, passage in ranked[:k]:
            if score < self.min_score:
                break
            results.append(Passage(**{**passage.__dict__, "score": round(float(score), 2)}))
        return results


@lru_cache(maxsize=1)
def default_index() -> SourceIndex:
    return SourceIndex(load_passages())


def search(question: str, k: int = 3) -> list[Passage]:
    return default_index().search(question, k)


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How long is parental leave in Ontario?"
    index = default_index()
    print(f"Searching {len(index.passages)} passages for: {question}\n")
    results = index.search(question)
    if not results:
        print("Not covered by our sources.")
    for i, p in enumerate(results, 1):
        print(f"[{i}] score {p.score}  {p.source_id}  > {p.heading}")
        print(f"    {p.text[:300]}{'...' if len(p.text) > 300 else ''}")
        print(f"    Source: {p.citation()}\n")
