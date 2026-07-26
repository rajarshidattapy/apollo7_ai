"""Add the complete production graph and repair the early baseline schema.

Revision ID: 003
Revises: 002
Create Date: 2026-07-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _project_columns() -> set[str]:
    return {
        column["name"] for column in sa.inspect(op.get_bind()).get_columns("projects")
    }


def upgrade() -> None:
    tables = _tables()

    if "source_assets" not in tables:
        op.create_table(
            "source_assets",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "project_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("projects.id"),
                nullable=False,
            ),
            sa.Column("source_type", sa.String(32), nullable=False),
            sa.Column("original_filename", sa.String(512)),
            sa.Column("mime_type", sa.String(128)),
            sa.Column("storage_key", sa.String(1024)),
            sa.Column("normalized_text", sa.Text()),
            sa.Column(
                "metadata",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index("ix_source_assets_project_id", "source_assets", ["project_id"])

    for table_name, payload_columns in (
        (
            "narrative_blueprints",
            [
                sa.Column("version", sa.Integer(), nullable=False),
                sa.Column("payload", postgresql.JSONB(), nullable=False),
            ],
        ),
        (
            "screenplay_versions",
            [
                sa.Column("version", sa.Integer(), nullable=False),
                sa.Column("payload", postgresql.JSONB(), nullable=False),
                sa.Column(
                    "approved", sa.Boolean(), nullable=False, server_default=sa.false()
                ),
            ],
        ),
        (
            "characters",
            [
                sa.Column("version", sa.Integer(), nullable=False),
                sa.Column("payload", postgresql.JSONB(), nullable=False),
                sa.Column(
                    "approved", sa.Boolean(), nullable=False, server_default=sa.false()
                ),
                sa.Column("deleted_at", sa.DateTime(timezone=True)),
            ],
        ),
        (
            "scenes",
            [
                sa.Column("version", sa.Integer(), nullable=False),
                sa.Column("status", sa.String(64), nullable=False),
                sa.Column("payload", postgresql.JSONB(), nullable=False),
                sa.Column("deleted_at", sa.DateTime(timezone=True)),
            ],
        ),
    ):
        if table_name not in tables:
            op.create_table(
                table_name,
                sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
                sa.Column(
                    "project_id",
                    postgresql.UUID(as_uuid=True),
                    sa.ForeignKey("projects.id"),
                    nullable=False,
                ),
                *payload_columns,
                sa.Column(
                    "created_at",
                    sa.DateTime(timezone=True),
                    server_default=sa.text("now()"),
                ),
                sa.Column(
                    "updated_at",
                    sa.DateTime(timezone=True),
                    server_default=sa.text("now()"),
                ),
            )
            op.create_index(f"ix_{table_name}_project_id", table_name, ["project_id"])

    if "script_analyses" not in tables:
        op.create_table(
            "script_analyses",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "project_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("projects.id"),
                nullable=False,
            ),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("analysis", postgresql.JSONB(), nullable=False),
            sa.Column("parameters", postgresql.JSONB(), nullable=False),
            sa.Column("source_hash", sa.String(128)),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "ix_script_analyses_project_id", "script_analyses", ["project_id"]
        )

    if "workflow_runs" not in tables:
        op.create_table(
            "workflow_runs",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "project_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("projects.id"),
                nullable=False,
            ),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column("current_stage", sa.String(64)),
            sa.Column("error", sa.Text()),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index("ix_workflow_runs_project_id", "workflow_runs", ["project_id"])

    if "workflow_events" not in tables:
        op.create_table(
            "workflow_events",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "workflow_run_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("workflow_runs.id"),
            ),
            sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("event_type", sa.String(64), nullable=False),
            sa.Column("from_state", sa.String(64)),
            sa.Column("to_state", sa.String(64)),
            sa.Column(
                "payload",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "ix_workflow_events_workflow_run_id",
            "workflow_events",
            ["workflow_run_id"],
        )
        op.create_index(
            "ix_workflow_events_project_id", "workflow_events", ["project_id"]
        )

    if "generation_jobs" not in tables:
        op.create_table(
            "generation_jobs",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("scene_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("job_type", sa.String(64), nullable=False),
            sa.Column("status", sa.String(32), nullable=False),
            sa.Column(
                "request_payload",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("provider_job_id", sa.String(255)),
            sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
            sa.Column(
                "output_asset_ids",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),
            sa.Column("error", sa.Text()),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "ix_generation_jobs_project_id", "generation_jobs", ["project_id"]
        )
        op.create_index("ix_generation_jobs_scene_id", "generation_jobs", ["scene_id"])
        op.create_index(
            "ix_generation_jobs_idempotency_key",
            "generation_jobs",
            ["idempotency_key"],
            unique=True,
        )

    if "media_assets" not in tables:
        op.create_table(
            "media_assets",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("scene_id", postgresql.UUID(as_uuid=True)),
            sa.Column("asset_type", sa.String(64), nullable=False),
            sa.Column("storage_key", sa.String(1024), nullable=False),
            sa.Column("mime_type", sa.String(128), nullable=False),
            sa.Column("checksum", sa.String(128)),
            sa.Column(
                "metadata",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index("ix_media_assets_project_id", "media_assets", ["project_id"])

    for table_name, columns in (
        (
            "director_reviews",
            [
                sa.Column("scene_id", postgresql.UUID(as_uuid=True), nullable=False),
                sa.Column("generation_version", sa.Integer(), nullable=False),
                sa.Column("payload", postgresql.JSONB(), nullable=False),
            ],
        ),
        (
            "critic_reviews",
            [
                sa.Column("scene_id", postgresql.UUID(as_uuid=True)),
                sa.Column("payload", postgresql.JSONB(), nullable=False),
            ],
        ),
        (
            "revision_jobs",
            [
                sa.Column("scene_id", postgresql.UUID(as_uuid=True)),
                sa.Column("target", sa.String(64), nullable=False),
                sa.Column("instruction", sa.Text(), nullable=False),
                sa.Column(
                    "preserve",
                    postgresql.JSONB(),
                    nullable=False,
                    server_default=sa.text("'[]'::jsonb"),
                ),
                sa.Column(
                    "status",
                    sa.String(32),
                    nullable=False,
                    server_default="pending",
                ),
            ],
        ),
        (
            "agent_runs",
            [
                sa.Column("agent_name", sa.String(64), nullable=False),
                sa.Column("model", sa.String(128)),
                sa.Column("prompt_version", sa.String(64)),
                sa.Column("input_hash", sa.String(128)),
                sa.Column(
                    "output",
                    postgresql.JSONB(),
                    nullable=False,
                    server_default=sa.text("'{}'::jsonb"),
                ),
                sa.Column("latency_ms", sa.Integer()),
                sa.Column("input_tokens", sa.Integer()),
                sa.Column("output_tokens", sa.Integer()),
                sa.Column("estimated_cost", sa.Float()),
                sa.Column("error", sa.Text()),
            ],
        ),
    ):
        if table_name not in tables:
            op.create_table(
                table_name,
                sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
                sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
                *columns,
                sa.Column(
                    "created_at",
                    sa.DateTime(timezone=True),
                    server_default=sa.text("now()"),
                ),
                sa.Column(
                    "updated_at",
                    sa.DateTime(timezone=True),
                    server_default=sa.text("now()"),
                ),
            )
            op.create_index(f"ix_{table_name}_project_id", table_name, ["project_id"])

    project_columns = _project_columns()
    for column in (
        sa.Column(
            "production_stage",
            sa.String(64),
            nullable=False,
            server_default="idea",
        ),
        sa.Column(
            "production_profile",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("budget_limit_usd", sa.Float()),
        sa.Column(
            "estimated_cost_usd",
            sa.Float(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "actual_cost_usd",
            sa.Float(),
            nullable=False,
            server_default="0",
        ),
    ):
        if column.name not in project_columns:
            op.add_column("projects", column)

    if "production_artifacts" not in tables:
        op.create_table(
            "production_artifacts",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "project_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("projects.id"),
                nullable=False,
            ),
            sa.Column("kind", sa.String(64), nullable=False),
            sa.Column(
                "entity_id",
                sa.String(255),
                nullable=False,
                server_default="project",
            ),
            sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
            sa.Column(
                "state",
                sa.String(32),
                nullable=False,
                server_default="candidate",
            ),
            sa.Column(
                "payload",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column("content_hash", sa.String(64), nullable=False),
            sa.Column(
                "parent_revision_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("production_artifacts.id"),
            ),
            sa.Column(
                "created_by",
                sa.String(128),
                nullable=False,
                server_default="orpheus",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.UniqueConstraint(
                "project_id",
                "kind",
                "entity_id",
                "revision",
                name="uq_production_artifact_revision",
            ),
        )
        op.create_index(
            "ix_production_artifacts_project_id",
            "production_artifacts",
            ["project_id"],
        )
        op.create_index(
            "ix_production_artifacts_kind", "production_artifacts", ["kind"]
        )
        op.create_index(
            "ix_production_artifacts_state", "production_artifacts", ["state"]
        )
        op.create_index(
            "ix_production_artifacts_content_hash",
            "production_artifacts",
            ["content_hash"],
        )

    if "production_approvals" not in tables:
        op.create_table(
            "production_approvals",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "project_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("projects.id"),
                nullable=False,
            ),
            sa.Column("gate", sa.String(64), nullable=False),
            sa.Column(
                "artifact_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("production_artifacts.id"),
                nullable=False,
            ),
            sa.Column("artifact_hash", sa.String(64), nullable=False),
            sa.Column("decision", sa.String(32), nullable=False),
            sa.Column("notes", sa.Text()),
            sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "ix_production_approvals_project_id",
            "production_approvals",
            ["project_id"],
        )
        op.create_index(
            "ix_production_approvals_gate", "production_approvals", ["gate"]
        )
        op.create_index(
            "ix_production_approvals_artifact_id",
            "production_approvals",
            ["artifact_id"],
        )
        op.create_index(
            "ix_production_approvals_decided_by",
            "production_approvals",
            ["decided_by"],
        )

    if "production_tasks" not in tables:
        op.create_table(
            "production_tasks",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "project_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("projects.id"),
                nullable=False,
            ),
            sa.Column("stage", sa.String(64), nullable=False),
            sa.Column("operation", sa.String(128), nullable=False),
            sa.Column(
                "status",
                sa.String(32),
                nullable=False,
                server_default="queued",
            ),
            sa.Column("provider", sa.String(128)),
            sa.Column("purpose", sa.String(64)),
            sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
            sa.Column(
                "input_payload",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column(
                "output_payload",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'{}'::jsonb"),
            ),
            sa.Column(
                "estimated_cost_usd",
                sa.Float(),
                nullable=False,
                server_default="0",
            ),
            sa.Column(
                "actual_cost_usd",
                sa.Float(),
                nullable=False,
                server_default="0",
            ),
            sa.Column("error", sa.Text()),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
            ),
        )
        op.create_index(
            "ix_production_tasks_project_id",
            "production_tasks",
            ["project_id"],
        )
        op.create_index("ix_production_tasks_stage", "production_tasks", ["stage"])
        op.create_index("ix_production_tasks_status", "production_tasks", ["status"])
        op.create_index(
            "ix_production_tasks_idempotency_key",
            "production_tasks",
            ["idempotency_key"],
            unique=True,
        )


def downgrade() -> None:
    tables = _tables()
    for table_name in (
        "production_tasks",
        "production_approvals",
        "production_artifacts",
    ):
        if table_name in tables:
            op.drop_table(table_name)

    project_columns = _project_columns()
    for column_name in (
        "actual_cost_usd",
        "estimated_cost_usd",
        "budget_limit_usd",
        "production_profile",
        "production_stage",
    ):
        if column_name in project_columns:
            op.drop_column("projects", column_name)
