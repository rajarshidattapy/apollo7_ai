from __future__ import annotations

import hashlib
from types import SimpleNamespace

from orpheus_video.jobs import DatabricksJobRunner


class RecordingJobsApi:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def run_now(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(run_id=123)


def test_databricks_job_runner_preserves_short_idempotency_token() -> None:
    api = RecordingJobsApi()
    workspace = SimpleNamespace(jobs=api)
    runner = DatabricksJobRunner({"preprocess": 42}, workspace=workspace)

    assert (
        runner.submit(
            "preprocess",
            {"job_id": "job"},
            idempotency_token="short-token",
        )
        == 123
    )
    assert api.calls[0]["idempotency_token"] == "short-token"


def test_databricks_job_runner_hashes_oversized_idempotency_token() -> None:
    api = RecordingJobsApi()
    workspace = SimpleNamespace(jobs=api)
    runner = DatabricksJobRunner({"preprocess": 42}, workspace=workspace)
    logical_token = (
        "9ded2f1e-9aa5-42ae-8d8a-5ba4e329ed2f:"
        "scene_1:scene_1-start:image-v2"
    )

    runner.submit(
        "preprocess",
        {"job_id": "job"},
        idempotency_token=logical_token,
    )

    submitted_token = api.calls[0]["idempotency_token"]
    assert submitted_token == hashlib.sha256(
        logical_token.encode("utf-8")
    ).hexdigest()
    assert len(submitted_token) == 64
