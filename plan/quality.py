"""Measure how detailed and actionable a 90-day plan is.

Run it from the project folder (needs the API key, like the app):

    python -m plan.quality

It builds a plan for each persona (personas/personas.json), prints a
scorecard, and saves each plan as readable text in logs/ (which git ignores),
with the official pages it cites at the end, so you can read and score them
with the rubric (evaluation/RUBRIC.md, then python -m plan.rubric).
Cost: about 5 to 10 cents per run.

The scorecard counts, over all steps:
- with a first task:  a small first action is filled in
- with a resource:    a vetted link or phone number is attached
- with a finish line: a "done when" is filled in
- cited:              steps that rely on a source passage
- dropped:            steps removed by the citation check (should be 0 or close)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def score(plan: dict, dropped: int = 0) -> dict:
    steps = [step for stage in plan.get("stages", []) for step in stage.get("steps", [])]
    n = len(steps) or 1

    def share(test):
        return round(100 * sum(1 for s in steps if test(s)) / n)

    return {
        "stages": len(plan.get("stages", [])),
        "steps": len(steps),
        "with_first_task_pct": share(lambda s: s.get("first_task", "").strip()),
        "with_resource_pct": share(lambda s: s.get("resource")),
        "with_done_when_pct": share(lambda s: s.get("done_when", "").strip()),
        "cited_pct": share(lambda s: s.get("sources")),
        "milestones": sum(1 for st in plan.get("stages", []) if st.get("milestone", "").strip()),
        "dropped": dropped,
    }


def as_text(plan: dict, passages: list | None = None) -> str:
    from plan.resources import load_resources

    out = [plan["intro"], ""]
    for stage in plan["stages"]:
        out.append(f"== {stage['days']}: {stage['focus']} ==")
        for s in stage["steps"]:
            r = load_resources().get(s.get("resource", ""))
            where = f"\n     Where: {r.name} {r.url} {r.phone}".rstrip() if r else ""
            out.append(f"[ ] {s['action']} {s['sources'] or ''}\n     Why: {s['why']}\n"
                       f"     Start with: {s['first_task']} ({s['time']})\n     Done when: {s['done_when']}{where}")
        out.append(f"  -> {stage['milestone']}\n")
    out.append(plan["check_in"])
    if passages:
        from plan.builder import cited_in_plan
        out.append("\nSources cited (check each fact against its page):")
        for n in cited_in_plan(plan):
            p = passages[n - 1]
            out.append(f"[{n}] {p.title} > {p.heading} ({p.url})")
    return "\n".join(out)


def main() -> None:
    import tomllib

    import anthropic

    from intake.flow import answer, profile_for_claude
    from plan.builder import build_plan, check_plan, gather_passages
    from plan.resources import resources_for
    from rag.referrals import referral_lines
    from rag.search import default_index

    settings = tomllib.loads((ROOT / "settings.toml").read_text())
    secrets = ROOT / ".streamlit" / "secrets.toml"
    key = tomllib.loads(secrets.read_text()).get("ANTHROPIC_API_KEY") if secrets.exists() else None
    if not key:
        sys.exit("No API key found. Put it in .streamlit/secrets.toml (see the README), then run this again.")
    client = anthropic.Anthropic(api_key=key)
    base = (ROOT / "prompts" / "system.md").read_text().replace("{REFERRALS}", referral_lines())

    personas = json.loads((ROOT / "personas" / "personas.json").read_text(encoding="utf-8"))["personas"]
    (ROOT / "logs").mkdir(exist_ok=True)
    print(f"{'persona':<8} {'steps':>5} {'first task':>11} {'resource':>9} {'done when':>10} {'cited':>6} {'dropped':>8}")
    for p in personas:
        profile = {k: answer(v.get("choices"), v.get("text", "")) for k, v in p["answers"].items()}
        system = base + "\n\n" + profile_for_claude(profile) + f"\n\nHer first name: {p['answers']['name']['text']}"
        passages = gather_passages(default_index(), profile)
        resources = resources_for(profile)
        raw, _, error = build_plan(client, system, profile, passages, resources, [], settings["plan"])
        if error:
            print(f"{p['id']:<8} failed: {type(error).__name__}: {error}")
            continue
        plan, dropped = check_plan(raw, passages, resources)
        s = score(plan, dropped)
        print(f"{p['id']:<8} {s['steps']:>5} {s['with_first_task_pct']:>10}% {s['with_resource_pct']:>8}% "
              f"{s['with_done_when_pct']:>9}% {s['cited_pct']:>5}% {s['dropped']:>8}")
        (ROOT / "logs" / f"plan_{p['id']}.txt").write_text(as_text(plan, passages), encoding="utf-8")
    print("\nPlans saved in logs/plan_<persona>.txt. Score them in evaluation/plan_scores.csv "
          "(see evaluation/RUBRIC.md), then run: python -m plan.rubric")


if __name__ == "__main__":
    main()
