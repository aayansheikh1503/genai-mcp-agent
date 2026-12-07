import json
from types import SimpleNamespace as NS

from mcp import ClientSession
from mcp.client.stdio import stdio_client

from agent.client import MCPRunner, run_agent, server_params


class FakeRunner:
    def __init__(self):
        self.calls = []

    async def list_tools(self):
        return [{"type": "function", "function": {"name": "get_weather", "description": "", "parameters": {}}}]

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        return json.dumps({"current": {"temperature_c": 21}})


class FakeLLM:
    """Asks for one tool call, then answers using the tool result."""

    def __init__(self, bad_json=False):
        self.requests = []
        self.bad_json = bad_json
        self.chat = NS(completions=NS(create=self.create))

    async def create(self, **kw):
        self.requests.append(kw)
        if len(self.requests) == 1:
            args = "{not json" if self.bad_json else '{"city": "Pune"}'
            tc = NS(id="call_1", function=NS(name="get_weather", arguments=args))
            return NS(choices=[NS(message=NS(content=None, tool_calls=[tc]))])
        tool_msg = kw["messages"][-1]
        assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "call_1"
        return NS(choices=[NS(message=NS(content=f"Done: {tool_msg['content']}", tool_calls=None))])


async def test_agent_calls_tool_then_answers():
    runner, llm = FakeRunner(), FakeLLM()
    res = await run_agent("weather in Pune?", runner, llm, "test-model")
    assert runner.calls == [("get_weather", {"city": "Pune"})]
    assert "21" in res.answer and len(res.steps) == 1
    assert llm.requests[0]["tools"][0]["function"]["name"] == "get_weather"


async def test_agent_recovers_from_bad_tool_arguments():
    runner = FakeRunner()
    res = await run_agent("weather?", runner, FakeLLM(bad_json=True), "m")
    assert runner.calls == [] and "error" in res.steps[0].result


async def test_mcp_server_lists_tools_over_stdio():
    async with stdio_client(server_params()) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await MCPRunner(session).list_tools()
    names = {t["function"]["name"] for t in tools}
    assert names == {"get_weather", "convert_currency", "get_country_info", "get_stock_quote"}
    weather = next(t for t in tools if t["function"]["name"] == "get_weather")
    assert "city" in weather["function"]["parameters"]["properties"]
