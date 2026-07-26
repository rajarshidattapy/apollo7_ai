from __future__ import annotations

import argparse
import logging
import re

LOGGER = logging.getLogger(__name__)

IDENTIFIER = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*$"
)


def validate_identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid three-part Unity Catalog identifier: {value}")
    return value


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _asset_inventory_sql(jobs: str) -> str:
    return f"""
        asset_inventory AS (
          SELECT
            EXPLODE(
              SEQUENCE(
                DATE(created_at),
                COALESCE(DATE(deleted_at), CURRENT_DATE()),
                INTERVAL 1 DAY
              )
            ) AS usage_date,
            COALESCE(
              CAST(GET_JSON_OBJECT(asset_paths_json, '$.source.bytes') AS BIGINT),
              0
            )
            + COALESCE(
              CAST(GET_JSON_OBJECT(asset_paths_json, '$.normalized.bytes') AS BIGINT),
              0
            )
            + COALESCE(
              CAST(GET_JSON_OBJECT(asset_paths_json, '$.angle_grid.bytes') AS BIGINT),
              0
            ) AS asset_bytes
          FROM {jobs}
          WHERE asset_paths_json IS NOT NULL
        )
    """


def _storage_cost_select(storage_usd_per_gib_month: float) -> str:
    return f"""
        SELECT
          usage_date,
          'managed_volume_storage' AS cost_category,
          CAST(SUM(asset_bytes) AS DOUBLE) AS usage_quantity,
          'BYTE_DAY' AS usage_unit,
          CAST(
            SUM(asset_bytes)
            / POWER(1024, 3)
            * {storage_usd_per_gib_month}
            / 30.4375
            AS DOUBLE
          ) AS cost_usd,
          'estimated_cloud_list_rate' AS cost_status
        FROM asset_inventory
        GROUP BY usage_date
    """


def _billing_tables_unavailable(error: Exception) -> bool:
    message = str(error).lower()
    return "system.billing" in message and any(
        marker in message
        for marker in (
            "insufficient",
            "permission",
            "not found",
            "does not exist",
            "unavailable",
        )
    )


def bootstrap(args: argparse.Namespace, spark=None) -> None:
    if spark is None:
        from pyspark.sql import SparkSession

        spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()

    jobs = validate_identifier(args.jobs_table)
    events = validate_identifier(args.events_table)
    costs = validate_identifier(args.databricks_costs_table)
    summary = validate_identifier(args.summary_view)
    service_daily = validate_identifier(args.service_daily_view)

    spark.sql(
        f"""
        CREATE TABLE IF NOT EXISTS {jobs} (
          job_id STRING NOT NULL,
          run_id BIGINT NOT NULL,
          idempotency_key_hash STRING,
          status STRING NOT NULL,
          stage STRING NOT NULL,
          created_at TIMESTAMP NOT NULL,
          updated_at TIMESTAMP NOT NULL,
          completed_at TIMESTAMP,
          deleted_at TIMESTAMP,
          model STRING NOT NULL,
          quality STRING NOT NULL,
          prompt_version STRING NOT NULL,
          source_sha256 STRING NOT NULL,
          job_root STRING NOT NULL,
          asset_paths_json STRING,
          missing_angles_json STRING,
          openai_estimated_usd DOUBLE NOT NULL,
          error_json STRING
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
        CREATE TABLE IF NOT EXISTS {events} (
          event_id STRING NOT NULL,
          job_id STRING NOT NULL,
          run_id BIGINT NOT NULL,
          operation STRING NOT NULL,
          angle STRING,
          attempt INT NOT NULL,
          status STRING NOT NULL,
          started_at TIMESTAMP NOT NULL,
          finished_at TIMESTAMP NOT NULL,
          latency_ms BIGINT NOT NULL,
          provider STRING NOT NULL,
          request_id STRING,
          model STRING,
          quality STRING,
          size STRING,
          usage_json STRING,
          pricing_json STRING,
          cost_usd DOUBLE,
          cost_status STRING NOT NULL,
          bytes BIGINT NOT NULL,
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
        CREATE TABLE IF NOT EXISTS {costs} (
          job_id STRING NOT NULL,
          run_id BIGINT NOT NULL,
          usage_start_time TIMESTAMP,
          usage_end_time TIMESTAMP,
          usage_quantity DOUBLE NOT NULL,
          usage_unit STRING NOT NULL,
          databricks_list_cost_usd DOUBLE NOT NULL,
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
        f"""
        CREATE OR REPLACE VIEW {summary} AS
        WITH openai_cost AS (
          SELECT
            job_id,
            SUM(COALESCE(cost_usd, 0.0)) AS openai_estimated_usd,
            SUM(CASE WHEN cost_status = 'unknown' THEN 1 ELSE 0 END) AS unknown_cost_events
          FROM {events}
          WHERE provider = 'openai'
          GROUP BY job_id
        )
        SELECT
          jobs.job_id,
          jobs.run_id,
          jobs.status,
          jobs.created_at,
          jobs.completed_at,
          COALESCE(openai.openai_estimated_usd, 0.0) AS openai_estimated_usd,
          openai.unknown_cost_events,
          databricks.databricks_list_cost_usd,
          COALESCE(openai.openai_estimated_usd, 0.0)
            + COALESCE(databricks.databricks_list_cost_usd, 0.0)
            AS total_observed_usd,
          CASE
            WHEN databricks.databricks_list_cost_usd IS NULL THEN 'pending_billing'
            ELSE 'reconciled_list_price'
          END AS databricks_cost_status
        FROM {jobs} AS jobs
        LEFT JOIN openai_cost AS openai USING (job_id)
        LEFT JOIN {costs} AS databricks USING (job_id, run_id)
        """
    )
    asset_inventory = _asset_inventory_sql(jobs)
    storage_cost = _storage_cost_select(float(args.storage_usd_per_gib_month))
    try:
        spark.sql(
            f"""
        CREATE OR REPLACE VIEW {service_daily} AS
        WITH app_cost AS (
          SELECT
            usage.usage_date,
            SUM(usage.usage_quantity) AS usage_quantity,
            usage.usage_unit,
            SUM(usage.usage_quantity * prices.pricing.effective_list.default)
              AS cost_usd
          FROM system.billing.usage AS usage
          JOIN system.billing.list_prices AS prices
            ON prices.sku_name = usage.sku_name
           AND prices.cloud = usage.cloud
           AND usage.usage_end_time >= prices.price_start_time
           AND (
             prices.price_end_time IS NULL
             OR usage.usage_end_time < prices.price_end_time
           )
          WHERE usage.billing_origin_product = 'APPS'
            AND usage.usage_metadata.app_name = {sql_literal(args.app_name)}
          GROUP BY usage.usage_date, usage.usage_unit
        ),
        {asset_inventory}
        SELECT
          usage_date,
          'databricks_app' AS cost_category,
          usage_quantity,
          usage_unit,
          cost_usd,
          'reconciled_list_price' AS cost_status
        FROM app_cost
        UNION ALL
        {storage_cost}
        """
        )
    except Exception as error:
        if not _billing_tables_unavailable(error):
            raise
        LOGGER.warning(
            "system.billing is unavailable; creating storage-only service cost view"
        )
        spark.sql(
            f"""
            CREATE OR REPLACE VIEW {service_daily} AS
            WITH {asset_inventory}
            {storage_cost}
            """
        )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Create character service Delta tables and views"
    )
    value.add_argument("--jobs-table", required=True)
    value.add_argument("--events-table", required=True)
    value.add_argument("--databricks-costs-table", required=True)
    value.add_argument("--summary-view", required=True)
    value.add_argument("--service-daily-view", required=True)
    value.add_argument("--app-name", required=True)
    value.add_argument("--storage-usd-per-gib-month", required=True, type=float)
    return value


def main() -> None:
    bootstrap(parser().parse_args())


if __name__ == "__main__":
    main()
