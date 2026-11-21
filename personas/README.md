# Personas

Synthetic personas only. No real personal data.

`personas.json` holds three made-up women, one per situation:

| Persona | Situation | Used for |
| --- | --- | --- |
| Amara (Hamilton) | Returning after parental leave | Rights on return, EI, childcare costs |
| Lin (Mississauga) | Newcomer, engineer working below her experience | Credential recognition, Canadian experience, the off-topic gate |
| Joy (Ottawa) | Returning after caring for her mother | Free training, confidence |

Each has her intake answers (using the app's own button labels, so tests can
replay them) and a few demo questions, including typos on purpose.

`tests/test_plan.py` checks that each persona's plan searches find the right
official pages. To try one in the app, click through the intake with her
answers, make her plan, then ask her demo questions.
