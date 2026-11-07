"""Second Act: hello-world version.

A simple chat that sends messages to Claude with our system prompt.
Later steps add intake, sources with citations, the 90-day plan and the trust panel.
"""

import tomllib
from pathlib import Path

import anthropic
import streamlit as st

ROOT = Path(__file__).parent
SETTINGS = tomllib.loads((ROOT / "settings.toml").read_text())
SYSTEM_PROMPT = (ROOT / "prompts" / "system.md").read_text()

st.set_page_config(page_title=SETTINGS["app"]["title"], page_icon="🌱")
st.title(SETTINGS["app"]["title"])
st.caption("General information only, not legal, financial or immigration advice.")

try:
    api_key = st.secrets["ANTHROPIC_API_KEY"]
except Exception:
    api_key = None

if not api_key:
    st.warning(
        "No API key found. Copy `.streamlit/secrets.toml.example` to "
        "`.streamlit/secrets.toml` and paste your Claude API key into it."
    )
    st.stop()

client = anthropic.Anthropic(api_key=api_key)

# Conversation history lives only in this browser session.
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Tell me a little about where you are right now"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            response = client.messages.create(
                model=SETTINGS["model"]["name"],
                max_tokens=SETTINGS["model"]["max_tokens"],
                temperature=SETTINGS["model"]["temperature"],
                system=SYSTEM_PROMPT,
                messages=st.session_state.messages,
            )
            reply = "".join(b.text for b in response.content if b.type == "text")
        except anthropic.APIError as err:
            reply = f"Sorry, something went wrong talking to Claude: {err}"
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
