from __future__ import annotations

import hashlib
import threading
from typing import Any


def _databricks_idempotency_token(value: str) -> str:
    """Return a stable token accepted by the Databricks Jobs API."""
    if len(value) <= 64 and value.isascii():
        return value
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class DatabricksJobRunner:
    def __init__(self, job_ids: dict[str, int], workspace: Any | None = None):
        if workspace is None:
            from databricks.sdk import WorkspaceClient

            workspace = WorkspaceClient()
        self.workspace = workspace
        self.job_ids = job_ids

    def submit(
        self,
        operation: str,
        parameters: dict[str, str],
        *,
        idempotency_token: str,
    ) -> int:
        job_id = self.job_ids.get(operation)
        if not job_id:
            raise RuntimeError(f"No Lakeflow job configured for {operation}")
        response = self.workspace.jobs.run_now(
            job_id=job_id,
            job_parameters=parameters,
            idempotency_token=_databricks_idempotency_token(
                idempotency_token
            ),
        )
        if response.run_id is None:
            raise RuntimeError("Lakeflow did not return a run ID")
        return int(response.run_id)

    def cancel(self, run_id: int) -> None:
        self.workspace.jobs.cancel_run(run_id)


class RecordingJobRunner:
    """Thread-safe local/test scheduler that records durable submissions."""

    def __init__(self):
        self._lock = threading.Lock()
        self._next_run_id = 1000
        self.submissions: list[dict[str, Any]] = []
        self.cancelled: list[int] = []

    def submit(
        self,
        operation: str,
        parameters: dict[str, str],
        *,
        idempotency_token: str,
    ) -> int:
        with self._lock:
            for submission in self.submissions:
                if submission["idempotency_token"] == idempotency_token:
                    return int(submission["run_id"])
            self._next_run_id += 1
            run_id = self._next_run_id
            self.submissions.append(
                {
                    "run_id": run_id,
                    "operation": operation,
                    "parameters": dict(parameters),
                    "idempotency_token": idempotency_token,
                }
            )
            return run_id

    def cancel(self, run_id: int) -> None:
        self.cancelled.append(run_id)
