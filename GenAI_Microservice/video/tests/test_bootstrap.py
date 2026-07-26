from __future__ import annotations

import argparse

import pytest

from orpheus_video.bootstrap import (
    bootstrap,
    validate_application_id,
    validate_identifier,
)


class FakeSpark:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def sql(self, query: str) -> None:
        self.queries.append(query)


def test_bootstrap_creates_state_events_idempotency_and_cost_tables() -> None:
    spark = FakeSpark()
    bootstrap(
        argparse.Namespace(
            jobs_table="catalog.schema.video_jobs",
            events_table="catalog.schema.video_events",
            idempotency_table="catalog.schema.video_idempotency",
            costs_table="catalog.schema.video_costs",
            app_principal="55ae106e-0cd0-4f94-a6cf-a72cd96c987f",
        ),
        spark=spark,
    )
    assert len(spark.queries) == 5
    assert "state_json STRING" in spark.queries[0]
    assert "request_id STRING" in spark.queries[1]
    assert "payload_hash STRING" in spark.queries[2]
    assert "list_cost_usd DOUBLE" in spark.queries[3]
    assert (
        "GRANT SELECT, MODIFY ON TABLE catalog.schema.video_jobs "
        "TO `55ae106e-0cd0-4f94-a6cf-a72cd96c987f`"
    ) == spark.queries[4]


def test_bootstrap_rejects_sql_identifier_injection() -> None:
    with pytest.raises(ValueError):
        validate_identifier("catalog.schema.jobs; DROP TABLE users")


def test_bootstrap_rejects_principal_injection() -> None:
    with pytest.raises(ValueError):
        validate_application_id("app`; DROP TABLE jobs")
