from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from .bootstrap import validate_identifier
from .models import JobState, utc_now_iso
from .storage import StateVersionConflict, WorkflowStore
from .telemetry import SparkDeltaObserver


def reconcile(args: argparse.Namespace, spark=None) -> int:
    if spark is None:
        from pyspark.sql import SparkSession

        spark = SparkSession.getActiveSession() or (
            SparkSession.builder.getOrCreate()
        )

    from delta.tables import DeltaTable

    events = validate_identifier(args.events_table)
    costs = validate_identifier(args.costs_table)
    query = f"""
      SELECT
        events.job_id,
        CAST(events.request_id AS BIGINT) AS run_id,
        'databricks' AS provider,
        MIN(usage.usage_start_time) AS usage_start_time,
        MAX(usage.usage_end_time) AS usage_end_time,
        CAST(SUM(usage.usage_quantity) AS DOUBLE) AS usage_quantity,
        'DBU' AS usage_unit,
        CAST(
          SUM(usage.usage_quantity * prices.pricing.effective_list.default)
          AS DOUBLE
        ) AS list_cost_usd,
        current_timestamp() AS reconciled_at
      FROM {events} AS events
      JOIN system.billing.usage AS usage
        ON CAST(usage.usage_metadata.job_run_id AS BIGINT)
          = CAST(events.request_id AS BIGINT)
       AND usage.billing_origin_product = 'JOBS'
      JOIN system.billing.list_prices AS prices
        ON prices.sku_name = usage.sku_name
       AND prices.cloud = usage.cloud
       AND usage.usage_end_time >= prices.price_start_time
       AND (
         prices.price_end_time IS NULL
         OR usage.usage_end_time < prices.price_end_time
       )
      WHERE events.provider = 'databricks'
        AND events.status = 'completed'
        AND events.request_id IS NOT NULL
      GROUP BY events.job_id, CAST(events.request_id AS BIGINT)
      HAVING SUM(usage.usage_quantity) != 0
    """
    source = spark.sql(query)
    if not source.isEmpty():
        (
            DeltaTable.forName(spark, costs)
            .alias("target")
            .merge(
                source.alias("source"),
                "target.job_id = source.job_id "
                "AND target.run_id = source.run_id",
            )
            .whenMatchedUpdateAll()
            .whenNotMatchedInsertAll()
            .execute()
        )

    rows = source.collect()
    totals: defaultdict[str, float] = defaultdict(float)
    for row in rows:
        totals[str(row.job_id)] += float(row.list_cost_usd or 0)

    store = WorkflowStore(Path(args.volume_root))
    observer = SparkDeltaObserver(
        jobs_table=args.jobs_table,
        events_table=args.events_table,
        spark=spark,
    )
    for job_id, list_cost_usd in totals.items():
        _persist_job_cost(
            store,
            observer,
            job_id=job_id,
            list_cost_usd=list_cost_usd,
        )
    return len(rows)


def _persist_job_cost(
    store: WorkflowStore,
    observer,
    *,
    job_id: str,
    list_cost_usd: float,
) -> JobState:
    for _ in range(3):
        paths = store.locate(job_id)
        if paths is None:
            raise FileNotFoundError(job_id)
        state = JobState.model_validate(store.read_state(job_id))
        amount = round(list_cost_usd, 8)
        state.costs.databricks_job_list_cost_usd = amount
        state.costs.cost_status = "reconciled_list_price"
        state.costs.total_observed_usd = round(
            float(state.costs.openai_estimated_usd or 0)
            + float(state.costs.gemini_estimated_usd or 0)
            + amount,
            8,
        )
        state.state_version += 1
        state.updated_at = utc_now_iso()
        try:
            store.write_state(paths, state.model_dump(mode="json"))
        except StateVersionConflict:
            continue
        observer.persist(state)
        return state
    raise StateVersionConflict(
        f"Could not reconcile costs for {job_id} after three attempts"
    )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Reconcile Video Lakeflow list-price costs"
    )
    value.add_argument("--jobs-table", required=True)
    value.add_argument("--events-table", required=True)
    value.add_argument("--costs-table", required=True)
    value.add_argument("--volume-root", required=True)
    return value


def main() -> None:
    reconcile(parser().parse_args())


if __name__ == "__main__":
    main()
