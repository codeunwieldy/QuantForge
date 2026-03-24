"""Tests for effective-dated universe resolution."""

from datetime import date

from app.config import get_settings
from app.infrastructure import storage as storage_module
from app.services.universe_service import UniverseService


def test_universe_resolution_flags_fallback_bias(monkeypatch, tmp_path):
    """Any non-exact snapshot fallback should mark survivorship bias."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("UNIVERSES_DIR", str(tmp_path / "universes"))
    get_settings.cache_clear()
    storage_module._storage = None


def test_list_universes_uses_manifest_symbol_count(monkeypatch, tmp_path):
    """Listing universes should work with manifest entries that store symbol_count, not inline symbols."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("UNIVERSES_DIR", str(tmp_path / "universes"))
    get_settings.cache_clear()
    storage_module._storage = None

    service = UniverseService()
    service.store_snapshot("test_index", date(2020, 1, 2), ["AAPL", "MSFT", "NVDA"], source="test")

    universes = service.list_universes()
    test_index = next(item for item in universes if item["name"] == "test_index")

    assert test_index["latest_symbol_count"] == 3
    assert test_index["versions"] == 1
    assert test_index["latest_effective_date"] == "2020-01-02"

    get_settings.cache_clear()
    storage_module._storage = None

    service = UniverseService()
    service.store_snapshot("test_index", date(2020, 1, 2), ["AAPL", "MSFT"], source="test")

    exact = service.resolve("test_index", date(2020, 1, 2))
    fallback = service.resolve("test_index", date(2020, 1, 3))

    assert exact.survivorship_bias is False
    assert fallback.survivorship_bias is True
    assert fallback.symbols == ["AAPL", "MSFT"]

    get_settings.cache_clear()
    storage_module._storage = None
