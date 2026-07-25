from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from typing import Any

from .bootstrap import validate_identifier
from .models import JobState


class DatabricksSqlStateObserver:
    """Mirror the aggregate state into Delta from the Databricks App."""

    def __init__(
        self,
        *,
        warehouse_id: str,
        jobs_table: str,
        workspace: Any | None = None,
    ):
        if workspace is None:
            from databricks.sdk import WorkspaceClient

            workspace = WorkspaceClient()
        self.workspace = workspace
        self.warehouse_id = warehouse_id
        self.jobs_table = validate_identifier(jobs_table)

    def persist(self, state: JobState) -> None:
        from databricks.sdk.service.sql import StatementParameterListItem

        parameters = {
            "job_id": state.job_id,
            "project_id": state.project_id,
            "project_revision": str(state.project_revision),
            "source_hash": state.source_hash,
            "status": state.status.value,
            "stage": state.stage,
            "state_version": str(state.state_version),
            "created_at": state.created_at,
            "updated_at": state.updated_at,
            "completed_at": state.completed_at,
            "job_root": "",
            "model_versions_json": json.dumps(
                state.model_versions, sort_keys=True
            ),
            "costs_json": state.costs.model_dump_json(),
            "error_json": (
                json.dumps(state.error, sort_keys=True)
                if state.error
                else None
            ),
            "state_json": state.model_dump_json(),
        }
        items = [
            StatementParameterListItem(name=name, value=value, type="STRING")
            for name, value in parameters.items()
        ]
        statement = f"""
            MERGE INTO {self.jobs_table} AS target
            USING (
              SELECT
                :job_id AS job_id,
                :project_id AS project_id,
                CAST(:project_revision AS INT) AS project_revision,
                :source_hash AS source_hash,
                :status AS status,
                :stage AS stage,
                CAST(:state_version AS BIGINT) AS state_version,
                to_timestamp(:created_at) AS created_at,
                to_timestamp(:updated_at) AS updated_at,
                to_timestamp(:completed_at) AS completed_at,
                :job_root AS job_root,
                :model_versions_json AS model_versions_json,
                :costs_json AS costs_json,
                :error_json AS error_json,
                :state_json AS state_json
            ) AS source
            ON target.job_id = source.job_id
            WHEN MATCHED AND source.state_version >= target.state_version
              THEN UPDATE SET *
            WHEN NOT MATCHED THEN INSERT *
        """
        for attempt in range(4):
            response = self.workspace.statement_execution.execute_statement(
                warehouse_id=self.warehouse_id,
                wait_timeout="30s",
                statement=statement,
                parameters=items,
            )
            state_name = str(getattr(response.status, "state", ""))
            if "FAILED" not in state_name and "CANCELED" not in state_name:
                return
            message = str(getattr(response.status, "error", None))
            retryable = any(
                code in message
                for code in (
                    "DELTA_CONCURRENT_APPEND",
                    "DELTA_CONCURRENT_WRITE",
                    "CONCURRENT_TRANSACTION",
                )
            )
            if retryable and attempt < 3:
                time.sleep(0.25 * (2**attempt))
                continue
            raise RuntimeError(f"Delta state mirror failed: {message}")


class SparkDeltaObserver:
    """Mirror worker state and provider events into Delta with idempotent merges."""

    def __init__(
        self,
        *,
        jobs_table: str,
        events_table: str,
        spark: Any | None = None,
    ):
        if spark is None:
            from pyspark.sql import SparkSession

            spark = SparkSession.getActiveSession() or (
                SparkSession.builder.getOrCreate()
            )
        self.spark = spark
        self.jobs_table = validate_identifier(jobs_table)
        self.events_table = validate_identifier(events_table)

    def persist(self, state: JobState) -> None:
        from pyspark.sql.types import (
            DoubleType,
            LongType,
            StringType,
            StructField,
            StructType,
            TimestampType,
        )

        job_schema = StructType(
            [
                StructField("job_id", StringType(), False),
                StructField("project_id", StringType(), False),
                StructField("project_revision", LongType(), False),
                StructField("source_hash", StringType(), False),
                StructField("status", StringType(), False),
                StructField("stage", StringType(), False),
                StructField("state_version", LongType(), False),
                StructField("created_at", TimestampType(), False),
                StructField("updated_at", TimestampType(), False),
                StructField("completed_at", TimestampType(), True),
                StructField("job_root", StringType(), False),
                StructField("model_versions_json", StringType(), True),
                StructField("costs_json", StringType(), True),
                StructField("error_json", StringType(), True),
                StructField("state_json", StringType(), False),
            ]
        )
        job_row = {
            "job_id": state.job_id,
            "project_id": state.project_id,
            "project_revision": state.project_revision,
            "source_hash": state.source_hash,
            "status": state.status.value,
            "stage": state.stage,
            "state_version": state.state_version,
            "created_at": datetime.fromisoformat(state.created_at),
            "updated_at": datetime.fromisoformat(state.updated_at),
            "completed_at": (
                datetime.fromisoformat(state.completed_at)
                if state.completed_at
                else None
            ),
            "job_root": "",
            "model_versions_json": json.dumps(
                state.model_versions, sort_keys=True
            ),
            "costs_json": state.costs.model_dump_json(),
            "error_json": (
                json.dumps(state.error, sort_keys=True)
                if state.error
                else None
            ),
            "state_json": state.model_dump_json(),
        }
        job_view = f"video_job_state_{uuid.uuid4().hex}"
        self.spark.createDataFrame([job_row], job_schema).createOrReplaceTempView(
            job_view
        )
        try:
            self.spark.sql(
                f"""
                MERGE INTO {self.jobs_table} AS target
                USING {job_view} AS source
                ON target.job_id = source.job_id
                WHEN MATCHED AND source.state_version >= target.state_version
                  THEN UPDATE SET *
                WHEN NOT MATCHED THEN INSERT *
                """
            )
        finally:
            self.spark.catalog.dropTempView(job_view)

        if not state.provider_events:
            return
        event_schema = StructType(
            [
                StructField("event_id", StringType(), False),
                StructField("job_id", StringType(), False),
                StructField("scene_id", StringType(), True),
                StructField("shot_id", StringType(), True),
                StructField("operation", StringType(), False),
                StructField("provider", StringType(), False),
                StructField("model", StringType(), True),
                StructField("request_id", StringType(), True),
                StructField("attempt", LongType(), False),
                StructField("status", StringType(), False),
                StructField("started_at", TimestampType(), False),
                StructField("finished_at", TimestampType(), False),
                StructField("latency_ms", LongType(), False),
                StructField("usage_json", StringType(), True),
                StructField("cost_usd", DoubleType(), True),
                StructField("cost_status", StringType(), False),
                StructField("artifact_sha256", StringType(), True),
                StructField("error_json", StringType(), True),
            ]
        )
        event_rows = []
        for event in state.provider_events:
            started = datetime.fromisoformat(event.started_at)
            finished = datetime.fromisoformat(event.finished_at)
            event_rows.append(
                {
                    "event_id": event.event_id,
                    "job_id": state.job_id,
                    "scene_id": event.scene_id,
                    "shot_id": event.shot_id,
                    "operation": event.operation,
                    "provider": event.provider,
                    "model": event.model,
                    "request_id": event.request_id,
                    "attempt": event.attempt,
                    "status": event.status,
                    "started_at": started,
                    "finished_at": finished,
                    "latency_ms": max(
                        0, int((finished - started).total_seconds() * 1000)
                    ),
                    "usage_json": (
                        json.dumps(event.usage, sort_keys=True)
                        if event.usage
                        else None
                    ),
                    "cost_usd": event.cost_usd,
                    "cost_status": event.cost_status,
                    "artifact_sha256": event.artifact_sha256,
                    "error_json": (
                        json.dumps(event.error, sort_keys=True)
                        if event.error
                        else None
                    ),
                }
            )
        event_view = f"video_provider_events_{uuid.uuid4().hex}"
        self.spark.createDataFrame(
            event_rows, event_schema
        ).createOrReplaceTempView(event_view)
        try:
            self.spark.sql(
                f"""
                MERGE INTO {self.events_table} AS target
                USING {event_view} AS source
                ON target.event_id = source.event_id
                WHEN NOT MATCHED THEN INSERT *
                """
            )
        finally:
            self.spark.catalog.dropTempView(event_view)
