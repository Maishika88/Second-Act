"""A privacy-safe event log for Second Act.

Observability means being able to answer "what happened, and why?" after the
fact, without asking the person who used the app. We do it with one simple
tool: an *event log*. Every important moment (an intake answer, a search, a
call to Claude, an error) writes one line of JSON to logs/events.jsonl, e.g.

    {"time": "2026-11-17T19:30:02Z", "session": "a1b2c3d4", "event": "search",
     "question_chars": 22, "n_results": 2, "not_covered": false, "ms": 4.1, ...}

One line per event is called "JSON Lines". It's easy to append to, easy to
read back (dev_dashboard.py does), and easy to count things in.

The privacy rule: log WHAT HAPPENED, never WHAT SHE SAID.
- Allowed: question keys, counts, yes/no flags, source ids, scores, timings,
  token counts, cost, error types.
- Never: her name, city, typed text, button answers, or her questions.
  The one exception is question text, and only when you switch on
  `log_question_text` in settings.toml on your own computer while testing
  with made-up personas. tests/test_observability.py checks it is off in the
  committed settings.

To make that rule hard to break by accident, log_event only accepts field
names from ALLOWED_FIELDS. Anything else raises an error straight away (and
the tests would catch it), so a new field has to be added here on purpose.

The log file lives in logs/, which git ignores: it never goes to GitHub.
"""

from __future__ import annotations

import json
import logging
import os
import time
import tomllib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = tomllib.loads((ROOT / "settings.toml").read_text())
OBS = SETTINGS.get("observability", {})

# Warnings and errors also go to the terminal (and to Streamlit Cloud's logs
# once deployed), so they're seen even without opening the log file.
console = logging.getLogger("second_act")

# Every field name an event may carry. Nothing personal is on this list.
ALLOWED_FIELDS = {
    # intake
    "question", "n_choices", "typed", "rather_not_say", "skipped", "changed", "reason", "n_answered",
    # search (RAG)
    "question_chars", "n_results", "not_covered", "top_score", "results", "min_score", "rewritten", "off_topic",
    # Claude calls
    "model", "input_tokens", "output_tokens", "cache_read_tokens", "stop_reason", "cost_usd", "request_id",
    # 90-day plan
    "n_steps", "n_dropped", "n_sources", "updated",
    # shared
    "ms", "ok", "error_type", "source_id", "heading", "where",
    # only kept when log_question_text = true (see question_text_if_allowed)
    "question_text",
}


def log_file() -> Path:
    """Where events go. Tests point this at a temporary file with an env variable."""
    return Path(os.environ.get("SECOND_ACT_LOG_FILE") or ROOT / OBS.get("log_file", "logs/events.jsonl"))


def log_event(event: str, session: str = "", **fields) -> dict:
    """Append one event to the log and return it. Never breaks the app."""
    unknown = set(fields) - ALLOWED_FIELDS
    if unknown:
        # A programming mistake, not her fault: fail loudly so tests catch it.
        raise ValueError(f"Not allowed in the log (privacy): {sorted(unknown)}")
    if not OBS.get("log_question_text", False):
        fields.pop("question_text", None)

    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "session": session,
        "event": event,
        **fields,
    }
    if not OBS.get("enabled", True):
        return record
    try:
        path = log_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as err:  # a full disk or read-only folder must not stop her chat
        console.warning("Could not write the event log: %s", err)
    if event.endswith("_error") or event == "fact_missing":
        console.warning("%s %s", event, {k: v for k, v in fields.items() if k != "question_text"})
    return record


def read_events(path: Path | None = None) -> list[dict]:
    """All events in the log, oldest first (an empty list if there's no log yet)."""
    path = path or log_file()
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # a half-written line, e.g. if the app stopped mid-write
    return events


class Timer:
    ms: float = 0.0


@contextmanager
def timed():
    """Measure how long a block takes, in milliseconds:

        with timed() as t:
            results = index.search(question)
        log_event("search", ms=t.ms, ...)
    """
    t = Timer()
    start = time.perf_counter()
    try:
        yield t
    finally:
        t.ms = round((time.perf_counter() - start) * 1000, 1)


# ---- Helpers for each kind of event ----


def log_intake_answer(session: str, key: str, ans: dict, changed: bool = False) -> dict:
    """The SHAPE of her answer (how many buttons, typed or not), never the answer."""
    choices = ans.get("choices", [])
    return log_event(
        "intake_answer",
        session,
        question=key,
        n_choices=len(choices),
        typed=bool(ans.get("text")),
        rather_not_say="I'd rather not say" in choices,
        skipped=not choices and not ans.get("text"),
        changed=changed,
    )


def log_search(session: str, question: str, results: list, ms: float, min_score: float,
               found_by: list[str] | None = None, rewritten: bool | None = None,
               off_topic: bool | None = None) -> dict:
    """What the search found for one question. Source ids and scores, not her words.

    found_by (optional) says, for each result, whether it came from her own
    words, the rewrite (rag/rewrite.py) or both.
    """
    rows = [{"source_id": p.source_id, "heading": p.heading, "score": p.score} for p in results]
    for row, how in zip(rows, found_by or []):
        row["found_by"] = how
    return log_event(
        "search",
        session,
        question_chars=len(question),
        n_results=len(results),
        not_covered=not results,
        top_score=results[0].score if results else None,
        rewritten=rewritten,
        off_topic=off_topic,
        results=rows,
        min_score=min_score,
        ms=ms,
        question_text=question,  # dropped unless log_question_text = true
    )


def log_plan(session: str, ok: bool, n_steps: int = 0, n_dropped: int = 0, n_sources: int = 0,
             updated: bool = False, error: Exception | None = None) -> dict:
    """One 90-day plan: how many steps, how many were dropped by the citation
    check, and whether it was an update. Never the plan's text or her changes."""
    return log_event(
        "plan", session, ok=ok, n_steps=n_steps, n_dropped=n_dropped, n_sources=n_sources,
        updated=updated, error_type=type(error).__name__ if error else None,
    )


def estimate_cost(model: str, input_tokens: int, output_tokens: int, cache_read_tokens: int = 0) -> float | None:
    """Cost in US dollars from the prices in settings.toml, or None if unknown."""
    price = SETTINGS.get("prices", {}).get(model)
    if not price:
        return None
    cost = (
        input_tokens * price["input_per_million"]
        + output_tokens * price["output_per_million"]
        + cache_read_tokens * price.get("cache_read_per_million", 0)
    ) / 1_000_000
    return round(cost, 6)


def log_claude_call(session: str, model: str, ms: float, response=None, error: Exception | None = None) -> dict:
    """One call to Claude: tokens, time, cost, or the kind of error. Never the text."""
    if error is not None:
        return log_event("claude_error", session, model=model, ms=ms, ok=False, error_type=type(error).__name__)
    usage = response.usage
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    return log_event(
        "claude_call",
        session,
        model=model,
        ms=ms,
        ok=True,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_read_tokens=cache_read,
        stop_reason=response.stop_reason,
        cost_usd=estimate_cost(model, usage.input_tokens, usage.output_tokens, cache_read),
        request_id=getattr(response, "_request_id", None),
    )
