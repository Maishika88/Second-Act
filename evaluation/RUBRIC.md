# Plan rubric: is the 90-day plan good for her?

The scorecard (`python -m plan.quality`) checks that a plan is **concrete**:
first tasks, resources and finish lines are filled in. It can't tell whether
the plan is **good advice for her**. A person has to judge that, so each plan
is scored 1 to 5 on the five questions below.

We can't measure the real outcome (is she working 90 days later?) in a
prototype. These five questions are the closest honest stand-in: a plan that
fits her, starts small, is accurate, points to the right help and feels
hopeful is the plan most likely to get used.

## How to score

1. `python -m plan.quality` makes a plan for each persona and saves it in
   `logs/plan_<persona>.txt`, with the official pages it cites at the end.
2. Read the persona's story in `personas/personas.json`, then her plan.
3. Fill in her row in `evaluation/plan_scores.csv`: your name or initials in
   `scorer`, the date, a 1 to 5 in each question column, and a note on anything
   you'd change. A second scorer (for example an employment counsellor) adds a
   new row for the same persona.
4. `python -m plan.rubric` prints the averages and lists every score of 2 or
   less, so we know what to fix first.

Score the plan as written, not what it could become. If unsure between two
scores, pick the lower one.

## The five questions

| Column | Question | 1 (poor) | 3 (okay) | 5 (excellent) |
| --- | --- | --- | --- | --- |
| `fits_her` | Does it fit her situation, field, city and goals? | Could be anyone's plan | Fits her situation, generic about her field or city | Clearly hers: her field, city, goals and challenges all show up |
| `small_steps` | Could she start every step this week, as a small first task? | Vague advice ("network more") | Most steps clear, some first tasks too big | Every step has a small first task and a clear "done when" |
| `accurate` | Does every fact match the official page it cites? | A fact is wrong or not on the cited page | Facts right, a few say more than the page | Every program, right or amount matches its cited page word for word in meaning |
| `right_help` | Does it send her to the right services, with working links and numbers? | Wrong or irrelevant services | Right services, a few off-target (for example newcomer help for a non-newcomer) | Every resource fits that step; click the links and they work |
| `hopeful` | Does it feel hopeful and respectful, without promising outcomes? | Discouraging, preachy or promises a job | Neutral, a bit flat | Warm, builds confidence, honest about what isn't certain |

To check `accurate`, open the cited source links listed at the end of the
plan file and find the sentence the step relies on.

## What counts as good enough

For the demo and one-pager we aim for an average of **4 or more** across all
plans, and **no question scored 2 or less** on any plan.
