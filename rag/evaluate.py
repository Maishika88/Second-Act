"""Score the search against our saved test questions (tests/questions.csv).

Run it from the project folder:

    python -m rag.evaluate
    python -m rag.evaluate tests/questions_heldout.csv   (Tiny's unseen questions)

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


def evaluate(index=None, questions=None) -> dict:
    index = index or default_index()
    questions = questions or load_questions()
    rows = []
    for q in questions:
        results = index.search(q["question"], k=3)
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


def main() -> None:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else QUESTIONS
    report = evaluate(questions=load_questions(path))
    mark = {True: "yes", False: "NO "}
    print(f"{'id':<4} {'page 1st':<9} {'answer top 3':<13} {'top result':<34} question")
    for r in report["rows"]:
        print(f"{r['id']:<4} {mark[r['first']]:<9} {mark[r['top3']]:<13} {r['got']:<34} {r['question']}")
    print()
    print(f"Right page first:   {report['first']} of {report['answer_total']}")
    print(f"Answer in top 3:    {report['top3']} of {report['answer_total']}")
    print(f"Correctly declined: {report['not_covered']} of {report['not_covered_total']}")


if __name__ == "__main__":
    main()
