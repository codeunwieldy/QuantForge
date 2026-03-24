"""Explanation API schemas."""

from uuid import UUID

from pydantic import BaseModel


class ExplanationRequest(BaseModel):
    """Request for an AI explanation of a decision trace."""
    backtest_id: UUID
    date: str  # ISO date string
    symbol: str
    timestamp: str | None = None
    trace_type: str | None = None
    action: str | None = None


class ExplanationResponse(BaseModel):
    """AI-generated explanation response."""
    backtest_id: UUID
    date: str
    symbol: str
    timestamp: str | None = None
    trace_type: str | None = None
    explanation: str
    action: str
    gates_summary: dict[str, bool]
    cached: bool = False
