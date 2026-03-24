"""Celery tasks for backtest execution."""

import json
import traceback
from datetime import datetime, timezone

import redis as redis_lib

from app.config import get_settings
from app.core.exceptions import CancellationError
from app.services.backtest_control_service import BacktestControlService
from workers.celery_app import celery_app

_settings = get_settings()
_control_service = BacktestControlService()


@celery_app.task(bind=True, name="workers.tasks.run_backtest_task")
def run_backtest_task(self, backtest_id: str, config: dict, source_code: str, source_type: str, engine_type: str):
    """Run a backtest asynchronously.

    Loads strategy, data snapshot, runs the chosen engine,
    writes results to Parquet, and updates backtest status in DB.
    Reports progress via Redis pub/sub.
    """
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from sqlalchemy import update
    from app.infrastructure import database as db
    from app.models.backtest import Backtest

    db.reset_engine()
    async_session_factory = db.async_session_factory
    progress_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="backtest-progress")
    _control_service.register_task_sync(backtest_id, self.request.id)

    async def mark_failed(error_msg: str) -> None:
        """Persist a terminal failure so the UI does not hang on pending jobs."""
        async with async_session_factory() as session:
            await session.execute(
                update(Backtest)
                .where(Backtest.id == backtest_id)
                .values(
                    status="failed",
                    error_message=error_msg,
                    completed_at=datetime.now(timezone.utc),
                )
            )
            await session.commit()

        try:
            r = redis_lib.from_url(_settings.redis_url, decode_responses=True)
            data = json.dumps({"type": "error", "message": error_msg})
            r.publish(f"backtest:{backtest_id}", data)
            r.close()
        except Exception:
            pass

        _control_service.clear_sync(backtest_id)

    async def mark_cancelled(message: str = "Backtest cancelled by user.") -> None:
        """Persist cooperative cancellation and clean up partial artifacts."""
        from app.infrastructure.storage import get_storage

        async with async_session_factory() as session:
            await session.execute(
                update(Backtest)
                .where(Backtest.id == backtest_id)
                .values(
                    status="cancelled",
                    error_message=message,
                    completed_at=datetime.now(timezone.utc),
                )
            )
            await session.commit()

        try:
            get_storage().delete_results(backtest_id)
        except Exception:
            pass

        try:
            _control_service.publish_event_sync(
                backtest_id,
                {"type": "cancelled", "message": message},
            )
        except Exception:
            pass

        _control_service.clear_sync(backtest_id)

    async def _run():
        if _control_service.is_cancel_requested_sync(backtest_id):
            await mark_cancelled()
            return {"status": "cancelled"}

        # Update status to running
        async with async_session_factory() as session:
            await session.execute(
                update(Backtest)
                .where(Backtest.id == backtest_id)
                .values(
                    status="running",
                    progress=0.01,
                    started_at=datetime.now(timezone.utc),
                )
            )
            await session.commit()

        async def persist_progress(progress: float) -> None:
            async with async_session_factory() as session:
                await session.execute(
                    update(Backtest)
                    .where(
                        Backtest.id == backtest_id,
                        Backtest.status.in_(("pending", "running", "cancelling")),
                    )
                    .values(progress=progress)
                )
                await session.commit()

        last_progress = -1.0

        def progress_callback(progress: float, message: str):
            """Report progress via Redis and update DB."""
            nonlocal last_progress
            try:
                r = redis_lib.from_url(_settings.redis_url, decode_responses=True)
                data = json.dumps({
                    "type": "progress",
                    "progress": progress,
                    "message": message,
                })
                r.publish(f"backtest:{backtest_id}", data)
                r.set(f"backtest_status:{backtest_id}", data, ex=3600)
                r.close()
            except Exception:
                pass

            if progress >= 1.0 or progress - last_progress >= 0.01:
                last_progress = progress
                try:
                    progress_executor.submit(lambda value=progress: asyncio.run(persist_progress(value)))
                except Exception:
                    pass

            # Update progress in Celery
            self.update_state(state="PROGRESS", meta={"progress": progress, "message": message})

        try:
            from app.services.backtest_runner import BacktestRunner

            runner = BacktestRunner()
            result = await runner.run_backtest(
                backtest_id=backtest_id,
                config_dict=config,
                strategy_source=source_code,
                strategy_type=source_type,
                engine_type=engine_type,
                progress_callback=progress_callback,
                cancellation_checker=lambda: _control_service.is_cancel_requested_sync(backtest_id),
            )

            # Update status to completed
            async with async_session_factory() as session:
                await session.execute(
                    update(Backtest)
                    .where(Backtest.id == backtest_id)
                    .values(
                        status="completed",
                        progress=1.0,
                        completed_at=datetime.now(timezone.utc),
                        results_path=result.get("results_path"),
                    )
                )
                await session.commit()

            # Notify completion
            try:
                r = redis_lib.from_url(_settings.redis_url, decode_responses=True)
                summary = {
                    "sharpe": result["metrics"].get("sharpe_ratio", 0),
                    "total_return": result["metrics"].get("total_return", 0),
                    "max_drawdown": result["metrics"].get("max_drawdown", 0),
                    "n_trades": result.get("n_trades", 0),
                }
                data = json.dumps({"type": "completed", "results_summary": summary})
                r.publish(f"backtest:{backtest_id}", data)
                r.set(f"backtest_status:{backtest_id}", data, ex=3600)
                r.close()
            except Exception:
                pass

            _control_service.clear_sync(backtest_id)

            return result

        except CancellationError:
            await mark_cancelled()
            return {"status": "cancelled"}
        except Exception as e:
            error_msg = str(e)

            await mark_failed(error_msg)

            raise

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_run())
    except CancellationError:
        loop.run_until_complete(mark_cancelled())
        return {"status": "cancelled"}
    except Exception as e:
        loop.run_until_complete(mark_failed(str(e)))
        raise
    finally:
        progress_executor.shutdown(wait=False, cancel_futures=True)
        loop.close()


@celery_app.task(bind=True, name="workers.tasks.run_experiment_task")
def run_experiment_task(self, experiment_id: str, experiment_type: str):
    """Run an experiment (parameter sweep or walk-forward) asynchronously."""
    import asyncio
    from uuid import UUID
    from sqlalchemy import update
    from app.infrastructure import database as db
    from app.models.experiment import Experiment
    from app.services.experiment_service import ExperimentService

    db.reset_engine()
    async_session_factory = db.async_session_factory

    async def _run():
        service = ExperimentService()
        exp_uuid = UUID(experiment_id)

        try:
            async with async_session_factory() as session:
                if experiment_type == "parameter_sweep":
                    results = await service.run_sweep(exp_uuid, session)
                elif experiment_type == "walk_forward":
                    results = await service.run_walk_forward(exp_uuid, session)
                else:
                    raise ValueError(f"Unknown experiment type: {experiment_type}")

                await session.commit()
                return results

        except Exception as e:
            async with async_session_factory() as session:
                await session.execute(
                    update(Experiment)
                    .where(Experiment.id == exp_uuid)
                    .values(status="failed", results={"error": str(e)})
                )
                await session.commit()
            raise

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_run())
    finally:
        loop.close()
