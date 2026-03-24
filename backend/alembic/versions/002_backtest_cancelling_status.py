"""Allow backtests to use the cancelling status.

Revision ID: 002
Revises: 001
Create Date: 2026-03-23 23:45:00.000000
"""

from typing import Sequence, Union

from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("valid_status", "backtests", type_="check")
    op.create_check_constraint(
        "valid_status",
        "backtests",
        "status IN ('pending', 'running', 'cancelling', 'completed', 'failed', 'cancelled')",
    )


def downgrade() -> None:
    op.drop_constraint("valid_status", "backtests", type_="check")
    op.create_check_constraint(
        "valid_status",
        "backtests",
        "status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
    )
