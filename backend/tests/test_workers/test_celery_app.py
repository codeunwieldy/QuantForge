"""Tests for Celery worker bootstrap."""

import sys

from workers import celery_app


def test_project_root_is_added_to_sys_path():
    assert str(celery_app.PROJECT_ROOT) in sys.path
