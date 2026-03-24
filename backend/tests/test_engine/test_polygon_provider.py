"""Tests for Massive/Polygon provider retry behavior."""

from datetime import datetime

import httpx
import polars as pl

from engine.data.polygon_provider import PolygonDataProvider


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict, headers: dict | None = None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}
        self.request = httpx.Request("GET", "https://api.massive.com/test")
        self.text = str(payload)

    def json(self):
        return self._payload


class _FakeClient:
    def __init__(self, responses):
        self._responses = list(responses)

    def get(self, url, params=None):
        del url, params
        return self._responses.pop(0)


def test_polygon_provider_retries_on_429(monkeypatch):
    provider = PolygonDataProvider("test-key", base_url="https://api.massive.com", max_retries=1)
    sleeps = []
    monkeypatch.setattr("engine.data.polygon_provider.time.sleep", lambda seconds: sleeps.append(seconds))

    client = _FakeClient([
        _FakeResponse(429, {"status": "ERROR", "error": "rate limit"}),
        _FakeResponse(
            200,
            {
                "results": [
                    {
                        "t": int(datetime(2025, 3, 20, 9, 30).timestamp() * 1000),
                        "o": 100.0,
                        "h": 101.0,
                        "l": 99.5,
                        "c": 100.5,
                        "v": 1000,
                    }
                ]
            },
        ),
    ])

    payload = provider._request_payload(client, "https://api.massive.com/test", {"apiKey": "test-key"})

    assert sleeps == [60.0]
    assert len(payload["results"]) == 1


def test_polygon_provider_surfaces_provider_message():
    provider = PolygonDataProvider("test-key", base_url="https://api.massive.com", max_retries=0)
    client = _FakeClient([
        _FakeResponse(403, {"status": "NOT_AUTHORIZED", "message": "Your plan doesn't include this data timeframe."}),
    ])

    try:
        provider._request_payload(client, "https://api.massive.com/test", {"apiKey": "test-key"})
    except httpx.HTTPStatusError as exc:
        assert "doesn't include this data timeframe" in str(exc)
    else:
        raise AssertionError("Expected HTTPStatusError")


def test_polygon_provider_load_reports_progress(monkeypatch):
    provider = PolygonDataProvider("test-key", base_url="https://api.massive.com", max_retries=0)
    progress_events: list[tuple[float, str]] = []

    def fake_fetch(symbol, start_date, end_date, frequency, status_callback=None):
        del start_date, end_date, frequency
        if status_callback and symbol == "MSFT":
            status_callback("Massive rate limit while loading MSFT. Retrying in 60s...")
        return pl.DataFrame(
            [
                {
                    "timestamp": datetime(2025, 3, 20, 9, 30),
                    "session_date": datetime(2025, 3, 20, 9, 30).date(),
                    "date": datetime(2025, 3, 20, 9, 30).date(),
                    "symbol": symbol,
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.5,
                    "close": 100.5,
                    "volume": 1000,
                    "adj_close": 100.5,
                    "adj_factor": 1.0,
                    "dividend": 0.0,
                    "split_factor": 1.0,
                }
            ]
        )

    monkeypatch.setattr(provider, "_fetch_symbol", fake_fetch)

    loaded = provider.load(
        ["AAPL", "MSFT"],
        datetime(2025, 3, 20, 9, 30),
        datetime(2025, 3, 20, 9, 35),
        "5m",
        progress_callback=lambda progress, message: progress_events.append((progress, message)),
    )

    assert loaded.height == 2
    assert progress_events[0][1].startswith("Fetching 5m market data from Massive for AAPL")
    assert any("rate limit while loading MSFT" in message for _, message in progress_events)
    assert progress_events[-1] == (1.0, "Fetched 2/2 symbols from Massive...")
