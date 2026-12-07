"""The agent: an LLM that plans, calls MCP tools, and writes the final answer.

Works with any OpenAI-compatible chat API (Groq free tier by default; also OpenAI,
Gemini's OpenAI endpoint, or a local Ollama) via LLM_BASE_URL / LLM_MODEL / LLM_API_KEY.
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SYSTEM_PROMPT = """You are a travel and finance assistant. Today is {today}.
Use the tools for any live fact (weather, exchange rates, stock prices, country facts); never invent numbers.
Call several tools if needed. If a tool returns an error, say so plainly.
For trip plans give: why the city is worth visiting, the weather, a day-by-day plan, a rough budget in the
user's currency, and practical tips. Keep answers well structured with Markdown headings."""

MAX_STEPS = 8


class ToolRunner(Protocol):
    async def list_tools(self) -> list[dict]: ...
    async def call_tool(self, name: str, args: dict) -> str: ...


@dataclass
class Step:
    tool: str
    args: dict
    result: str


@dataclass
class AgentResult:
    answer: str
    steps: list[Step] = field(default_factory=list)


def make_llm():
    from openai import AsyncOpenAI

    return AsyncOpenAI(
        base_url=os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        api_key=os.environ["LLM_API_KEY"],
    )


def default_model() -> str:
    return os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")


async def run_agent(question: str, runner: ToolRunner, llm, model: str, history: list[dict] | None = None) -> AgentResult:
    tools = await runner.list_tools()
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT.format(today=date.today())}]
    messages += history or []
    messages.append({"role": "user", "content": question})
    steps: list[Step] = []

    for _ in range(MAX_STEPS):
        resp = await llm.chat.completions.create(model=model, messages=messages, tools=tools, temperature=0.3)
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return AgentResult(msg.content or "", steps)
        messages.append({
            "role": "assistant", "content": msg.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in msg.tool_calls
            ],
        })
        for tc in msg.tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
                result = await runner.call_tool(tc.function.name, args)
            except Exception as e:  # bad JSON from the model or a failed call: let the model recover
                args, result = {}, json.dumps({"error": str(e)})
            steps.append(Step(tc.function.name, args, result))
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

    return AgentResult("I stopped after too many tool calls. Try a more specific question.", steps)


class MCPRunner:
    """Connects to the MCP server as a subprocess over stdio."""

    def __init__(self, session: ClientSession):
        self.session = session

    async def list_tools(self) -> list[dict]:
        listed = await self.session.list_tools()
        return [
            {"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": t.inputSchema}}
            for t in listed.tools
        ]

    async def call_tool(self, name: str, args: dict) -> str:
        result = await self.session.call_tool(name, args)
        return "\n".join(getattr(c, "text", "") for c in result.content)


def server_params() -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=["-m", "agent.mcp_server"], env=dict(os.environ))


async def ask(question: str, history: list[dict] | None = None) -> AgentResult:
    async with stdio_client(server_params()) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await run_agent(question, MCPRunner(session), make_llm(), default_model(), history)


if __name__ == "__main__":
    import asyncio

    q = " ".join(sys.argv[1:]) or "Plan a 3-day trip to Tokyo next week with a budget in INR"
    res = asyncio.run(ask(q))
    for s in res.steps:
        print(f"[tool] {s.tool}({s.args})")
    print("\n" + res.answer)
