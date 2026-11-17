# Second Act

AI prototype that helps women in Ontario returning to work after caregiving, migration or a career pause turn a few questions into a 90-day plan, with answers cited from official sources. Built with Claude, RAG and Streamlit.

**Status:** Week 2. The app opens with a short intake (buttons, no API key needed), then a chat with Claude that knows her answers. Search over 18 official sources works. Cited answers, the 90-day plan and the trust panel come next.

## What's in the repo

| Path | What it holds |
| --- | --- |
| `app.py` | The Streamlit app |
| `intake/` | The intake questions (`questions.py`) and the logic that picks the next one (`flow.py`) |
| `rag/` | Search over the saved sources, the glossary and the scoring script |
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
     py -m venv .venv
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
