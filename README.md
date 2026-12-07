# GenAI MCP Agent

![tests](https://github.com/aayansheikh1503/genai-mcp-agent/actions/workflows/tests.yml/badge.svg)

A travel and finance assistant where an LLM **decides which live tools to call**,
calls them through the **Model Context Protocol (MCP)**, and writes an answer grounded
in real data. Ask *"Plan a 3-day trip to Tokyo next week with a budget in INR"* and it
looks up the forecast, the exchange rate and country facts before it plans.

<!-- Add after deploying: **Live demo:** https://<your-app>.streamlit.app -->

## Architecture

```
 Streamlit chat UI ──► Agent loop (agent/client.py)
                          │  1. send question + tool schemas to the LLM
                          │  2. LLM returns tool calls
                          │  3. run them via MCP, append results, repeat (max 8 steps)
                          │  4. LLM writes the final answer
                          ▼
                    MCP client ──stdio──► MCP server (agent/mcp_server.py)
                                             ├─ get_weather       → Open-Meteo
                                             ├─ convert_currency  → Frankfurter (ECB rates)
                                             ├─ get_country_info  → REST Countries
                                             └─ get_stock_quote   → Stooq
```

- **The MCP server is standalone.** Any MCP client (Claude Desktop, Cursor, VS Code)
  can use the same tools. The agent discovers tools at runtime with `list_tools`, so
  adding a tool to the server needs no change to the agent.
- **The LLM is provider-agnostic.** The agent uses the OpenAI-compatible chat API, so it
  runs on Groq's free tier by default and also on OpenAI, Gemini or a local Ollama model.
- **It fails gracefully.** API failures and bad tool arguments come back to the LLM as
  errors it can explain, instead of crashing the app.
- **No API keys are needed for the data.** All four data sources are free public APIs.

## Run it

```bash
git clone https://github.com/aayansheikh1503/genai-mcp-agent.git
cd genai-mcp-agent
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

export LLM_API_KEY=gsk_...        # free key from https://console.groq.com/keys
streamlit run app.py              # chat UI
python -m agent.client "Is it a good week to visit Manali?"   # command line
```

Optional settings: `LLM_MODEL` (default `llama-3.3-70b-versatile`) and `LLM_BASE_URL`
(default Groq). For OpenAI, use `LLM_BASE_URL=https://api.openai.com/v1` and `LLM_MODEL=gpt-4o-mini`.

### Use the tools from Claude Desktop

Add this to `claude_desktop_config.json`:

```json
{ "mcpServers": { "travel-finance": {
    "command": "python", "args": ["-m", "agent.mcp_server"],
    "cwd": "/path/to/genai-mcp-agent" } } }
```

## Tests

```bash
pip install -r requirements-dev.txt && pytest -q
```

There are 10 tests. They cover each tool against mocked HTTP responses, the agent loop with a scripted
fake LLM (including recovery from malformed tool arguments), and a real MCP
client-server handshake over stdio that checks the advertised tool schemas.

## Project structure

```
agent/tools.py        API calls (pure async functions, unit tested)
agent/mcp_server.py   MCP server exposing the tools
agent/client.py       MCP client + LLM tool-calling loop
app.py                Streamlit chat UI showing each tool call
tests/                pytest suite
```

## Next steps

- Stream tokens to the UI
- Add flight and hotel search tools
- Cache API responses for a few minutes
