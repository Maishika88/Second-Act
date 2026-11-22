"""The plan rubric: people score each 90-day plan, this adds up the scores.

The scorecard in plan/quality.py counts whether a plan is concrete (first
tasks, resources, finish lines). It can't say whether the plan is GOOD advice
for her. Only a person can, so a person scores it, 1 to 5, on five questions
(RUBRIC below, explained in evaluation/RUBRIC.md).

How to use it:
1. python -m plan.quality       makes a plan per persona, saved in logs/
2. Read each plan and fill in evaluation/plan_scores.csv (Excel or VS Code):
   one row per plan and scorer, a score from 1 to 5 in each question column.
3. python -m plan.rubric        prints the averages and flags low scores.

No API key needed for step 3. Running it before any scores are filled in
just makes sure the score sheet has a row for every persona.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCORES_CSV = ROOT / "evaluation" / "plan_scores.csv"

# (column, the question the scorer answers). Short on purpose: these are the
# five things that make a plan worth following.
RUBRIC = [
    ("fits_her", "Does it fit her situation, field, city and goals?"),
    ("small_steps", "Could she start every step this week, as a small first task?"),
    ("accurate", "Does every fact match the official page it cites?"),
    ("right_help", "Does it send her to the right services, with working links and numbers?"),
    ("hopeful", "Does it feel hopeful and respectful, without promising outcomes?"),
]
COLUMNS = ["persona", "scorer", "date"] + [key for key, _ in RUBRIC] + ["notes"]
LOW = 2  # a score of 2 or less on any question is flagged to fix


def persona_ids() -> list[str]:
    personas = json.loads((ROOT / "personas" / "personas.json").read_text(encoding="utf-8"))["personas"]
    return [p["id"] for p in personas]


def read_scores(path: Path = SCORES_CSV) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def add_missing_personas(path: Path = SCORES_CSV) -> list[str]:
    """Give every persona an empty row to fill in. Returns the ids added."""
    rows = read_scores(path) if path.exists() else []
    have = {r["persona"] for r in rows}
    added = [p for p in persona_ids() if p not in have]
    if added:
        rows += [{"persona": p, "scorer": "", "date": ""} for p in added]
        path.parent.mkdir(exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS, restval="")
            writer.writeheader()
            writer.writerows(rows)
    return added


def _score(value: str) -> int | None:
    """A filled-in score, or None for a blank. Anything else is a mistake to fix."""
    value = (value or "").strip()
    if not value:
        return None
    if value not in {"1", "2", "3", "4", "5"}:
        raise ValueError(f"scores must be 1 to 5, found {value!r}")
    return int(value)


def summarize(rows: list[dict]) -> dict:
    """Averages per question and per plan, and the low scores to look at."""
    per_question = {key: [] for key, _ in RUBRIC}
    per_plan, low = {}, []
    for r in rows:
        name = r["persona"] + (f" ({r['scorer']})" if r.get("scorer") else "")
        for key, _ in RUBRIC:
            s = _score(r.get(key, ""))
            if s is None:
                continue
            per_question[key].append(s)
            per_plan.setdefault(name, []).append(s)
            if s <= LOW:
                low.append((name, key, s, r.get("notes", "")))

    def avg(xs):
        return round(sum(xs) / len(xs), 1) if xs else None

    return {
        "per_question": {k: avg(v) for k, v in per_question.items()},
        "per_plan": {k: avg(v) for k, v in per_plan.items()},
        "overall": avg([s for v in per_question.values() for s in v]),
        "scored": sum(len(v) for v in per_question.values()),
        "low": low,
    }


def main() -> None:
    added = add_missing_personas()
    if added:
        print(f"Added empty rows for: {', '.join(added)} in {SCORES_CSV.relative_to(ROOT)}")
    s = summarize(read_scores())
    if not s["scored"]:
        print("No scores yet. Read the plans in logs/ and fill in evaluation/plan_scores.csv (1 to 5).")
        return
    print(f"Overall: {s['overall']} out of 5 ({s['scored']} scores)\n")
    print("By question:")
    for key, question in RUBRIC:
        print(f"  {s['per_question'][key] or '-':>4}  {question}")
    print("\nBy plan:")
    for name, a in s["per_plan"].items():
        print(f"  {a:>4}  {name}")
    if s["low"]:
        print(f"\nTo fix (scored {LOW} or less):")
        for name, key, score, notes in s["low"]:
            print(f"  {name}, {key}: {score}" + (f"  ({notes})" if notes else ""))


if __name__ == "__main__":
    main()
