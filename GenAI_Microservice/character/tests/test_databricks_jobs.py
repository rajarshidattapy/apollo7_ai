from __future__ import annotations

from types import SimpleNamespace

import pytest

from orpheus_character.databricks_jobs import DatabricksJobClient, RunSnapshot


@pytest.mark.parametrize(
    ("lifecycle", "result", "expected"),
    [
        ("QUEUED", "", "queued"),
        ("RUNNING", "", "running"),
        ("TERMINATED", "SUCCESS", "completed"),
        ("TERMINATED", "CANCELED", "cancelled"),
        ("INTERNAL_ERROR", "FAILED", "failed"),
    ],
)
def test_lakeflow_status_mapping(lifecycle: str, result: str, expected: str) -> None:
    assert RunSnapshot(1, lifecycle, result, "").api_status == expected


def test_run_now_uses_job_parameters_and_returns_run_id() -> None:
    class Jobs:
        def __init__(self):
            self.kwargs = None

        def run_now(self, **kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(run_id=321)

    jobs = Jobs()
    client = DatabricksJobClient(SimpleNamespace(jobs=jobs))
    assert client.submit(12, {"job_id": "abc"}, idempotency_token="request-1") == 321
    assert jobs.kwargs == {
        "job_id": 12,
        "job_parameters": {"job_id": "abc"},
        "idempotency_token": "request-1",
    }
