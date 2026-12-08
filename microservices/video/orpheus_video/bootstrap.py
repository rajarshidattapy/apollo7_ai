from __future__ import annotations

import argparse
import re

IDENTIFIER = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*\."
    r"[A-Za-z_][A-Za-z0-9_]*\."
    r"[A-Za-z_][A-Za-z0-9_]*$"
)
APPLICATION_ID = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def validate_identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid three-part Unity Catalog identifier: {value}")
    return value


def validate_application_id(value: str) -> str:
    if not APPLICATION_ID.fullmatch(value):
        raise ValueError(f"Invalid service-principal application ID: {value}")
    return value


def bootstrap(args: argparse.Namespace, spark=None) -> None:
    if spark is None:
        from pyspark.sql import SparkSession

        spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
    jobs = validate_identifier(args.jobs_table)
    events = validate_identifier(args.events_table)
    idempotency = validate_identifier(args.idempotency_table)
    costs = validate_identifier(args.costs_table)
    app_principal = validate_application_id(args.app_principal)
    spark.sql(
        f"""
        CREATE TABLE IF NOT EXISTS {jobs} (
          job_id STRING NOT NULL,
          project_id STRING NOT NULL,
          project_revision INT NOT NULL,
          source_hash STRING NOT NULL,
          status STRING NOT NULL,
          stage STRING NOT NULL,
          state_version BIGINT NOT NULL,
          created_at TIMESTAMP NOT NULL,
          updated_at TIMESTAMP NOT NULL,
          completed_at TIMESTAMP,
          job_root STRING NOT NULL,
          model_versions_json STRING,
          costs_json STRING,
          error_json STRING,
          state_json STRING
        )
        USING DELTA
        PARTITIONED BY (status)
        TBLPROPERTIES (
          'delta.enableChangeDataFeed' = 'true',
          'quality' = 'silver'
        )
        """
    )
    spark.sql(
        f"""
        CREATE TABLE IF NOT EXISTS {events} (
          event_id STRING NOT NULL,
          job_id STRING NOT NULL,
          scene_id STRING,
          shot_id STRING,
          operation STRING NOT NULL,
          provider STRING NOT NULL,
          model STRING,
          request_id STRING,
          attempt INT NOT NULL,
          status STRING NOT NULL,
          started_at TIMESTAMP NOT NULL,
          finished_at TIMESTAMP NOT NULL,
          latency_ms BIGINT NOT NULL,
          usage_json STRING,
          cost_usd DOUBLE,
          cost_status STRING NOT NULL,
          artifact_sha256 STRING,
          error_json STRING
        )
        USING DELTA
        PARTITIONED BY (provider)
        TBLPROPERTIES (
          'delta.enableChangeDataFeed' = 'true',
          'quality' = 'silver'
        )
        """
    )
    spark.sql(
        f"""
        CREATE TABLE IF NOT EXISTS {idempotency} (
          namespace STRING NOT NULL,
          key_hash STRING NOT NULL,
          payload_hash STRING NOT NULL,
          job_id STRING NOT NULL,
          operation STRING NOT NULL,
          created_at TIMESTAMP NOT NULL
        )
        USING DELTA
        TBLPROPERTIES (
          'delta.enableChangeDataFeed' = 'true',
          'quality' = 'silver'
        )
        """
    )
    spark.sql(
        f"""
        CREATE TABLE IF NOT EXISTS {costs} (
          job_id STRING NOT NULL,
          run_id BIGINT NOT NULL,
          provider STRING NOT NULL,
          usage_start_time TIMESTAMP,
          usage_end_time TIMESTAMP,
          usage_quantity DOUBLE,
          usage_unit STRING,
          list_cost_usd DOUBLE,
          reconciled_at TIMESTAMP NOT NULL
        )
        USING DELTA
        TBLPROPERTIES (
          'delta.enableChangeDataFeed' = 'true',
          'quality' = 'gold'
        )
        """
    )
    spark.sql(
        f"GRANT SELECT, MODIFY ON TABLE {jobs} TO `{app_principal}`"
    )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Create video workflow Delta tables"
    )
    value.add_argument("--jobs-table", required=True)
    value.add_argument("--events-table", required=True)
    value.add_argument("--idempotency-table", required=True)
    value.add_argument("--costs-table", required=True)
    value.add_argument("--app-principal", required=True)
    return value


def main() -> None:
    bootstrap(parser().parse_args())


if __name__ == "__main__":
    main()
