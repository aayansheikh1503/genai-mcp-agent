import httpx
import pytest

from agent import tools


def mock_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_get_weather_combines_geocode_and_forecast():
    def handler(req: httpx.Request):
        if "geocoding" in req.url.host:
            assert req.url.params["name"] == "Tokyo"
            return httpx.Response(200, json={"results": [{"name": "Tokyo", "country": "Japan", "latitude": 35.69, "longitude": 139.69}]})
        return httpx.Response(200, json={
            "current": {"temperature_2m": 12.5, "weather_code": 0, "wind_speed_10m": 8},
            "daily": {"time": ["2026-12-08", "2026-12-09"], "temperature_2m_min": [5, 6],
                      "temperature_2m_max": [13, 14], "precipitation_probability_max": [10, 60], "weather_code": [1, 61]},
        })

    async with mock_client(handler) as c:
        w = await tools.get_weather(c, "Tokyo", days=2)
    assert w["location"] == "Tokyo, Japan"
    assert w["current"]["condition"] == "clear sky"
    assert [d["condition"] for d in w["forecast"]] == ["mainly clear", "light rain"]


async def test_get_weather_unknown_city():
    async with mock_client(lambda r: httpx.Response(200, json={})) as c:
        with pytest.raises(tools.ToolError):
            await tools.get_weather(c, "Nowhereville")


async def test_convert_currency():
    def handler(req):
        assert req.url.params["from"] == "INR" and req.url.params["to"] == "JPY,USD"
        return httpx.Response(200, json={"date": "2026-12-07", "rates": {"JPY": 17800.0, "USD": 118.2}})

    async with mock_client(handler) as c:
        out = await tools.convert_currency(c, 10000, "inr", ["jpy", "usd", "INR"])
    assert out["converted"]["JPY"] == 17800.0


async def test_convert_currency_needs_target():
    async with mock_client(lambda r: httpx.Response(200)) as c:
        with pytest.raises(tools.ToolError):
            await tools.convert_currency(c, 1, "USD", ["usd"])


async def test_country_info():
    body = [{"name": {"common": "Japan"}, "capital": ["Tokyo"], "region": "Asia", "population": 125000000,
             "languages": {"jpn": "Japanese"}, "currencies": {"JPY": {"name": "Japanese yen"}}, "timezones": ["UTC+09:00"]}]
    async with mock_client(lambda r: httpx.Response(200, json=body)) as c:
        info = await tools.get_country_info(c, "Japan")
    assert info["currencies"] == {"JPY": "Japanese yen"} and info["capital"] == "Tokyo"


async def test_stock_quote_adds_us_suffix_and_parses_csv():
    def handler(req):
        assert req.url.params["s"] == "aapl.us"
        return httpx.Response(200, text="Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-12-04,22:00:00,240,245,239,244.5,5000000\n")

    async with mock_client(handler) as c:
        q = await tools.get_stock_quote(c, "AAPL")
    assert q["close"] == 244.5


async def test_stock_quote_missing():
    csv = "Symbol,Date,Time,Open,High,Low,Close,Volume\nXYZ.US,N/D,N/D,N/D,N/D,N/D,N/D,N/D\n"
    async with mock_client(lambda r: httpx.Response(200, text=csv)) as c:
        with pytest.raises(tools.ToolError):
            await tools.get_stock_quote(c, "xyz")
