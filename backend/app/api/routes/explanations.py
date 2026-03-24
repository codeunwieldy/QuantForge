"""AI explanation routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.explanation import ExplanationRequest, ExplanationResponse
from app.dependencies import get_current_user
from app.infrastructure.database import get_session
from app.models.backtest import Backtest
from app.models.user import User
from app.services.explanation_service import ExplanationService

router = APIRouter(tags=["explanations"])
explanation_service = ExplanationService()


@router.post("/", response_model=ExplanationResponse)
async def explain_trace(
    body: ExplanationRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Generate an AI explanation for a specific decision trace.

    Fetches the decision trace for the given date/symbol,
    sends it to OpenAI, and returns the explanation.
    """
    result = await session.execute(
        select(Backtest).where(Backtest.id == body.backtest_id, Backtest.user_id == user.id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Backtest not found")

    try:
        result = await explanation_service.explain_trace(
            backtest_id=str(body.backtest_id),
            date_str=body.date,
            symbol=body.symbol,
            timestamp=body.timestamp,
            trace_type=body.trace_type,
            action=body.action,
        )
        return ExplanationResponse(
            backtest_id=body.backtest_id,
            date=body.date,
            symbol=body.symbol,
            timestamp=result.get("timestamp"),
            trace_type=result.get("trace_type"),
            explanation=result["explanation"],
            action=result["action"],
            gates_summary=result["gates_summary"],
            cached=result.get("cached", False),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
