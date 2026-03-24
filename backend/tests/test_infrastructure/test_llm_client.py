"""Tests for the OpenAI-backed explanation client."""

from types import SimpleNamespace

import pytest

from app.core.exceptions import ExplanationError
from app.infrastructure.llm_client import LLMClient


def test_client_requires_openai_api_key():
    client = object.__new__(LLMClient)
    client._client = None
    client.settings = SimpleNamespace(openai_api_key=None)

    with pytest.raises(ExplanationError, match="OPENAI_API_KEY is not configured"):
        _ = client.client


def test_gpt54_prompt_stays_grounded_and_compact():
    client = object.__new__(LLMClient)
    client._client = None
    client.settings = SimpleNamespace()
    trace = {
        "symbol": "AAPL",
        "date": "2020-01-02",
        "bar_open": 100.0,
        "bar_high": 102.0,
        "bar_low": 99.5,
        "bar_close": 101.25,
        "bar_volume": 1500000,
        "indicators": {"rsi_14": 63.25, "sma_20": 98.75},
        "gates": [
            {"gate_name": "warmup", "passed": True, "reason": "enough history"},
            {
                "gate_name": "risk_gate",
                "passed": False,
                "reason": "max position reached",
                "value": 0.12,
                "threshold": 0.10,
            },
        ],
        "order": {
            "action": "hold",
            "quantity": 0,
            "price": 101.25,
            "fill_price": None,
            "slippage": 0,
            "commission": 0,
            "blocked_by": "risk_gate",
        },
        "portfolio_state": {"cash": 900000.0, "gross_exposure": 100000.0},
        "metadata": {"reason": "blocked"},
    }
    instructions = client._build_instructions(trace)
    prompt = client._build_input(
        trace
    )

    assert "Use only the provided decision trace." in instructions
    assert "say that it is missing instead of guessing" in instructions
    assert "## Decision" in instructions
    assert "exactly 3 or 4 concise bullets" in instructions
    assert "Do not add a concluding paragraph or recap" in instructions
    assert "Symbol: AAPL" in prompt
    assert "Gate results:" in prompt
    assert "[FAIL] risk_gate: max position reached" in prompt
    assert "Blocked By: risk_gate" in prompt
    assert 'Trace metadata:' in prompt


def test_sell_explanations_use_exit_focused_instructions():
    client = object.__new__(LLMClient)
    client._client = None
    client.settings = SimpleNamespace()

    instructions = client._build_instructions(
        {
            "trace_type": "exit",
            "order": {"action": "sell"},
        }
    )
    prompt = client._build_input(
        {
            "symbol": "INTC",
            "date": "2025-02-13",
            "trace_type": "exit",
            "bar_open": 24.0,
            "bar_high": 24.3,
            "bar_low": 23.9,
            "bar_close": 24.1,
            "bar_volume": 900000,
            "indicators": {},
            "gates": [{"gate_name": "primary", "passed": True, "reason": "Exited via primary"}],
            "order": {
                "action": "sell",
                "quantity": 58,
                "price": 24.1,
                "fill_price": 24.08,
                "slippage": 0.02,
                "commission": 0.29,
            },
            "portfolio_state": {"cash": 1000000.0},
            "metadata": {"reason": "primary"},
        }
    )

    assert "explaining one exit trace" in instructions
    assert "Focus on why the position was exited now" in instructions
    assert "Do not describe the sell as a fresh bearish entry" in instructions
    assert "Trace type: exit" in prompt
    assert '"reason": "primary"' in prompt
