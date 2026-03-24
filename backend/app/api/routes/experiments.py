"""Experiment routes for parameter sweeps and walk-forward optimization."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user
from app.infrastructure.database import get_session
from app.models.experiment import Experiment
from app.models.user import User
from app.services.experiment_service import ExperimentService

router = APIRouter(tags=["experiments"])
experiment_service = ExperimentService()


class SweepRequest(BaseModel):
    strategy_id: UUID
    name: str = "Parameter Sweep"
    param_grid: dict[str, list[Any]]
    backtest_config: dict[str, Any]


class WalkForwardRequest(BaseModel):
    strategy_id: UUID
    name: str = "Walk-Forward Analysis"
    n_splits: int = Field(default=5, ge=2, le=20)
    backtest_config: dict[str, Any]
    param_grid: dict[str, list[Any]] | None = None


class ExperimentResponse(BaseModel):
    id: str
    strategy_id: str
    name: str
    experiment_type: str
    status: str
    config: dict[str, Any]
    results: dict[str, Any] | None
    created_at: str

    model_config = ConfigDict(from_attributes=True)


@router.post("/sweep", response_model=ExperimentResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_sweep(
    body: SweepRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Create and submit a parameter sweep experiment."""
    experiment = await experiment_service.create_sweep(
        user_id=user.id,
        strategy_id=body.strategy_id,
        name=body.name,
        param_grid=body.param_grid,
        backtest_config=body.backtest_config,
        session=session,
    )

    # Submit async task
    try:
        from workers.tasks import run_experiment_task
        run_experiment_task.delay(str(experiment.id), "parameter_sweep")
    except Exception:
        pass

    return ExperimentResponse(
        id=str(experiment.id),
        strategy_id=str(experiment.strategy_id),
        name=experiment.name,
        experiment_type=experiment.experiment_type,
        status=experiment.status,
        config=experiment.config,
        results=experiment.results,
        created_at=str(experiment.created_at),
    )


@router.post("/walk-forward", response_model=ExperimentResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_walk_forward(
    body: WalkForwardRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Create and submit a walk-forward optimization experiment."""
    experiment = await experiment_service.create_walk_forward(
        user_id=user.id,
        strategy_id=body.strategy_id,
        name=body.name,
        n_splits=body.n_splits,
        backtest_config=body.backtest_config,
        param_grid=body.param_grid,
        session=session,
    )

    try:
        from workers.tasks import run_experiment_task
        run_experiment_task.delay(str(experiment.id), "walk_forward")
    except Exception:
        pass

    return ExperimentResponse(
        id=str(experiment.id),
        strategy_id=str(experiment.strategy_id),
        name=experiment.name,
        experiment_type=experiment.experiment_type,
        status=experiment.status,
        config=experiment.config,
        results=experiment.results,
        created_at=str(experiment.created_at),
    )


@router.get("/{experiment_id}", response_model=ExperimentResponse)
async def get_experiment(
    experiment_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get experiment status and results."""
    result = await session.execute(
        select(Experiment).where(
            Experiment.id == experiment_id,
            Experiment.user_id == user.id,
        )
    )
    experiment = result.scalar_one_or_none()
    if experiment is None:
        raise HTTPException(status_code=404, detail="Experiment not found")

    return ExperimentResponse(
        id=str(experiment.id),
        strategy_id=str(experiment.strategy_id),
        name=experiment.name,
        experiment_type=experiment.experiment_type,
        status=experiment.status,
        config=experiment.config,
        results=experiment.results,
        created_at=str(experiment.created_at),
    )
