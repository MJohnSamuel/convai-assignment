"""Streamlit chat UI for the Harvest Crew Planning Assistant.

Owner: Member 4.   Run:  streamlit run streamlit_app.py

The sidebar shows the live task state (the "notebook" kept outside the
model), the plan revision history and per-turn runtime metadata, so the
video demo can show context carry-over and corrections as they happen.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from harvest_assistant import config
from harvest_assistant.app.assistant import HarvestAssistant

st.set_page_config(page_title="Harvest Crew Planner", page_icon="🌾", layout="wide")


@st.cache_resource
def get_bot(mode: str) -> HarvestAssistant:
    return HarvestAssistant(nlu_mode=mode)


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Harvest Crew Planner")
    default_mode = config.NLU_MODE if config.NLU_MODE in ("rules", "llm", "hybrid") else "rules"
    mode = st.selectbox("NLU mode", ["hybrid", "llm", "rules"], index=["hybrid", "llm", "rules"].index(default_mode),
                        help="hybrid = Groq LLM with rule-based fallback and gap-filling")
    bot = get_bot(mode)
    st.caption(f"Active NLU: **{bot.nlu.name}**" + (f" · model `{config.GROQ_MODEL}`" if bot.nlu.llm else " (no GROQ_API_KEY found)"))

    if "session_id" not in st.session_state:
        st.session_state.session_id = bot.start().session_id
        st.session_state.messages = [{"role": "assistant", "content": bot.greeting()}]
        st.session_state.plan = None

    resume = st.text_input("Resume session id", placeholder="e.g. 3f9a1c2b")
    c1, c2 = st.columns(2)
    if c1.button("New session"):
        st.session_state.session_id = bot.start().session_id
        st.session_state.messages = [{"role": "assistant", "content": bot.greeting()}]
        st.session_state.plan = None
        st.rerun()
    if c2.button("Resume") and resume.strip():
        state = bot.store.load(resume.strip())
        if state:
            st.session_state.session_id = state.session_id
            st.session_state.messages = [{"role": h["role"], "content": h["content"]} for h in state.history]
            st.session_state.plan = None
            st.rerun()
        else:
            st.error("Session not found")

    st.caption(f"Session: `{st.session_state.session_id}`")
    state = bot.store.load(st.session_state.session_id)
    st.subheader("Task state")
    if state:
        summary = state.summary()
        st.json(summary if summary else {"status": "empty"}, expanded=True)
        if state.expected_slot:
            st.caption(f"Waiting for: **{state.expected_slot}**")
        if state.revisions:
            st.subheader("Plan revisions")
            st.dataframe(pd.DataFrame(state.revisions)[["version", "trigger", "crew", "finish"]],
                         hide_index=True)
    with st.expander("Turn log (runtime metadata)"):
        turns = bot.store.turns(st.session_state.session_id)
        if turns:
            df = pd.DataFrame(turns)[["turn_no", "intent", "nlu_source", "events", "nlu_latency_ms",
                                      "total_latency_ms", "prompt_tokens", "completion_tokens"]]
            st.dataframe(df, hide_index=True)

# ------------------------------------------------------------------- chat
st.title("🌾 Harvest Crew Planning Assistant")
st.caption("Estimates crew size and harvest time from sample work rates, and replans when area or availability "
           "changes. All data is synthetic.")

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

if prompt := st.chat_input("e.g. 30 acres of wheat in 5 days"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Planning..."):
            reply = bot.handle(st.session_state.session_id, prompt)
        st.markdown(reply.text)
        nlu = reply.output.nlu if reply.output and reply.output.nlu else None
        if nlu:
            st.caption(f"intent: `{nlu.intent}` · NLU: `{nlu.source}` · {reply.latency_ms:.0f} ms")
    st.session_state.messages.append({"role": "assistant", "content": reply.text})
    if reply.output and reply.output.plan:
        st.session_state.plan = reply.output.plan
    st.rerun()

plan = st.session_state.get("plan")
if plan is not None:
    with st.expander("Latest plan: day-by-day chart", expanded=False):
        df = pd.DataFrame(plan.schedule_rows())
        st.bar_chart(df.set_index("date")[["acres_done"]])
        st.dataframe(df, hide_index=True)
