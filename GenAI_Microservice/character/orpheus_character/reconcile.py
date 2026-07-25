from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

from .bootstrap import validate_identifier
from .storage import atomic_write_json, read_json, validate_job_id


def reconcile(args: argparse.Namespace, spark=None) -> int:
    if spark is None:
        from pyspark.sql import SparkSession

        spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()

    from delta.tables import DeltaTable

    jobs = validate_identifier(args.jobs_table)
    costs = validate_identifier(args.databricks_costs_table)
    query = f"""
      SELECT
        jobs.job_id,
        jobs.run_id,
        MIN(usage.usage_start_time) AS usage_start_time,
        MAX(usage.usage_end_time) AS usage_end_time,
        CAST(SUM(usage.usage_quantity) AS DOUBLE) AS usage_quantity,
        'DBU' AS usage_unit,
        CAST(
          SUM(usage.usage_quantity * prices.pricing.effective_list.default)
          AS DOUBLE
        ) AS databricks_list_cost_usd,
        current_timestamp() AS reconciled_at
      FROM {jobs} AS jobs
      JOIN system.billing.usage AS usage
        ON CAST(usage.usage_metadata.job_run_id AS BIGINT) = jobs.run_id
       AND usage.billing_origin_product = 'JOBS'
      JOIN system.billing.list_prices AS prices
        ON prices.sku_name = usage.sku_name
       AND prices.cloud = usage.cloud
       AND usage.usage_end_time >= prices.price_start_time
       AND (
         prices.price_end_time IS NULL
         OR usage.usage_end_time < prices.price_end_time
       )
      GROUP BY jobs.job_id, jobs.run_id
      HAVING SUM(usage.usage_quantity) != 0
    """
    source = spark.sql(query)
    if not source.isEmpty():
        (
            DeltaTable.forName(spark, costs)
            .alias("target")
            .merge(
                source.alias("source"),
                "target.job_id = source.job_id AND target.run_id = source.run_id",
            )
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )

    rows = source.collect()
    for row in rows:
        job = (
            spark.table(jobs)
            .where(f"job_id = '{validate_job_id(row.job_id)}'")
            .select("job_root")
            .limit(1)
            .collect()
        )
        if not job:
            continue
        manifest_path = Path(job[0].job_root) / "manifest.json"
        tombstone_path = Path(args.volume_root) / "_deleted" / f"{row.job_id}.json"
        result_path = manifest_path if manifest_path.exists() else tombstone_path
        if not result_path.exists():
            continue
        result = read_json(result_path)
        costs_summary = result.get("costs") or {}
        openai_cost = float(costs_summary.get("openai_estimated_usd") or 0)
        databricks_cost = float(row.databricks_list_cost_usd or 0)
        costs_summary.update(
            {
                "databricks_job_list_cost_usd": round(databricks_cost, 8),
                "databricks_cost_status": "reconciled_list_price",
                "total_observed_usd": round(openai_cost + databricks_cost, 8),
                "databricks_reconciled_at": row.reconciled_at.isoformat(),
            }
        )
        result["costs"] = costs_summary
        result["updated_at"] = datetime.now(UTC).isoformat()
        atomic_write_json(result_path, result)

    _reconcile_deletions(Path(args.volume_root), jobs, spark)
    return len(rows)


def _reconcile_deletions(volume_root: Path, jobs_table: str, spark) -> None:
    for tombstone_path in (volume_root / "_deleted").glob("*.json"):
        tombstone = read_json(tombstone_path)
        job_id = validate_job_id(str(tombstone["job_id"]))
        deleted_at = datetime.fromisoformat(tombstone["deleted_at"])
        spark.sql(
            f"""
            UPDATE {jobs_table}
            SET
              status = 'deleted',
              stage = 'deleted',
              updated_at = TIMESTAMP '{deleted_at.strftime("%Y-%m-%d %H:%M:%S.%f")}',
              deleted_at = TIMESTAMP '{deleted_at.strftime("%Y-%m-%d %H:%M:%S.%f")}'
            WHERE job_id = '{job_id}'
            """
        )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description="Reconcile Databricks job costs")
    value.add_argument("--jobs-table", required=True)
    value.add_argument("--databricks-costs-table", required=True)
    value.add_argument("--volume-root", required=True)
    return value


def main() -> None:
    reconcile(parser().parse_args())


if __name__ == "__main__":
    main()
