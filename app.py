"""Streamlit chat UI for the GenAI MCP agent."""
import asyncio
import json
import os

import streamlit as st

st.set_page_config(page_title="GenAI MCP Agent", page_icon="🌍", layout="wide")

# On Streamlit Cloud the key lives in st.secrets; locally it can be an env var.
for key in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL"):
    if key not in os.environ:
        try:
            if key in st.secrets:
                os.environ[key] = st.secrets[key]
        except FileNotFoundError:
            pass

from agent.client import ask, default_model  # noqa: E402

EXAMPLES = {
    "✈️ Trip planner": "Plan a 3-day trip to Tokyo next week. Include the weather forecast and a budget in INR.",
    "💱 Currency & markets": "What currency does Japan use, how much is 10,000 INR in it, and how is the Nikkei 225 doing?",
    "🌦 Compare cities": "Compare the weather in Goa and Manali for the next 5 days. Which is better for a beach trip?",
}

st.title("🌍 GenAI MCP Agent")
st.caption(
    f"An LLM ({default_model()}) that calls live tools through the Model Context Protocol: "
    "weather, currency conversion, country facts and stock quotes."
)

with st.sidebar:
    st.header("Try an example")
    for label, prompt in EXAMPLES.items():
        if st.button(label, use_container_width=True):
            st.session_state.pending = prompt
    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []
    st.divider()
    st.markdown("**MCP tools**\n- `get_weather`\n- `convert_currency`\n- `get_country_info`\n- `get_stock_quote`")

if not os.getenv("LLM_API_KEY"):
    st.error("Set LLM_API_KEY (a free Groq key works) as an environment variable or in Streamlit secrets.")
    st.stop()

st.session_state.setdefault("messages", [])
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

prompt = st.chat_input("Ask about a trip, a currency or a stock...") or st.session_state.pop("pending", None)
if prompt:
    history = list(st.session_state.messages[-6:])
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.status("Thinking and calling tools...", expanded=False) as status:
            try:
                result = asyncio.run(ask(prompt, history))
            except Exception as e:
                status.update(label="Failed", state="error")
                st.error(f"Agent error: {e}")
                st.stop()
            for s in result.steps:
                st.markdown(f"**{s.tool}** `{json.dumps(s.args)}`")
                st.code(s.result[:1500], language="json")
            status.update(label=f"Used {len(result.steps)} tool call(s)", state="complete")
        st.markdown(result.answer)
    st.session_state.messages.append({"role": "assistant", "content": result.answer})
