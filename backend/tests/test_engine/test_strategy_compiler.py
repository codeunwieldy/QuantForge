"""Tests for strategy compilation."""

from engine.strategy.compiler import StrategyCompiler


def test_compile_allows_documented_engine_imports():
    compiler = StrategyCompiler()
    source = """
from engine.strategy.ir import BaseStrategy, SignalFrame, StrategyData

class ImportedStrategy(BaseStrategy):
    warmup_period: int = 1

    def generate_signals(self, data: StrategyData) -> SignalFrame:
        return SignalFrame(signal={data.symbol: 0.0})
"""

    result = compiler.compile(source, "python")

    assert result.success is True
    assert result.strategy is not None
    assert result.errors == []


def test_compile_rejects_blocked_imports():
    compiler = StrategyCompiler()
    source = """
import os

from engine.strategy.ir import BaseStrategy, SignalFrame, StrategyData

class BadStrategy(BaseStrategy):
    warmup_period: int = 1

    def generate_signals(self, data: StrategyData) -> SignalFrame:
        return SignalFrame(signal={data.symbol: 0.0})
"""

    result = compiler.compile(source, "python")

    assert result.success is False
    assert any("Import of 'os' is not allowed" in error for error in result.errors)


def test_compile_allows_opening_long_template_import():
    compiler = StrategyCompiler()
    source = """
from engine.strategy.opening_long import OpeningLong5mNasdaq100

class OpeningLong5mNasdaq100Strategy(OpeningLong5mNasdaq100):
    ranking_top_n: int = 10
"""

    result = compiler.compile(source, "python")

    assert result.success is True
    assert result.strategy is not None
    assert result.ir is not None
    assert result.ir["supports_trade_plans"] is True
