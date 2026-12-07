"""MCP server exposing travel and finance tools. Run: python -m agent.mcp_server

Any MCP client (this project's agent, Claude Desktop, Cursor, ...) can connect over stdio.
"""
from __future__ import annotations

import httpx
from mcp.server.fastmcp import FastMCP

from . import tools

mcp = FastMCP("travel-finance-tools")


async def _call(fn, *args):
    async with httpx.AsyncClient(timeout=tools.TIMEOUT, follow_redirects=True) as client:
        try:
            return await fn(client, *args)
        except tools.ToolError as e:
            return {"error": str(e)}
        except httpx.HTTPError as e:
            return {"error": f"Upstream API failed: {e}"}


@mcp.tool()
async def get_weather(city: str, days: int = 3) -> dict:
    """Current weather and a daily forecast (up to 16 days) for a city."""
    return await _call(tools.get_weather, city, days)


@mcp.tool()
async def convert_currency(amount: float, from_currency: str, to_currencies: list[str]) -> dict:
    """Convert an amount between currencies using ECB reference rates. Use ISO codes (USD, INR, JPY)."""
    return await _call(tools.convert_currency, amount, from_currency, to_currencies)


@mcp.tool()
async def get_country_info(country: str) -> dict:
    """Capital, currency, population, languages, region and time zones for a country."""
    return await _call(tools.get_country_info, country)


@mcp.tool()
async def get_stock_quote(symbol: str) -> dict:
    """Latest daily price for a US stock ticker (e.g. AAPL) or index (^spx S&P 500, ^nkx Nikkei 225, ^dji Dow)."""
    return await _call(tools.get_stock_quote, symbol)


if __name__ == "__main__":
    mcp.run()
