"""Experiment service for parameter sweeps and walk-forward optimization."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import NotFoundError
from app.models.experiment import Experiment, ExperimentRun
from app.models.strategy import Strategy
from engine.data.parquet_provider import ParquetDataProvider
from engine.optimization.parameter_sweep import ParameterSweep
from engine.optimization.walk_forward import WalkForwardOptimizer
from engine.types import BacktestConfig


class ExperimentService:
    """Service for running experiments (parameter sweeps, walk-forward)."""

    def __init__(self):
        self.settings = get_settings()

    async def create_sweep(
        self,
        user_id: UUID,
        strategy_id: UUID,
        name: str,
        param_grid: dict[str, list[Any]],
        backtest_config: dict[str, Any],
        session: AsyncSession,
    ) -> Experiment:
        """Create and run a parameter sweep experiment."""
        strategy = await self._get_strategy(strategy_id, session, user_id)

        experiment = Experiment(
            user_id=user_id,
            strategy_id=strategy_id,
            name=name,
            experiment_type="parameter_sweep",
            config={
                "param_grid": param_grid,
                "backtest_config": backtest_config,
            },
            status="running",
        )
        session.add(experiment)
        await session.flush()

        return experiment

    async def run_sweep(
        self,
        experiment_id: UUID,
        session: AsyncSession,
    ) -> dict[str, Any]:
        """Execute a parameter sweep experiment."""
        result = await session.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        experiment = result.scalar_one_or_none()
        if experiment is None:
            raise NotFoundError(f"Experiment {experiment_id} not found")

        strategy = await self._get_strategy(experiment.strategy_id, session, experiment.user_id)

        config_dict = experiment.config.get("backtest_config", {})
        config = BacktestConfig.from_dict(config_dict)

        # Load data
        provider = ParquetDataProvider(self.settings.market_data_dir)
        data = provider.load(config.symbols, config.start_date, config.end_date, config.frequency)

        sweep = ParameterSweep(
            source_code=strategy.source_code,
            source_type=strategy.source_type,
            param_grid=experiment.config.get("param_grid", {}),
            config=config,
            data=data,
        )

        results = sweep.run()
        best = sweep.get_best(results)

        experiment.results = {
            "runs": results,
            "best": best,
            "total_combinations": len(results),
        }
        experiment.status = "completed"

        return experiment.results

    async def create_walk_forward(
        self,
        user_id: UUID,
        strategy_id: UUID,
        name: str,
        n_splits: int,
        backtest_config: dict[str, Any],
        param_grid: dict[str, list[Any]] | None = None,
        session: AsyncSession = None,
    ) -> Experiment:
        """Create a walk-forward optimization experiment."""
        strategy = await self._get_strategy(strategy_id, session, user_id)

        experiment = Experiment(
            user_id=user_id,
            strategy_id=strategy_id,
            name=name,
            experiment_type="walk_forward",
            config={
                "n_splits": n_splits,
                "backtest_config": backtest_config,
                "param_grid": param_grid or {},
            },
            status="running",
        )
        session.add(experiment)
        await session.flush()

        return experiment

    async def run_walk_forward(
        self,
        experiment_id: UUID,
        session: AsyncSession,
    ) -> dict[str, Any]:
        """Execute a walk-forward optimization experiment."""
        result = await session.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        experiment = result.scalar_one_or_none()
        if experiment is None:
            raise NotFoundError(f"Experiment {experiment_id} not found")

        strategy = await self._get_strategy(experiment.strategy_id, session, experiment.user_id)

        config_dict = experiment.config.get("backtest_config", {})
        config = BacktestConfig.from_dict(config_dict)

        provider = ParquetDataProvider(self.settings.market_data_dir)
        data = provider.load(config.symbols, config.start_date, config.end_date, config.frequency)

        wf = WalkForwardOptimizer(
            source_code=strategy.source_code,
            source_type=strategy.source_type,
            config=config,
            data=data,
            n_splits=experiment.config.get("n_splits", 5),
            param_grid=experiment.config.get("param_grid"),
        )

        results = wf.run()
        experiment.results = results
        experiment.status = "completed"

        return results

    async def get_experiment(
        self,
        experiment_id: UUID,
        session: AsyncSession,
    ) -> Experiment:
        """Get an experiment by ID."""
        result = await session.execute(
            select(Experiment).where(Experiment.id == experiment_id)
        )
        experiment = result.scalar_one_or_none()
        if experiment is None:
            raise NotFoundError(f"Experiment {experiment_id} not found")
        return experiment

    async def _get_strategy(self, strategy_id: UUID, session: AsyncSession, user_id: UUID | None = None) -> Strategy:
        """Get a strategy by ID, optionally scoped to a user."""
        where_clause = [Strategy.id == strategy_id]
        if user_id is not None:
            where_clause.append(Strategy.user_id == user_id)
        result = await session.execute(
            select(Strategy).where(*where_clause)
        )
        strategy = result.scalar_one_or_none()
        if strategy is None:
            raise NotFoundError(f"Strategy {strategy_id} not found")
        return strategy
