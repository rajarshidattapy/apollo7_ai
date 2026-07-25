from __future__ import annotations

import argparse
import uuid
from pathlib import Path

import pytest

from orpheus_character.bootstrap import bootstrap, validate_identifier
from orpheus_character.reconcile import _reconcile_deletions
from orpheus_character.storage import atomic_write_json


class RecordingSpark:
    def __init__(self):
        self.queries = []

    def sql(self, query):
        self.queries.append(query)


class BillingUnavailableSpark(RecordingSpark):
    def sql(self, query):
        self.queries.append(query)
        if "system.billing.usage" in query:
            raise RuntimeError(
                "[INSUFFICIENT_PERMISSIONS] User does not have USE SCHEMA "
                "on Schema 'system.billing'."
            )


def test_bootstrap_builds_tables_and_service_level_cost_view() -> None:
    spark = RecordingSpark()
    bootstrap(
        argparse.Namespace(
            jobs_table="catalog.schema.character_jobs",
            events_table="catalog.schema.character_generation_events",
            databricks_costs_table="catalog.schema.character_databricks_costs",
            summary_view="catalog.schema.character_job_cost_summary",
            service_daily_view="catalog.schema.character_service_daily_cost",
            app_name="orpheus-character",
            storage_usd_per_gib_month=0.023,
        ),
        spark=spark,
    )
    assert len(spark.queries) == 5
    assert "character_generation_events" in spark.queries[1]
    assert "'databricks_app' AS cost_category" in spark.queries[-1]
    assert "'managed_volume_storage' AS cost_category" in spark.queries[-1]
    assert "* 0.023" in spark.queries[-1]


def test_bootstrap_falls_back_when_system_billing_is_unavailable() -> None:
    spark = BillingUnavailableSpark()
    bootstrap(
        argparse.Namespace(
            jobs_table="catalog.schema.character_jobs",
            events_table="catalog.schema.character_generation_events",
            databricks_costs_table="catalog.schema.character_databricks_costs",
            summary_view="catalog.schema.character_job_cost_summary",
            service_daily_view="catalog.schema.character_service_daily_cost",
            app_name="orpheus-character",
            storage_usd_per_gib_month=0.023,
        ),
        spark=spark,
    )
    assert len(spark.queries) == 6
    assert "system.billing" not in spark.queries[-1]
    assert "'managed_volume_storage' AS cost_category" in spark.queries[-1]


def test_sql_identifiers_reject_injection() -> None:
    assert validate_identifier("catalog.schema.table") == "catalog.schema.table"
    with pytest.raises(ValueError):
        validate_identifier("catalog.schema.table; DROP TABLE jobs")


def test_deletion_reconciliation_retains_asset_audit_json(tmp_path: Path) -> None:
    job_id = str(uuid.uuid4())
    deleted = tmp_path / "_deleted" / f"{job_id}.json"
    atomic_write_json(
        deleted,
        {
            "job_id": job_id,
            "deleted_at": "2026-07-25T12:00:00+00:00",
        },
    )
    spark = RecordingSpark()
    _reconcile_deletions(tmp_path, "catalog.schema.character_jobs", spark)
    assert len(spark.queries) == 1
    assert "status = 'deleted'" in spark.queries[0]
    assert "asset_paths_json = NULL" not in spark.queries[0]
