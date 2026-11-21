# Personas

Synthetic personas only. No real personal data.

`personas.json` holds five made-up women, covering every situation in the intake:

| Persona | Situation | Used for |
| --- | --- | --- |
| Amara (Hamilton) | Returning after parental leave | Rights on return, EI, childcare costs |
| Lin (Mississauga) | Newcomer, engineer working below her experience | Credential recognition, Canadian experience, the off-topic gate |
| Joy (Ottawa) | Returning after caring for her mother | Free training, confidence |
| Nadia (Toronto) | Nurse returning after parental leave, wants a new employer | A regulated field outside the newcomer path, hours, childcare |
| Rosa (Sudbury) | "Other": out of work two years after her store closed | The general path, a smaller city, confidence |

Each has her intake answers (using the app's own button labels, so tests can
replay them) and a few demo questions, including typos on purpose.

Every persona's plan is scored by a person with the rubric in
`evaluation/RUBRIC.md` (`python -m plan.quality`, then `python -m plan.rubric`).

`tests/test_plan.py` checks that each persona's plan searches find the right
official pages. To try one in the app, click through the intake with her
answers, make her plan, then ask her demo questions.
