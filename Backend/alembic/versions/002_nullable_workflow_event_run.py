"""Allow workflow events before a run starts

Revision ID: 002
Revises: 001
Create Date: 2026-07-25

No-op on fresh installs: 001 already creates workflow_events.workflow_run_id as nullable.
Kept for migration-history compatibility with earlier incomplete schemas.
"""

from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "workflow_events" not in inspector.get_table_names():
        return
    columns = {c["name"]: c for c in inspector.get_columns("workflow_events")}
    col = columns.get("workflow_run_id")
    if col is not None and col.get("nullable") is False:
        op.alter_column(
            "workflow_events",
            "workflow_run_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=True,
        )


def downgrade() -> None:
    # Intentionally empty — do not force NOT NULL on a column that may contain nulls.
    pass
