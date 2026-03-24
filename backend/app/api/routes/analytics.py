"""Analytics routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user
from app.infrastructure.database import get_session
from app.models.backtest import Backtest
from app.models.user import User
from app.services.analytics_service import AnalyticsService

router = APIRouter(tags=["analytics"])
analytics_service = AnalyticsService()


async def _verify_backtest_ownership(backtest_id: UUID, user: User, session: AsyncSession) -> None:
    """Raise 404 if the backtest doesn't exist or doesn't belong to user."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Backtest not found")


@router.get("/{backtest_id}/tearsheet")
async def get_tearsheet(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get full tear sheet metrics for a backtest."""
    await _verify_backtest_ownership(backtest_id, user, session)
    try:
        return analytics_service.get_tearsheet(str(backtest_id))
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{backtest_id}/factor")
async def get_factor_analytics(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get factor analytics (IC, quantile returns) for a backtest."""
    await _verify_backtest_ownership(backtest_id, user, session)
    try:
        return analytics_service.get_factor_analytics(str(backtest_id))
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{backtest_id}/execution")
async def get_execution_analytics(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get execution quality analytics for a backtest."""
    await _verify_backtest_ownership(backtest_id, user, session)
    try:
        return analytics_service.get_execution_analytics(str(backtest_id))
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{backtest_id}/robustness")
async def get_robustness(
    backtest_id: UUID,
    n_trials: int = Query(1, ge=1, description="Number of strategies tried (for DSR adjustment)"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get robustness analysis (DSR, PBO, Monte Carlo) for a backtest."""
    await _verify_backtest_ownership(backtest_id, user, session)
    try:
        return analytics_service.get_robustness_analysis(str(backtest_id), n_trials=n_trials)
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{backtest_id}/intraday")
async def get_intraday_research(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get intraday candidate funnel and replay analytics for a backtest."""
    await _verify_backtest_ownership(backtest_id, user, session)
    try:
        return analytics_service.get_intraday_research(str(backtest_id))
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))
