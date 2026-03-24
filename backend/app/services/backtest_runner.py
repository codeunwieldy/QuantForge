"""Backtest execution service."""

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

import polars as pl
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.exceptions import CancellationError, EngineError, NotFoundError
from app.infrastructure.storage import get_storage
from app.models.backtest import Backtest
from app.models.strategy import Strategy
from app.services.universe_service import UniverseService
from engine.analytics.performance import compute_performance_metrics
from engine.analytics.tearsheet import generate_tearsheet
from engine.data.parquet_provider import ParquetDataProvider
from engine.data.provider_router import ProviderRouter
from engine.data.time_utils import ensure_market_datetime
from engine.simulation.base import BacktestResult
from engine.simulation.event_driven import EventDrivenEngine
from engine.simulation.market_replay import MarketReplayEngine
from engine.simulation.vectorized import VectorizedEngine
from engine.strategy.compiler import StrategyCompiler
from engine.types import BacktestConfig


class BacktestRunner:
    """Orchestrates backtest execution."""

    def __init__(self):
        self.settings = get_settings()
        self.compiler = StrategyCompiler()
        self.storage = get_storage()

    async def run_backtest(
        self,
        backtest_id: str,
        config_dict: dict[str, Any],
        strategy_source: str,
        strategy_type: str,
        engine_type: str = "vectorized",
        progress_callback=None,
        cancellation_checker=None,
    ) -> dict[str, Any]:
        """Run a backtest and return results.

        Args:
            backtest_id: Unique ID for this backtest run.
            config_dict: Backtest configuration dictionary.
            strategy_source: Strategy source code.
            strategy_type: Source type (python/yaml).
            engine_type: Engine to use (vectorized/event_driven/market_replay).
            progress_callback: Optional progress callback.

        Returns:
            Dictionary with metrics and result paths.
        """
        def ensure_not_cancelled() -> None:
            if cancellation_checker and cancellation_checker():
                raise CancellationError("Backtest cancelled by user")

        def emit_progress(progress: float, message: str) -> None:
            ensure_not_cancelled()
            if progress_callback:
                progress_callback(min(max(progress, 0.0), 1.0), message)

        emit_progress(0.05, "Compiling strategy...")

        # Compile strategy
        compile_result = self.compiler.compile(strategy_source, strategy_type)
        if not compile_result.success or compile_result.strategy is None:
            raise EngineError(
                "Strategy compilation failed",
                detail=compile_result.errors,
            )

        # Build config
        config = BacktestConfig.from_dict(config_dict)
        config.metadata.setdefault("strategy_parameters", self._build_strategy_parameter_payload(compile_result.strategy))
        supports_trade_plans = bool(compile_result.ir and compile_result.ir.get("supports_trade_plans"))
        universe_service = UniverseService()
        load_symbols = list(config.symbols)
        emit_progress(0.1, "Preparing market data request...")
        if config.universe_mode == "snapshot" and config.universe_name:
            if not load_symbols:
                load_symbols = universe_service.collect_symbols_for_range(
                    config.universe_name,
                    config.start_date,
                    config.end_date,
                )
                config.symbols = load_symbols
            config.metadata.setdefault("universe_schedule", {})
            config.metadata.setdefault("universe_bias_flags", {})
            current_day = config.start_date
            while current_day <= config.end_date:
                try:
                    resolution = universe_service.resolve(config.universe_name, current_day)
                except Exception:
                    current_day += timedelta(days=1)
                    continue
                config.metadata["universe_schedule"][current_day.isoformat()] = resolution.symbols
                config.metadata["universe_bias_flags"][current_day.isoformat()] = resolution.survivorship_bias
                current_day += timedelta(days=1)

        # Load data
        provider_router = ProviderRouter()
        load_start: Any = config.start_date
        load_end: Any = config.end_date
        if config.is_intraday:
            load_start = config.effective_start - timedelta(days=10)
            load_end = config.effective_end

        data = self._load_market_data(
            provider_router=provider_router,
            provider_name=config.data_provider,
            symbols=load_symbols,
            start_date=load_start,
            end_date=load_end,
            frequency=config.frequency,
            progress_callback=lambda provider_progress, message: emit_progress(
                0.12 + provider_progress * 0.3,
                message,
            ),
            cancellation_checker=cancellation_checker,
        )

        if data.is_empty():
            raise EngineError("No market data available for the specified symbols and date range")

        emit_progress(0.42, f"Loaded {len(load_symbols)} symbols of {config.frequency} market data")

        # Timestamp-aware trade-plan strategies currently run on the event-driven runtime.
        if config.is_intraday and supports_trade_plans:
            engine_type = "event_driven"

        # Select engine
        if engine_type == "event_driven":
            engine = EventDrivenEngine(config, compile_result.strategy, backtest_id)
        elif engine_type == "market_replay":
            engine = MarketReplayEngine(config, compile_result.strategy, backtest_id)
        else:
            engine = VectorizedEngine(config, compile_result.strategy, backtest_id)

        if progress_callback:
            engine.set_progress_callback(
                lambda progress, message: self._handle_engine_progress(
                    engine=engine,
                    progress=progress,
                    message=message,
                    emit_progress=emit_progress,
                    cancellation_checker=cancellation_checker,
                )
            )

        # Run
        ensure_not_cancelled()
        result = engine.run(data)
        ensure_not_cancelled()

        # Compute metrics
        trade_dicts = [
            {
                "pnl": t.pnl, "pnl_pct": t.pnl_pct,
                "slippage": t.slippage, "commission": t.commission,
                "entry_price": t.entry_price, "quantity": t.quantity,
                "symbol": t.symbol, "entry_date": str(t.entry_date),
                "exit_date": str(t.exit_date), "action": t.action,
                "hold_period": t.hold_period, "exit_price": t.exit_price,
                "entry_timestamp": t.entry_timestamp.isoformat() if t.entry_timestamp else None,
                "exit_timestamp": t.exit_timestamp.isoformat() if t.exit_timestamp else None,
            }
            for t in result.trades
        ]
        tearsheet = generate_tearsheet(result.equity_curve, trade_dicts)
        tearsheet.update(result.metrics)
        tearsheet.update(config.metadata.get("strategy_parameters", {}))

        emit_progress(0.93, "Writing backtest results...")

        # Write results
        results_path = self.storage.write_results(
            backtest_id=backtest_id,
            traces_df=result.traces_df,
            portfolio_df=result.portfolio_df,
            trades_df=result.trades_df,
            metrics=tearsheet,
        )

        emit_progress(0.97, "Persisting completed backtest...")

        return {
            "metrics": tearsheet,
            "results_path": str(results_path),
            "total_bars": result.total_bars_processed,
            "execution_time": result.execution_time_seconds,
            "n_trades": len(result.trades),
        }

    def _load_market_data(
        self,
        provider_router: ProviderRouter,
        provider_name: str,
        symbols: list[str],
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str,
        progress_callback=None,
        cancellation_checker=None,
    ) -> pl.DataFrame:
        provider = provider_router.for_name(provider_name)
        if provider_name != "polygon":
            return provider.load(
                symbols=symbols,
                start_date=start_date,
                end_date=end_date,
                frequency=frequency,
                progress_callback=progress_callback,
            )

        local_provider = provider_router.local
        frames: list[pl.DataFrame] = []
        total_symbols = max(len(symbols), 1)

        for index, symbol in enumerate(symbols):
            if cancellation_checker and cancellation_checker():
                raise CancellationError("Backtest cancelled by user")

            if self._has_local_coverage(local_provider, symbol, start_date, end_date, frequency):
                if progress_callback:
                    progress_callback(
                        index / total_symbols,
                        f"Using cached local data for {symbol.upper()} ({index + 1}/{len(symbols)})...",
                    )
                frame = local_provider.load([symbol], start_date, end_date, frequency)
            else:
                frame = provider.load(
                    symbols=[symbol],
                    start_date=start_date,
                    end_date=end_date,
                    frequency=frequency,
                    progress_callback=(
                        lambda symbol_progress, message, base=index / total_symbols: progress_callback(
                            base + symbol_progress / total_symbols,
                            message,
                        )
                        if progress_callback
                        else None
                    ),
                )
                if not frame.is_empty():
                    local_provider.save_symbol_data(symbol, frame, frequency)

            if not frame.is_empty():
                frames.append(frame)

            if progress_callback:
                progress_callback(
                    (index + 1) / total_symbols,
                    f"Prepared {index + 1}/{len(symbols)} symbols for the backtest...",
                )

        if not frames:
            return pl.DataFrame()
        return pl.concat(frames).sort(["timestamp", "symbol"])

    @staticmethod
    def _has_local_coverage(
        local_provider: ParquetDataProvider,
        symbol: str,
        start_date: date | datetime,
        end_date: date | datetime,
        frequency: str,
    ) -> bool:
        try:
            cached = local_provider.load([symbol], start_date, end_date, frequency)
        except Exception:
            return False

        if cached.is_empty():
            return False

        if frequency == "1d" and not isinstance(start_date, datetime) and not isinstance(end_date, datetime):
            session_dates = cached["session_date"]
            return session_dates.min() <= start_date and session_dates.max() >= end_date

        expected_start = ensure_market_datetime(start_date)
        expected_end = ensure_market_datetime(end_date, end_of_day=True)
        timestamps = cached["timestamp"]
        return timestamps.min() <= expected_start and timestamps.max() >= expected_end

    @staticmethod
    def _handle_engine_progress(
        engine,
        progress: float,
        message: str,
        emit_progress,
        cancellation_checker,
    ) -> None:
        """Bridge engine progress reporting with cooperative cancellation."""
        if cancellation_checker and cancellation_checker():
            engine.cancel()
        emit_progress(0.45 + progress * 0.45, message)

    @staticmethod
    def _build_strategy_parameter_payload(strategy) -> dict[str, Any]:
        """Capture current strategy parameters and diffs for result display."""
        return {
            "strategy_parameters": strategy.get_parameters(),
            "strategy_parameter_defaults": strategy.get_parameter_defaults(),
            "strategy_parameter_changes": strategy.get_parameter_changes(),
            "strategy_parameter_baseline_class": strategy.get_parameter_baseline_name(),
            "strategy_class_name": type(strategy).__name__,
        }
