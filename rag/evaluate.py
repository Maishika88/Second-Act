"""Score the search against our saved test questions (tests/questions.csv).

Run it from the project folder:

    python -m rag.evaluate
    python -m rag.evaluate tests/questions_heldout.csv   (Tiny's unseen questions)
    python -m rag.evaluate --rewrite                     (before/after query rewriting)
    python -m rag.evaluate --rewrite tests/questions_heldout.csv

--rewrite needs the Claude API key (in .streamlit/secrets.toml, the same file
the app uses). It runs each question twice, without and with rewriting, and
prints both scores side by side. Cost: well under 1 cent for all questions.

For each question we know which official page should answer it, and a short
phrase copied word for word from that page that contains the answer. We check:

- Right page first: is the top passage from the expected page?
- Answer in top 3: does one of the top 3 passages contain the answer phrase?
  (This is what matters most, because the top 3 passages are what Claude
  will read before answering.)
- Not covered: for questions our sources can't answer, does search correctly
  return nothing, so the app says "not covered" instead of guessing?

Run it after every change to the search, and compare the scores.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from rag.search import default_index

QUESTIONS = Path(__file__).resolve().parent.parent / "tests" / "questions.csv"


def load_questions(path: Path = QUESTIONS) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def evaluate(index=None, questions=None, search_fn=None) -> dict:
    """Score a search. search_fn(question) -> top 3 passages; default is plain search."""
    index = index or default_index()
    questions = questions or load_questions()
    search_fn = search_fn or (lambda question: index.search(question, k=3))
    rows = []
    for q in questions:
        results = search_fn(q["question"])
        if q["type"] == "not_covered":
            passed = not results
            rows.append({**q, "first": passed, "top3": passed, "got": results[0].source_id if results else "(none)"})
            continue
        # A question may accept several pages (separated by ";") and several
        # answer phrases (separated by "|"). An empty phrase means "the right
        # page is enough", for open questions like "how do I find a job?".
        sources = q["expected_source"].split(";")
        phrases = [p for p in q["must_contain"].split("|") if p]
        first = bool(results) and results[0].source_id in sources
        top3 = any(
            r.source_id in sources and (not phrases or any(p in r.text for p in phrases)) for r in results
        )
        rows.append({**q, "first": first, "top3": top3, "got": results[0].source_id if results else "(none)"})

    answer = [r for r in rows if r["type"] == "answer"]
    declined = [r for r in rows if r["type"] == "not_covered"]
    return {
        "rows": rows,
        "first": sum(r["first"] for r in answer),
        "top3": sum(r["top3"] for r in answer),
        "answer_total": len(answer),
        "not_covered": sum(r["top3"] for r in declined),
        "not_covered_total": len(declined),
    }


def print_report(report: dict, title: str) -> None:
    mark = {True: "yes", False: "NO "}
    print(f"\n== {title} ==")
    print(f"{'id':<4} {'page 1st':<9} {'answer top 3':<13} {'top result':<34} question")
    for r in report["rows"]:
        print(f"{r['id']:<4} {mark[r['first']]:<9} {mark[r['top3']]:<13} {r['got']:<34} {r['question']}")
    print()
    print(f"Right page first:   {report['first']} of {report['answer_total']}")
    print(f"Answer in top 3:    {report['top3']} of {report['answer_total']}")
    print(f"Correctly declined: {report['not_covered']} of {report['not_covered_total']}")


def rewrite_search_fn(index):
    """Search as the app does: rewrite with Claude, then combine both searches."""
    import os
    import tomllib

    import anthropic

    from rag.rewrite import OFF_TOPIC, fused_search, rewrite_query

    root = Path(__file__).resolve().parent.parent
    settings = tomllib.loads((root / "settings.toml").read_text())["rewrite"]
    secrets = root / ".streamlit" / "secrets.toml"
    key = tomllib.loads(secrets.read_text()).get("ANTHROPIC_API_KEY") if secrets.exists() else None
    key = key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        sys.exit("No API key found. Put it in .streamlit/secrets.toml (see the README), then run this again.")
    client = anthropic.Anthropic(api_key=key)

    def search_fn(question):
        rewrite, _, error = rewrite_query(client, question, [], settings["model"], settings["max_tokens"])
        if error:
            print(f"   rewrite failed ({type(error).__name__}), searching her words only")
        else:
            print(f"   {question[:60]!r:<64} -> {rewrite!r}")
        if rewrite == OFF_TOPIC and settings.get("off_topic_gate"):
            return []  # the app searches nothing for off-topic questions
        return [p for p, _ in fused_search(index, question, rewrite, k=3)]

    return search_fn


def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--rewrite"]
    path = Path(args[0]) if args else QUESTIONS
    questions = load_questions(path)
    before = evaluate(questions=questions)
    print_report(before, "Search on her words only")
    if "--rewrite" not in sys.argv:
        return
    print("\nRewrites:")
    after = evaluate(questions=questions, search_fn=rewrite_search_fn(default_index()))
    print_report(after, "With query rewriting")
    print("\n== Before -> after ==")
    print(f"Right page first:   {before['first']} -> {after['first']} of {before['answer_total']}")
    print(f"Answer in top 3:    {before['top3']} -> {after['top3']} of {before['answer_total']}")
    print(f"Correctly declined: {before['not_covered']} -> {after['not_covered']} of {before['not_covered_total']}")


if __name__ == "__main__":
    main()
