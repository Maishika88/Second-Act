"""Second Act: the app she sees.

Run it from the project folder:

    streamlit run app.py

Two parts, in order:
1. Intake: a short getting-to-know-you chat with buttons (no API key needed).
   The questions live in intake/questions.py and the logic in intake/flow.py.
2. Chat with Claude, which gets her intake answers and, for each question,
   the best passages from our official sources, so its answers cite them
   (needs the API key). See rag/answer.py for how that works.
Later steps add the 90-day plan and the trust panel.

How Streamlit runs this file: from top to bottom, every time she clicks or
types. Anything that must survive between those reruns (her answers) is kept
in st.session_state, which lives only in her browser tab.
"""

import tomllib
import uuid
from pathlib import Path

import anthropic
import streamlit as st

from intake.flow import (
    acknowledgement,
    answer,
    check_city,
    check_name,
    current_question,
    first_name,
    format_answer,
    is_complete,
    profile_for_claude,
    progress_line,
    summary_rows,
    visible_questions,
)
from intake.data_note import SHORT, data_note
from intake.questions import BY_KEY, RATHER_NOT_SAY, Question
from observability.events import log_claude_call, log_event, log_plan, log_intake_answer, log_search, timed
from rag.answer import cited_sources, messages_for_claude, search_query
from plan.builder import build_plan, check_plan, cited_in_plan, gather_passages
from plan.resources import load_resources, resources_for
from rag.referrals import referral_lines, referral_markdown
from rag.rewrite import OFF_TOPIC, fused_search, rewrite_query
from rag.search import Passage, default_index

ROOT = Path(__file__).parent
SETTINGS = tomllib.loads((ROOT / "settings.toml").read_text())
# The referral list is filled in from rag/referrals.py, the one official list.
SYSTEM_PROMPT = (ROOT / "prompts" / "system.md").read_text().replace("{REFERRALS}", referral_lines())

st.set_page_config(page_title=SETTINGS["app"]["title"], page_icon="🌱")
st.title(SETTINGS["app"]["title"])
st.caption("General information only, not legal, financial or immigration advice.")

# The API key is read once, here, because the data note below must say
# honestly whether AI replies (which send her words to Anthropic) are on.
try:
    api_key = st.secrets["ANTHROPIC_API_KEY"]
except Exception:
    api_key = None

# ---- Memory for this browser tab only ----
# setdefault creates each item on the first run and keeps it on every rerun.
state = st.session_state
profile: dict = state.setdefault("profile", {})  # her answers, by question key
state.setdefault("editing", None)  # the question she's changing from the summary
state.setdefault("confirmed", False)  # True once she says "Yes, that's right"
state.setdefault("messages", [])  # the chat with Claude, after the intake

# A random label for this visit, so the event log can group one visit's events.
# It isn't linked to her name or anything about her, and a new one is made on
# "Start over". See observability/events.py for what the log keeps.
if "session_id" not in state:
    state.session_id = uuid.uuid4().hex[:8]
    log_event("session_start", state.session_id)


# ---- About your information: shown before she types anything ----
# Open on the first screen so she reads it before answering; folded after that.
st.info(SHORT)
with st.expander("About your information", expanded=not profile):
    st.markdown(data_note(ai_on=bool(api_key)))


# ---- Sidebar: what we know, and a way to wipe it ----
with st.sidebar:
    st.subheader("What you've told me")
    rows = summary_rows(profile)
    if rows:
        for _, label, value in rows:
            st.markdown(f"**{label}:** {value}")
    else:
        st.caption("Nothing yet.")
    st.caption("Kept only in this browser tab; closing it deletes them. See \"About your information\" for what AI replies send.")
    if st.button("Start over"):
        state.clear()
        st.rerun()


def find_passage(source_id: str, heading: str):
    """The saved passage under this heading of this source, word for word, or None."""
    for p in default_index().passages:
        if p.source_id == source_id and p.heading == heading:
            return p
    return None


def show_fact(q: Question, lead_in: str) -> None:
    """The early useful fact: a real passage and its citation. Never made up."""
    passage = find_passage(*q.fact)
    if passage is None:  # the source changed or is missing: show nothing rather than guess
        # Without this line nobody would notice. Now it shows in the log and terminal.
        log_event("fact_missing", state.session_id, question=q.key, source_id=q.fact[0], heading=q.fact[1])
        return
    with st.chat_message("assistant"):
        st.markdown(f"{lead_in} {q.text}".strip())
        st.markdown("\n".join(f"> {line}  " for line in passage.text.splitlines()))
        st.caption(f"Source: {passage.citation()}")


def ask(q: Question, lead_in: str, form_key: str) -> dict | None:
    """Show one question with its buttons. Returns her answer once she submits it."""
    with st.chat_message("assistant"):
        st.caption(progress_line(q))
        st.markdown(f"{lead_in} {q.text}".strip())
        if q.why:
            st.caption(q.why)
        if q.help:
            with st.expander("What does this mean?"):
                st.markdown(q.help)

        # A form groups the buttons and text box, so nothing is saved until she
        # presses Continue. clear_on_submit empties it for the next question.
        with st.form(form_key, clear_on_submit=True, border=False):
            picked = None
            if q.is_text:
                text = st.text_input(q.label, placeholder=q.placeholder, label_visibility="collapsed")
            else:
                picked = st.pills(
                    q.text,
                    q.options + [RATHER_NOT_SAY],
                    selection_mode="multi" if q.multi else "single",
                    label_visibility="collapsed",
                )
                text = st.text_input("Add more in your own words (optional)", placeholder=q.placeholder)
            left, right = st.columns([1, 4])
            sent = left.form_submit_button("Continue", type="primary")
            skipped = q.is_text and right.form_submit_button("Skip")

    if skipped:
        return answer()
    if not sent:
        return None

    choices = [] if picked is None else ([picked] if isinstance(picked, str) else list(picked))
    if not choices and not text.strip():
        st.warning(f"Pick a button or type a few words. \"{RATHER_NOT_SAY}\" is fine too.")
        return None

    # Privacy checks (first name only; never a house or unit number).
    if q.key == "name":
        text, note = check_name(text)
        if note:
            st.toast(note)
    if q.key == "city" and (warning := check_city(text)):
        st.warning(warning)
        log_event("intake_refused", state.session_id, question=q.key, reason="city_has_number")
        return None
    return answer(choices, text)


def run_intake() -> None:
    """Draw the conversation so far, then the next question (or the summary)."""
    lead_in = ""  # the short acknowledgement that opens the next message
    for q in visible_questions(profile):
        if q.is_fact:
            show_fact(q, lead_in)
            lead_in = ""
            continue
        if q.key not in profile:
            # The first unanswered question: ask it and stop drawing.
            ans = ask(q, lead_in, form_key=f"ask_{q.key}")
            if ans is not None:
                profile[q.key] = ans
                log_intake_answer(state.session_id, q.key, ans)
                st.rerun()  # draw again, now with this answer in the history
            return
        # Already answered: replay the question and her answer as chat bubbles.
        with st.chat_message("assistant"):
            st.markdown(f"{lead_in} {q.text}".strip())
        with st.chat_message("user"):
            st.markdown(format_answer(profile[q.key]))
        lead_in = acknowledgement(q, profile[q.key], profile)

    show_summary(lead_in)


def show_summary(lead_in: str) -> None:
    """'Did I get that right?' with a Change button on every answer."""
    if state.editing:
        q = BY_KEY[state.editing]
        ans = ask(q, "Sure, let's change that.", form_key=f"edit_{q.key}")
        if ans is not None:
            profile[q.key] = ans
            log_intake_answer(state.session_id, q.key, ans, changed=True)
            state.editing = None
            st.rerun()
        return

    name = first_name(profile)
    with st.chat_message("assistant"):
        st.markdown(f"{lead_in} Here's what I heard{', ' + name if name else ''}. Did I get that right?".strip())
        for key, label, value in summary_rows(profile):
            left, right = st.columns([5, 1])
            left.markdown(f"**{label}:** {value}")
            if right.button("Change", key=f"change_{key}"):
                state.editing = key
                st.rerun()
        if st.button("Yes, that's right", type="primary"):
            state.confirmed = True
            log_event("intake_confirmed", state.session_id, n_answered=len(summary_rows(profile)))
            st.rerun()


# ---- Part 1: the intake ----
if not state.confirmed or not is_complete(profile):
    state.confirmed = False  # if she changed an answer that adds new questions
    run_intake()
    st.stop()  # nothing below runs until she confirms the summary


# ---- Part 2: chat with Claude (needs the API key) ----
if not api_key:
    name = first_name(profile)
    st.success(
        f"Thanks{', ' + name if name else ''}. That's everything I need to start. "
        "Your 90-day plan comes next, once the Claude API key is set up."
    )
    st.info(
        "No API key found. Copy `.streamlit/secrets.toml.example` to "
        "`.streamlit/secrets.toml` and paste your Claude API key into it."
    )
    st.stop()

client = anthropic.Anthropic(api_key=api_key)

# Claude gets our rules plus her intake answers, so it doesn't ask again.
name = first_name(profile)
system = SYSTEM_PROMPT + "\n\n" + profile_for_claude(profile)
if name:
    system += f"\n\nHer first name: {name}"


def show_sources(sources: list[dict]) -> None:
    """The official pages an answer cited, with their dates, under the answer."""
    if not sources:
        return
    with st.expander(f"Sources used ({len(sources)})"):
        for s in sources:
            st.markdown(f"**[{s['n']}]** [{s['title']}]({s['url']}), {s['heading']}")
            st.caption(s["dates"])


def source_rows(cited: list[tuple[int, Passage]]) -> list[dict]:
    """What to keep about each cited passage, so it still shows after a rerun."""
    rows = []
    for n, p in cited:
        updated = f"Page updated {p.page_updated}. " if p.page_updated != "not shown" else ""
        rows.append({"n": n, "title": p.title, "url": p.url, "heading": p.heading,
                     "dates": f"{updated}Checked {p.retrieved}."})
    return rows


def show_referrals(show: bool) -> None:
    """The official services, from rag/referrals.py, when our sources had nothing."""
    if show:
        with st.expander("Where to get reliable help", expanded=True):
            st.markdown(referral_markdown())
            st.caption("Official government and publicly funded services only.")


# ---- Her 90-day plan (see plan/builder.py) ----
# Built from her intake answers and our official sources. Kept in this browser
# tab only, like everything else she tells us.
state.setdefault("plan", None)  # the checked plan, or None before she asks
state.setdefault("plan_sources", [])  # rows for the passages the plan cites
state.setdefault("plan_changes", [])  # what she said changed, for "Update my plan"



def make_plan() -> None:
    """Search, pick resources, ask Claude, check every step, and keep the result."""
    passages = gather_passages(default_index(), profile)
    resources = resources_for(profile)
    settings = SETTINGS["plan"]
    with timed() as t:
        raw, response, error = build_plan(client, system, profile, passages, resources, state.plan_changes, settings)
    log_claude_call(state.session_id, settings["model"], t.ms, response=response, error=error)
    if error is not None:
        log_plan(state.session_id, ok=False, error=error, updated=bool(state.plan_changes))
        st.error("Sorry, I couldn't build your plan just now. Please try again in a moment.")
        return
    checked, dropped = check_plan(raw, passages, resources)
    n_steps = sum(len(stage["steps"]) for stage in checked["stages"])
    log_plan(state.session_id, ok=True, n_steps=n_steps, n_dropped=dropped,
             n_sources=len(passages), updated=bool(state.plan_changes))
    state.plan = checked
    state.plan_sources = source_rows([(n, passages[n - 1]) for n in cited_in_plan(checked)])


def show_step(stage_i: int, step_i: int, step: dict) -> None:
    """One step: a tick box, what to do first, when it's done, and where to go.

    No time estimate: we can't know how long a step takes her, so we don't guess."""
    cites = "".join(f" [{n}]" for n in step["sources"])
    st.checkbox(f"**{step['action']}**{cites}", key=f"done_{stage_i}_{step_i}")
    lines = [
        f"{step['why']}",
        f"**Start with:** {step['first_task']}",
        f"**Done when:** {step['done_when']}",
    ]
    resource = load_resources().get(step.get("resource", ""))
    if resource:  # name, link and phone come from resources/resources.csv, never from AI
        phone = f" · {resource.phone}" if resource.phone else ""
        lines.append(f"**Where:** [{resource.name}]({resource.url}){phone}")
    st.markdown("  \n".join(lines))


def show_plan(plan: dict) -> None:
    st.markdown(plan["intro"])
    for i, stage in enumerate(plan["stages"]):
        st.markdown(f"#### {stage['days']}: {stage['focus']}")
        for j, step in enumerate(stage["steps"]):
            show_step(i, j, step)
        st.success(stage["milestone"])
    show_sources(state.plan_sources)
    st.caption("Links and phone numbers come from official government pages, checked by Second Act. "
               "Tick steps off as you go; your ticks stay in this browser tab only.")
    st.markdown(plan["check_in"])


st.subheader("Your 90-day plan")
if state.plan is None:
    st.write("A step-by-step plan for the next three months, built from your answers and official Ontario and Canada sources.")
    if st.button("Make my 90-day plan", type="primary"):
        with st.spinner("Building your plan from official sources..."):
            make_plan()
        st.rerun()
else:
    show_plan(state.plan)
    with st.form("update_plan", clear_on_submit=True):
        change = st.text_area("Something changed? Tell me and I'll update your plan.",
                              placeholder="For example: I found part-time childcare, so I can work mornings.")
        if st.form_submit_button("Update my plan") and change.strip():
            state.plan_changes.append(change.strip())
            with st.spinner("Updating your plan..."):
                make_plan()
            st.rerun()

st.divider()
st.subheader("Ask me anything")

for msg in state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        show_sources(msg.get("sources", []))
        show_referrals(msg.get("referrals", False))

if prompt := st.chat_input("Ask me anything about getting back to work"):
    earlier = [m["content"] for m in state.messages if m["role"] == "user"]
    state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 1. Rewrite: a small fast model turns her words into official words
    #    ("mat leave" -> "pregnancy leave parental leave"). See rag/rewrite.py.
    rewrite = None
    rw = SETTINGS.get("rewrite", {})
    if rw.get("enabled"):
        with timed() as t:
            rewrite, rw_response, rw_error = rewrite_query(
                client, prompt, earlier, rw["model"], rw["max_tokens"]
            )
        log_claude_call(state.session_id, rw["model"], t.ms, response=rw_response, error=rw_error)

    # 2. Retrieve: search her words AND the rewrite, combine the two lists by
    #    rank. If the rewrite failed, this searches her words only, as before.
    #    Off-topic gate: if the rewrite says none of our sources are about her
    #    question, search nothing, so Claude says "not covered" and the app
    #    shows the official referral list (rag/referrals.py).
    index = default_index()
    query = search_query(prompt, earlier)
    off_topic = rewrite == OFF_TOPIC and rw.get("off_topic_gate", False)
    with timed() as t:
        found = [] if off_topic else fused_search(index, query, rewrite, k=SETTINGS["rag"]["passages"])
    passages = [p for p, _ in found]
    log_search(state.session_id, query, passages, t.ms, index.min_score,
               found_by=[how for _, how in found], rewritten=rewrite not in (None, OFF_TOPIC),
               off_topic=rewrite == OFF_TOPIC)

    # 3. Generate: Claude answers from those passages and cites them as [1], [2].
    with st.chat_message("assistant"):
        model = SETTINGS["model"]["name"]
        with timed() as t:  # measures how long Claude takes
            try:
                response = client.messages.create(
                    model=model,
                    max_tokens=SETTINGS["model"]["max_tokens"],
                    system=system,
                    messages=messages_for_claude(state.messages, passages),
                )
                error = None
            except anthropic.APIError as err:
                response, error = None, err
        # Tokens, time, cost (or the kind of error). Never her message or the reply.
        log_claude_call(state.session_id, model, t.ms, response=response, error=error)
        if error is None:
            reply = "".join(b.text for b in response.content if b.type == "text")
        else:
            reply = f"Sorry, something went wrong talking to Claude: {error}"
        st.markdown(reply)
        # 4. Show only the sources the answer actually cited.
        sources = source_rows(cited_sources(reply, passages)) if error is None else []
        show_sources(sources)
        # Nothing found in our sources: show the official services ourselves,
        # as fixed text, so the links and numbers can't be made up by AI.
        referrals = not passages
        show_referrals(referrals)

    state.messages.append({"role": "assistant", "content": reply, "sources": sources, "referrals": referrals})
