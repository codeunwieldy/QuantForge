"""Backtest management routes."""

import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.backtest import (
    BacktestConfig,
    BacktestListItem,
    BacktestResponse,
    BacktestResultsResponse,
    BacktestRunRequest,
    DecisionTraceRecord,
    TradeDetailResponse,
    TradeRecord,
)
from app.api.schemas.common import PaginatedResponse
from app.dependencies import get_current_user
from app.infrastructure.database import get_session
from app.infrastructure.storage import get_storage
from app.models.backtest import Backtest
from app.models.strategy import Strategy
from app.models.user import User
from app.services.analytics_service import recompute_period_metrics_from_equity_curve, sanitize_json_payload
from app.services.backtest_control_service import BacktestControlService
from app.services.trade_detail_service import TradeDetailService
from engine.trace.trace_writer import TraceWriter
from engine.types import BacktestConfig as EngineBacktestConfig

router = APIRouter(tags=["backtests"])
backtest_control_service = BacktestControlService()
trade_detail_service = TradeDetailService()


def _enqueue_backtest(
    backtest_id: str,
    config: dict,
    source_code: str,
    source_type: str,
    engine: str,
) -> str | None:
    from app.core.logging import get_logger
    from workers.tasks import run_backtest_task

    async_result = run_backtest_task.delay(
        backtest_id,
        config,
        source_code,
        source_type,
        engine,
    )
    task_id = getattr(async_result, "id", None)
    if task_id:
        try:
            backtest_control_service.register_task_sync(backtest_id, task_id)
        except Exception as exc:
            get_logger("backtests").error(
                "backtest_task_registration_failed",
                backtest_id=backtest_id,
                task_id=task_id,
                error=str(exc),
            )
    return task_id


async def _reconcile_orphaned_backtest(backtest: Backtest) -> bool:
    if backtest.status not in {"pending", "running", "cancelling"}:
        return False

    try:
        task_id = backtest_control_service.get_task_id_sync(str(backtest.id))
    except Exception:
        return False
    if task_id:
        return False

    if backtest.status == "cancelling":
        backtest.status = "cancelled"
        backtest.error_message = "Backtest cancelled by user."
        event_payload = {"type": "cancelled", "message": backtest.error_message}
    elif backtest.status == "running":
        backtest.status = "failed"
        backtest.error_message = "Backtest worker stopped unexpectedly before the run finished."
        event_payload = {"type": "error", "message": backtest.error_message}
    else:
        backtest.status = "failed"
        backtest.error_message = "Backtest worker did not start. Please retry the run."
        event_payload = {"type": "error", "message": backtest.error_message}

    backtest.completed_at = datetime.now(timezone.utc)
    try:
        backtest_control_service.publish_event_sync(
            str(backtest.id),
            event_payload,
        )
    except Exception:
        pass
    try:
        await backtest_control_service.clear(str(backtest.id))
    except Exception:
        pass
    return True


@router.post("/run", response_model=BacktestResponse, status_code=status.HTTP_202_ACCEPTED)
async def run_backtest(
    body: BacktestRunRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Submit a backtest job for execution."""
    # Verify strategy exists
    result = await session.execute(
        select(Strategy).where(Strategy.id == body.strategy_id, Strategy.user_id == user.id)
    )
    strategy = result.scalar_one_or_none()
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")

    # Create backtest record
    backtest = Backtest(
        user_id=user.id,
        strategy_id=body.strategy_id,
        snapshot_id=body.snapshot_id,
        engine=body.engine,
        config=body.config.model_dump(mode="json"),
        status="pending",
    )
    session.add(backtest)
    await session.flush()

    # Submit Celery task
    try:
        _enqueue_backtest(
            str(backtest.id),
            backtest.config,
            strategy.source_code,
            strategy.source_type,
            backtest.engine,
        )
    except Exception as celery_exc:
        from app.core.logging import get_logger
        get_logger("backtests").error(
            "celery_dispatch_failed",
            backtest_id=str(backtest.id),
            error=str(celery_exc),
        )
        backtest.status = "failed"
        await session.flush()

    return BacktestResponse.model_validate(backtest)


@router.get("/", response_model=PaginatedResponse[BacktestListItem])
async def list_backtests(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    strategy_id: UUID | None = None,
    status_filter: str | None = Query(None, alias="status"),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List backtests with optional filtering."""
    offset = (page - 1) * page_size

    query = select(Backtest).where(Backtest.user_id == user.id)
    count_query = select(func.count(Backtest.id)).where(Backtest.user_id == user.id)

    if strategy_id:
        query = query.where(Backtest.strategy_id == strategy_id)
        count_query = count_query.where(Backtest.strategy_id == strategy_id)

    if status_filter:
        query = query.where(Backtest.status == status_filter)
        count_query = count_query.where(Backtest.status == status_filter)

    total = (await session.execute(count_query)).scalar() or 0

    result = await session.execute(
        query.order_by(Backtest.created_at.desc()).offset(offset).limit(page_size)
    )
    backtests = result.scalars().all()

    items = []
    for bt in backtests:
        await _reconcile_orphaned_backtest(bt)
        item = BacktestListItem(
            id=bt.id,
            strategy_id=bt.strategy_id,
            engine=bt.engine,
            status=bt.status,
            progress=bt.progress,
            created_at=bt.created_at,
            completed_at=bt.completed_at,
        )
        items.append(item)

    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.get("/{backtest_id}", response_model=BacktestResponse)
async def get_backtest(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get a backtest by ID."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)
    return BacktestResponse.model_validate(backtest)


@router.get("/{backtest_id}/results")
async def get_backtest_results(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get full backtest results including metrics and equity curve."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    if backtest.status != "completed":
        raise HTTPException(status_code=400, detail=f"Backtest is {backtest.status}, not completed")

    storage = get_storage()
    try:
        metrics = storage.read_results_metrics(str(backtest_id))
        portfolio_df = storage.read_results_portfolio(str(backtest_id))

        equity_curve = []
        if not portfolio_df.is_empty():
            for row in portfolio_df.iter_rows(named=True):
                equity_curve.append({
                    "date": str(row.get("date", "")),
                    "timestamp": str(row.get("timestamp", "")) if row.get("timestamp") is not None else None,
                    "equity": row.get("total_value", row.get("equity", 0)),
                })

        metrics = recompute_period_metrics_from_equity_curve(metrics, equity_curve)

        monthly = metrics.get("monthly_returns", [])
        drawdown = metrics.get("drawdown_series", [])

        return sanitize_json_payload({
            "backtest_id": str(backtest_id),
            "metrics": metrics,
            "equity_curve": equity_curve,
            "monthly_returns": monthly,
            "drawdown_series": drawdown,
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load results: {str(e)}")


@router.get("/{backtest_id}/traces")
async def get_backtest_traces(
    backtest_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    symbol: str | None = None,
    action: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get paginated decision traces for a backtest."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    storage = get_storage()
    try:
        import polars as pl
        traces_df = storage.read_results_traces(str(backtest_id))

        # Apply filters
        if symbol:
            traces_df = traces_df.filter(pl.col("symbol") == symbol.upper())
        if action:
            traces_df = traces_df.filter(pl.col("action") == action)
        if date_from:
            from datetime import date
            traces_df = traces_df.filter(pl.col("date") >= date.fromisoformat(date_from))
        if date_to:
            from datetime import date
            traces_df = traces_df.filter(pl.col("date") <= date.fromisoformat(date_to))

        total = len(traces_df)
        offset = (page - 1) * page_size
        page_df = traces_df.slice(offset, page_size)

        items = []
        for row in page_df.iter_rows(named=True):
            parsed = TraceWriter.parse_trace_row(row)
            gates = parsed.get("gates", [])
            items.append({
                "trace_id": str(row.get("timestamp_ns") or f"{offset + len(items)}"),
                "date": str(row.get("date", "")),
                "timestamp": str(row.get("timestamp", "")) if row.get("timestamp") is not None else None,
                "trace_type": row.get("trace_type", "decision"),
                "symbol": row.get("symbol", ""),
                "action": row.get("action", ""),
                "signal_value": row.get("signal_value"),
                "gates_passed": row.get("gates_passed", 0),
                "gates_failed": row.get("gates_failed", 0),
                "gates": gates,
                "fill_price": row.get("fill_price"),
                "indicators": parsed.get("indicators", {}),
                "portfolio_state": parsed.get("portfolio_state", {}),
                "bar_open": row.get("bar_open", 0),
                "bar_high": row.get("bar_high", 0),
                "bar_low": row.get("bar_low", 0),
                "bar_close": row.get("bar_close", 0),
                "bar_volume": row.get("bar_volume", 0),
                "metadata": parsed.get("metadata", {}),
            })

        return sanitize_json_payload({
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load traces: {str(e)}")


@router.get("/{backtest_id}/trades")
async def get_backtest_trades(
    backtest_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get trade list for a backtest."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    storage = get_storage()
    try:
        return trade_detail_service.list_trades(str(backtest_id), page, page_size)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load trades: {str(e)}")


@router.get("/{backtest_id}/trades/{trade_id}", response_model=TradeRecord)
async def get_backtest_trade(
    backtest_id: UUID,
    trade_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get a single trade summary for a backtest."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    try:
        return trade_detail_service.get_trade_summary(str(backtest_id), trade_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load trade: {str(exc)}") from exc


@router.get("/{backtest_id}/trades/{trade_id}/detail", response_model=TradeDetailResponse)
async def get_backtest_trade_detail(
    backtest_id: UUID,
    trade_id: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get chart-ready detail for a single trade."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    try:
        config = EngineBacktestConfig.from_dict(backtest.config)
        return trade_detail_service.build_trade_detail(str(backtest_id), trade_id, config)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to build trade detail: {str(exc)}") from exc


@router.post("/{backtest_id}/cancel", response_model=BacktestResponse, status_code=status.HTTP_202_ACCEPTED)
async def cancel_backtest(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Request cooperative cancellation for a pending or running backtest."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    if backtest.status in {"completed", "failed", "cancelled"}:
        raise HTTPException(
            status_code=409,
            detail=f"Backtest is already {backtest.status}. Only pending or running backtests can be cancelled.",
        )

    if backtest.status != "cancelling":
        backtest.status = "cancelling"
        backtest.error_message = "Cancellation requested."

    await session.commit()
    await session.refresh(backtest)
    await backtest_control_service.request_cancel(str(backtest_id))
    return BacktestResponse.model_validate(backtest)


@router.delete("/{backtest_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_backtest(
    backtest_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Delete a terminal backtest and its stored artifacts."""
    result = await session.execute(
        select(Backtest).where(Backtest.id == backtest_id, Backtest.user_id == user.id)
    )
    backtest = result.scalar_one_or_none()
    if backtest is None:
        raise HTTPException(status_code=404, detail="Backtest not found")
    await _reconcile_orphaned_backtest(backtest)

    if backtest.status in {"pending", "running", "cancelling"}:
        raise HTTPException(
            status_code=409,
            detail=f"Backtest is {backtest.status}. Cancel it first before deleting it.",
        )

    storage = get_storage()
    storage.delete_results(str(backtest_id))
    await session.delete(backtest)

    await session.commit()
    await backtest_control_service.clear(str(backtest_id))
