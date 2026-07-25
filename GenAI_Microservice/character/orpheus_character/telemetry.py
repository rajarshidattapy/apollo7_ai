from __future__ import annotations

import json
from datetime import datetime
from typing import Any


def _timestamp(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _json(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class DeltaTelemetrySink:
    """Idempotent Delta writes. Imports Spark only inside Databricks."""

    def __init__(self, jobs_table: str, events_table: str, spark: Any | None = None):
        if spark is None:
            from pyspark.sql import SparkSession

            spark = (
                SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
            )
        self.spark = spark
        self.jobs_table = jobs_table
        self.events_table = events_table

    def upsert_event(self, event: dict[str, Any]) -> None:
        from delta.tables import DeltaTable
        from pyspark.sql.types import (
            DoubleType,
            IntegerType,
            LongType,
            StringType,
            StructField,
            StructType,
            TimestampType,
        )

        schema = StructType(
            [
                StructField("event_id", StringType(), False),
                StructField("job_id", StringType(), False),
                StructField("run_id", LongType(), False),
                StructField("operation", StringType(), False),
                StructField("angle", StringType(), True),
                StructField("attempt", IntegerType(), False),
                StructField("status", StringType(), False),
                StructField("started_at", TimestampType(), False),
                StructField("finished_at", TimestampType(), False),
                StructField("latency_ms", LongType(), False),
                StructField("provider", StringType(), False),
                StructField("request_id", StringType(), True),
                StructField("model", StringType(), True),
                StructField("quality", StringType(), True),
                StructField("size", StringType(), True),
                StructField("usage_json", StringType(), True),
                StructField("pricing_json", StringType(), True),
                StructField("cost_usd", DoubleType(), True),
                StructField("cost_status", StringType(), False),
                StructField("bytes", LongType(), False),
                StructField("error_json", StringType(), True),
            ]
        )
        row = {
            "event_id": event["event_id"],
            "job_id": event["job_id"],
            "run_id": int(event["run_id"]),
            "operation": event["operation"],
            "angle": event.get("angle"),
            "attempt": int(event["attempt"]),
            "status": event["status"],
            "started_at": _timestamp(event["started_at"]),
            "finished_at": _timestamp(event["finished_at"]),
            "latency_ms": int(event["latency_ms"]),
            "provider": event["provider"],
            "request_id": event.get("request_id"),
            "model": event.get("model"),
            "quality": event.get("quality"),
            "size": event.get("size"),
            "usage_json": _json(event.get("usage")),
            "pricing_json": _json(event.get("pricing")),
            "cost_usd": event.get("cost_usd"),
            "cost_status": event["cost_status"],
            "bytes": int(event.get("bytes") or 0),
            "error_json": _json(event.get("error")),
        }
        source = self.spark.createDataFrame([row], schema=schema)
        (
            DeltaTable.forName(self.spark, self.events_table)
            .alias("target")
            .merge(source.alias("source"), "target.event_id = source.event_id")
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )

    def upsert_job(self, job: dict[str, Any]) -> None:
        from delta.tables import DeltaTable
        from pyspark.sql.types import (
            DoubleType,
            LongType,
            StringType,
            StructField,
            StructType,
            TimestampType,
        )

        schema = StructType(
            [
                StructField("job_id", StringType(), False),
                StructField("run_id", LongType(), False),
                StructField("idempotency_key_hash", StringType(), True),
                StructField("status", StringType(), False),
                StructField("stage", StringType(), False),
                StructField("created_at", TimestampType(), False),
                StructField("updated_at", TimestampType(), False),
                StructField("completed_at", TimestampType(), True),
                StructField("deleted_at", TimestampType(), True),
                StructField("model", StringType(), False),
                StructField("quality", StringType(), False),
                StructField("prompt_version", StringType(), False),
                StructField("source_sha256", StringType(), False),
                StructField("job_root", StringType(), False),
                StructField("asset_paths_json", StringType(), True),
                StructField("missing_angles_json", StringType(), True),
                StructField("openai_estimated_usd", DoubleType(), False),
                StructField("error_json", StringType(), True),
            ]
        )
        row = {
            "job_id": job["job_id"],
            "run_id": int(job["run_id"]),
            "idempotency_key_hash": job.get("idempotency_key_hash"),
            "status": job["status"],
            "stage": job["stage"],
            "created_at": _timestamp(job["created_at"]),
            "updated_at": _timestamp(job["updated_at"]),
            "completed_at": _timestamp(job.get("completed_at")),
            "deleted_at": _timestamp(job.get("deleted_at")),
            "model": job["model"],
            "quality": job.get("quality", "medium"),
            "prompt_version": job["prompt_version"],
            "source_sha256": job["source_sha256"],
            "job_root": job["job_root"],
            "asset_paths_json": _json(job.get("asset_paths")),
            "missing_angles_json": _json(job.get("missing_angles") or []),
            "openai_estimated_usd": float(job.get("openai_estimated_usd") or 0),
            "error_json": _json(job.get("error")),
        }
        source = self.spark.createDataFrame([row], schema=schema)
        (
            DeltaTable.forName(self.spark, self.jobs_table)
            .alias("target")
            .merge(source.alias("source"), "target.job_id = source.job_id")
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )
