from __future__ import annotations

import time
from pathlib import Path

from orpheus_character.config import Settings
from orpheus_character.local_jobs import LocalJobClient
from orpheus_character.storage import JobPaths, atomic_write_json


class SuccessfulWorker:
    calls = []

    def __init__(self, args, sink):
        self.args = args
        self.sink = sink
        self.calls.append(args)

    async def run(self):
        return {"status": "completed"}


def local_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="local",
        databricks_host="",
        generation_job_id=None,
        warehouse_id="",
        volume_root=tmp_path,
        jobs_table="local.jobs",
        events_table="local.events",
        databricks_costs_table="local.costs",
        model="gpt-image-2-2026-04-21",
        prompt_version="character-v1",
        secret_scope="scope",
        secret_key="key",
    )


def test_local_job_client_runs_worker_and_reuses_idempotency_token(
    tmp_path: Path,
) -> None:
    SuccessfulWorker.calls = []
    client = LocalJobClient(
        local_settings(tmp_path),
        worker_factory=SuccessfulWorker,
    )
    parameters = {
        "job_id": "17d25542-bf4d-4e23-a834-600283793385",
        "created_date": "2026-07-25",
        "volume_root": str(tmp_path),
        "jobs_table": "local.jobs",
        "events_table": "local.events",
        "model": "test-model",
        "prompt_version": "test-v1",
    }

    run_id = client.submit(0, parameters, idempotency_token="same")
    assert client.submit(0, parameters, idempotency_token="same") == run_id
    paths = JobPaths(tmp_path, parameters["created_date"], parameters["job_id"])
    atomic_write_json(paths.request, {"run_id": run_id})

    deadline = time.monotonic() + 2
    while client.get_run(run_id).result_state != "SUCCESS":
        assert time.monotonic() < deadline
        time.sleep(0.01)

    assert len(SuccessfulWorker.calls) == 1
    assert SuccessfulWorker.calls[0].job_id == parameters["job_id"]
