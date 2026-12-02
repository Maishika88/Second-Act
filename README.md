# Second Act

AI prototype that helps women in Ontario returning to work after caregiving, migration or a career pause turn a few questions into a 90-day plan, with answers cited from official sources. Built with Claude, RAG and Streamlit.

**Status:** Week 3. The app opens with a short intake (buttons, no API key needed). She can then make a personal 90-day plan, built from her answers and 18 official sources, with every program or right cited and checked in code. In the chat, each question is rewritten in official words, searched, and answered with numbered citations; off-topic questions get "not covered" and a list of official services. The trust panel comes next.

## What's in the repo

| Path | What it holds |
| --- | --- |
| `app.py` | The Streamlit app |
| `intake/` | The intake questions (`questions.py`) and the logic that picks the next one (`flow.py`) |
| `plan/` | The 90-day plan: searches from her answers, the structured plan, and the citation check (`builder.py`) |
| `evaluation/` | The plan rubric (`RUBRIC.md`) and the score sheet people fill in (`plan_scores.csv`); `python -m plan.rubric` adds up the scores |
| `resources/` | The vetted resource list: official services, government finders and tools, regulators and government-funded community programs, each with the official page that vouches for it |
| `rag/` | Search over the saved sources (`search.py`), cited answers (`answer.py`), the glossary and the scoring script |
| `settings.toml` | Model and app settings, kept out of the code |
| `prompts/` | Instructions that shape how Claude replies |
| `sources/` | The list of official sources and their saved text |
| `personas/` | Synthetic test personas, no real personal data |
| `tests/` | Saved test questions and expected answers |

## Run it on your computer

You need Python 3.11 or newer, Git, and a Claude API key from console.anthropic.com.

1. Get the code:
   ```
   git clone https://github.com/Maishika88/Second-Act.git
   cd Second-Act
   ```
2. Create a virtual environment and install the packages:
   - Mac:
     ```
     python3 -m venv .venv
     source .venv/bin/activate
     pip install -r requirements.txt
     ```
   - Windows (PowerShell):
     ```
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     pip install -r requirements.txt
     ```
3. Add your API key: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and paste your key into the new file. Git ignores this file, so the key is never uploaded.
4. Start the app:
   ```
   streamlit run app.py
   ```
   Your browser opens at http://localhost:8501.

## Principles

- General information only, not legal, financial or immigration advice.
- Every rights or resources answer will cite its official source and date.
- Only a first name is asked for; no other identifying details are collected or stored. Synthetic personas for testing.

## Observability: seeing what the app did

The app writes a privacy-safe event log to `logs/events.jsonl` (on your computer only; git ignores it). Each line is one event: an intake answer, a search, a call to Claude, or an error. It records what happened (question keys, counts, sources and scores, time, tokens, cost), never what she typed. Details and the full list of allowed fields: `observability/events.py`.

To see the numbers, run the developer dashboard in a second terminal:

    streamlit run dev_dashboard.py --server.port 8502

`tests/test_observability.py` sends a made-up persona through the whole app and checks that none of her words reach the log.

## Known limitations: data residency

Checked Nov 14, 2026. The app shows the same facts to her in plain words, in "About your information" at the start of the intake (`intake/data_note.py`).

- **Sources:** all public Government of Ontario and Government of Canada web pages, saved word for word. Reading and quoting them raises no data-residency issue. Their reuse terms (non-commercial, credited, unchanged) are already followed.
- **Her answers in the app:** kept only in her browser tab (`st.session_state`). They are never written to a file or database. The developer event log (`logs/events.jsonl`) records only what happened, such as which question was answered and how long Claude took, never her answers.
- **AI replies (once the API key is in):** her intake answers and messages are sent to Anthropic's Claude API, so they leave Canada.
  - Anthropic stores API data at rest in the United States. "us" is currently the only workspace region.
  - By default, inference may run in any region. It can be limited to US infrastructure. There is no Canadian region. ([Data residency](https://platform.claude.com/docs/en/manage-claude/data-residency))
  - For the model we use, Anthropic does not keep prompts and replies by default. The exceptions are where the law requires it, or up to 2 years if its safety systems flag a conversation. ([API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention))
- **Hosting:** where a hosted demo runs depends on the host. Check this before deploying.
- **How the prototype limits the risk:**
  - It asks for a first name and city only.
  - It refuses house and unit numbers.
  - It asks her not to type her SIN, address, phone or document numbers.
  - Testing uses synthetic personas only.

**Future steps (not in the prototype):**
1. Set `inference_geo` to `"us"` so the processing location is fixed and stated.
2. Remove identifying details (names, numbers, addresses) from text before it is sent to the API.
3. For a real launch, use a model hosted in Canada, or a cloud provider's Canadian region.
4. Have a privacy review against PIPEDA and Ontario rules before collecting real users' data.

## Copyright

© 2026 Maishika88. All rights reserved.

This repository is shared publicly for viewing only. No license is granted: you may not copy, modify, or redistribute this code or content without written permission.
