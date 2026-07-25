from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def enum_value(value: Any) -> str:
    if value is None:
        return ""
    raw = getattr(value, "value", value)
    return str(raw).split(".")[-1].upper()


@dataclass(frozen=True)
class RunSnapshot:
    run_id: int
    life_cycle_state: str
    result_state: str
    state_message: str

    @property
    def api_status(self) -> str:
        if self.life_cycle_state in {
            "PENDING",
            "BLOCKED",
            "WAITING_FOR_RETRY",
            "QUEUED",
        }:
            return "queued"
        if self.life_cycle_state in {"RUNNING", "TERMINATING"}:
            return "running"
        if self.result_state == "SUCCESS":
            return "completed"
        if self.result_state in {"CANCELED", "CANCELLED"}:
            return "cancelled"
        return "failed"


class DatabricksJobClient:
    def __init__(self, workspace_client: Any | None = None):
        if workspace_client is None:
            from databricks.sdk import WorkspaceClient

            workspace_client = WorkspaceClient()
        self.workspace = workspace_client

    def submit(
        self,
        job_id: int,
        parameters: dict[str, str],
        *,
        idempotency_token: str,
    ) -> int:
        response = self.workspace.jobs.run_now(
            job_id=job_id,
            job_parameters=parameters,
            idempotency_token=idempotency_token,
        )
        run_id = getattr(response, "run_id", None)
        if run_id is None:
            raise RuntimeError("Databricks did not return a Lakeflow run ID")
        return int(run_id)

    def get_run(self, run_id: int) -> RunSnapshot:
        run = self.workspace.jobs.get_run(run_id=run_id)
        state = getattr(run, "state", None)
        return RunSnapshot(
            run_id=run_id,
            life_cycle_state=enum_value(getattr(state, "life_cycle_state", None)),
            result_state=enum_value(getattr(state, "result_state", None)),
            state_message=str(getattr(state, "state_message", "") or "")[:500],
        )
