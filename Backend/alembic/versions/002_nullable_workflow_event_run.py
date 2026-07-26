"""Allow workflow events before a run starts

Revision ID: 002
Revises: 001
Create Date: 2026-07-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Some early development databases created the workflow tables directly
    # from SQLAlchemy metadata, while a fresh migration history only contains
    # the projects table at this revision. Keep this compatibility migration
    # safe in both cases; revision 003 creates any missing baseline tables.
    inspector = sa.inspect(op.get_bind())
    if "workflow_events" in inspector.get_table_names():
        op.alter_column(
            "workflow_events",
            "workflow_run_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=True,
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "workflow_events" in inspector.get_table_names():
        op.alter_column(
            "workflow_events",
            "workflow_run_id",
            existing_type=postgresql.UUID(as_uuid=True),
            nullable=False,
        )
