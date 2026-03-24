"""Celery task callbacks and signal handlers."""

import json
from datetime import datetime, timezone

from celery.signals import task_failure, task_postrun, task_prerun, task_success

from app.core.logging import get_logger

logger = get_logger("celery.callbacks")


@task_prerun.connect
def on_task_prerun(sender=None, task_id=None, task=None, args=None, kwargs=None, **kw):
    """Called before a task is executed."""
    logger.info(
        "task_started",
        task_id=task_id,
        task_name=sender.name if sender else "unknown",
    )


@task_success.connect
def on_task_success(sender=None, result=None, **kw):
    """Called when a task completes successfully."""
    logger.info(
        "task_completed",
        task_name=sender.name if sender else "unknown",
    )


@task_failure.connect
def on_task_failure(sender=None, task_id=None, exception=None, traceback=None, **kw):
    """Called when a task fails."""
    logger.error(
        "task_failed",
        task_id=task_id,
        task_name=sender.name if sender else "unknown",
        error=str(exception),
    )


@task_postrun.connect
def on_task_postrun(sender=None, task_id=None, state=None, **kw):
    """Called after a task has been executed."""
    logger.info(
        "task_postrun",
        task_id=task_id,
        state=state,
    )
