from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

JobStatus = Literal[
    "queued",
    "running",
    "completed",
    "completed_with_warnings",
    "failed",
    "cancelled",
    "deleted",
]


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_now_iso() -> str:
    return utc_now().isoformat()


class JobAccepted(BaseModel):
    job_id: str
    run_id: int
    status: Literal["queued"] = "queued"
    status_url: str
    costs_url: str
    idempotent_replay: bool = False


class AssetLink(BaseModel):
    volume_uri: str
    files_api_url: str
    service_api_url: str | None = None
    mime_type: Literal["image/png"] = "image/png"
    bytes: int
    sha256: str


class CostSummary(BaseModel):
    openai_estimated_usd: float = 0.0
    openai_cost_status: str = "pending"
    unknown_cost_events: int = 0
    databricks_job_list_cost_usd: float | None = None
    databricks_cost_status: str = "pending_billing"
    total_observed_usd: float = 0.0
    currency: Literal["USD"] = "USD"


class JobStatusResponse(BaseModel):
    job_id: str
    run_id: int | None
    status: JobStatus
    stage: str
    created_at: str
    updated_at: str
    completed_at: str | None = None
    missing_angles: list[str] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    costs: CostSummary
    assets: dict[str, AssetLink] | None = None


class CostEventResponse(BaseModel):
    event_id: str
    run_id: int
    operation: str
    angle: str | None = None
    attempt: int
    status: str
    started_at: str
    finished_at: str
    latency_ms: int
    provider: str
    request_id: str | None = None
    model: str | None = None
    quality: str | None = None
    size: str | None = None
    usage: dict[str, Any] | None = None
    pricing: dict[str, Any] | None = None
    cost_usd: float | None = None
    cost_status: str
    bytes: int
    error: dict[str, Any] | None = None


class CostsResponse(BaseModel):
    job_id: str
    run_id: int | None
    status: JobStatus
    events: list[CostEventResponse]
    summary: CostSummary


class DeleteResponse(BaseModel):
    job_id: str
    status: Literal["deleted"] = "deleted"
    deleted_at: str
