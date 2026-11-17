"""Second Act: the developer dashboard (for you, not for her).

Run it in a second terminal while the app is running, or any time after:

    streamlit run dev_dashboard.py --server.port 8502

It reads the event log (logs/events.jsonl) that the app writes and turns it
into numbers and charts. Nothing here is part of the app she sees, and it is
never deployed. Click "Refresh" after using the app to see new events.
"""

import pandas as pd
import streamlit as st

from intake.questions import QUESTIONS
from observability.events import OBS, log_file, read_events

st.set_page_config(page_title="Second Act: dev dashboard", page_icon="🔎", layout="wide")
st.title("Developer dashboard")
st.caption(f"Reading {log_file()}. Only what happened is logged, never what she typed.")
if OBS.get("log_question_text"):
    st.warning("log_question_text is ON: question words are being saved. Use made-up personas only.")
st.button("Refresh")

events = read_events()
if not events:
    st.info("No events yet. Run the app (streamlit run app.py), click through the intake, then refresh.")
    st.stop()

df = pd.DataFrame(events)


def of(kind: str) -> pd.DataFrame:
    return df[df["event"] == kind]


# ---- 1. User flow: how far people get ----
st.header("1. User flow")
starts, confirmed = of("session_start"), of("intake_confirmed")
answers = of("intake_answer")
c = st.columns(5)
c[0].metric("Visits", starts["session"].nunique())
c[1].metric("Finished the intake", confirmed["session"].nunique())
c[2].metric("Answers changed from the summary", int(answers["changed"].sum()) if len(answers) else 0)
c[3].metric("\"I'd rather not say\"", int(answers["rather_not_say"].sum()) if len(answers) else 0)
c[4].metric("Addresses refused (privacy rule)", len(of("intake_refused")))

if len(answers):
    order = [q.key for q in QUESTIONS if not q.is_fact]
    reached = answers.groupby("question")["session"].nunique().reindex(order).dropna()
    # Numbered labels keep the bars in intake order (charts sort labels A to Z).
    reached.index = [f"{order.index(k) + 1:02d} {k}" for k in reached.index]
    st.subheader("Visits that answered each question, in intake order")
    st.caption("A sharp drop means people stop at that question.")
    st.bar_chart(reached)

# ---- 2. Search quality (RAG) ----
st.header("2. Search (RAG)")
searches = of("search")
if len(searches):
    c = st.columns(4)
    c[0].metric("Searches", len(searches))
    c[1].metric("Answered \"not covered\"", f"{searches['not_covered'].mean():.0%}")
    c[2].metric("Average top score", f"{searches['top_score'].dropna().mean():.1f}")
    c[3].metric("Average search time", f"{searches['ms'].mean():.0f} ms")
    found = [r["source_id"] for rs in searches["results"] for r in rs]
    st.subheader("Sources the search used most")
    st.bar_chart(pd.Series(found).value_counts())
else:
    st.caption("No searches logged yet. They start once cited answers are wired into the chat.")

# ---- 3. Claude calls: time, tokens, cost, errors ----
st.header("3. Claude calls")
calls, errors = of("claude_call"), of("claude_error")
if len(calls) or len(errors):
    c = st.columns(5)
    c[0].metric("Calls", len(calls))
    c[1].metric("Errors", len(errors))
    c[2].metric("Average time", f"{calls['ms'].mean() / 1000:.1f} s" if len(calls) else "–")
    c[3].metric("Average tokens out", f"{calls['output_tokens'].mean():.0f}" if len(calls) else "–")
    c[4].metric("Total cost", f"${calls['cost_usd'].sum():.4f}" if len(calls) else "–")
    if len(errors):
        st.subheader("Errors by type")
        st.bar_chart(errors["error_type"].value_counts())
else:
    st.caption("No Claude calls yet. They appear once the API key is added.")

# ---- 4. Problems ----
st.header("4. Problems to look at")
problems = df[df["event"].isin(["fact_missing", "claude_error"])]
if len(problems):
    st.dataframe(problems.dropna(axis=1, how="all"), hide_index=True)
else:
    st.success("No problems logged.")

# ---- 5. Raw log ----
with st.expander("Latest 100 events (raw)"):
    st.dataframe(df.tail(100).iloc[::-1].dropna(axis=1, how="all"), hide_index=True)
