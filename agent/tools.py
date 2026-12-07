"""Plain async functions that call free public APIs (no API keys needed).

Kept separate from the MCP server so they can be unit-tested with a mocked HTTP client.
"""
from __future__ import annotations

import csv
import io

import httpx

TIMEOUT = httpx.Timeout(10.0)

WEATHER_CODES = {
    0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers",
    81: "rain showers", 82: "violent rain showers", 95: "thunderstorm", 96: "thunderstorm with hail",
    99: "thunderstorm with hail",
}


class ToolError(Exception):
    """A problem the LLM should see and can explain to the user."""


async def geocode(client: httpx.AsyncClient, city: str) -> dict:
    r = await client.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "language": "en", "format": "json"},
    )
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        raise ToolError(f"Could not find a place called '{city}'.")
    return results[0]


async def get_weather(client: httpx.AsyncClient, city: str, days: int = 3) -> dict:
    days = max(1, min(days, 16))
    place = await geocode(client, city)
    r = await client.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": place["latitude"], "longitude": place["longitude"],
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
            "forecast_days": days, "timezone": "auto",
        },
    )
    r.raise_for_status()
    data = r.json()
    cur, daily = data["current"], data["daily"]
    return {
        "location": f"{place['name']}, {place.get('country', '')}".strip(", "),
        "latitude": place["latitude"], "longitude": place["longitude"],
        "current": {
            "temperature_c": cur["temperature_2m"],
            "condition": WEATHER_CODES.get(cur["weather_code"], "unknown"),
            "wind_kmh": cur["wind_speed_10m"],
        },
        "forecast": [
            {
                "date": daily["time"][i],
                "min_c": daily["temperature_2m_min"][i],
                "max_c": daily["temperature_2m_max"][i],
                "rain_chance_pct": daily["precipitation_probability_max"][i],
                "condition": WEATHER_CODES.get(daily["weather_code"][i], "unknown"),
            }
            for i in range(len(daily["time"]))
        ],
    }


async def convert_currency(client: httpx.AsyncClient, amount: float, from_currency: str, to_currencies: list[str]) -> dict:
    base = from_currency.upper()
    targets = [c.upper() for c in to_currencies if c.upper() != base]
    if not targets:
        raise ToolError("Give at least one target currency different from the source currency.")
    r = await client.get(
        "https://api.frankfurter.app/latest",
        params={"amount": amount, "from": base, "to": ",".join(targets)},
    )
    if r.status_code == 404:
        raise ToolError(f"Unknown currency code in {base} -> {targets}. Use ISO codes like USD, INR, JPY.")
    r.raise_for_status()
    data = r.json()
    return {"amount": amount, "from": base, "date": data["date"], "converted": data["rates"]}


async def get_country_info(client: httpx.AsyncClient, country: str) -> dict:
    r = await client.get(
        f"https://restcountries.com/v3.1/name/{country}",
        params={"fields": "name,capital,currencies,population,region,timezones,languages"},
    )
    if r.status_code == 404:
        raise ToolError(f"Could not find a country called '{country}'.")
    r.raise_for_status()
    c = r.json()[0]
    return {
        "name": c["name"]["common"],
        "capital": (c.get("capital") or [None])[0],
        "region": c.get("region"),
        "population": c.get("population"),
        "languages": sorted((c.get("languages") or {}).values()),
        "currencies": {code: v.get("name") for code, v in (c.get("currencies") or {}).items()},
        "timezones": c.get("timezones", []),
    }


async def get_stock_quote(client: httpx.AsyncClient, symbol: str) -> dict:
    """Latest daily quote from Stooq. US tickers use a .us suffix (AAPL -> aapl.us); indices like ^nkx, ^spx."""
    s = symbol.lower().strip()
    if "." not in s and not s.startswith("^"):
        s += ".us"
    r = await client.get("https://stooq.com/q/l/", params={"s": s, "f": "sd2t2ohlcv", "h": "", "e": "csv"})
    r.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(r.text)))
    if not rows or rows[0].get("Close") in (None, "", "N/D"):
        raise ToolError(f"No quote found for '{symbol}'. Use a US ticker like AAPL or an index like ^nkx (Nikkei 225).")
    row = rows[0]
    return {
        "symbol": row["Symbol"], "date": row["Date"], "time": row["Time"],
        "open": float(row["Open"]), "high": float(row["High"]), "low": float(row["Low"]),
        "close": float(row["Close"]), "volume": row.get("Volume"),
    }
