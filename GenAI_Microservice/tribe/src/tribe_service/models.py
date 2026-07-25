from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class JobStatus(StrEnum):
    QUEUED = "queued"
    INITIALIZING = "initializing"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ShotContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shot_id: str = Field(min_length=1, max_length=128)
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    prompt: str | None = Field(default=None, max_length=10_000)

    @model_validator(mode="after")
    def validate_range(self) -> ShotContext:
        if self.end_seconds <= self.start_seconds:
            raise ValueError("end_seconds must be greater than start_seconds")
        return self


class CriticJobMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str | None = Field(default=None, max_length=128)
    scene_id: str | None = Field(default=None, max_length=128)
    attempt: int = Field(default=1, ge=1)
    shots: list[ShotContext] = Field(default_factory=list, max_length=100)
    generator_context: dict[str, Any] = Field(default_factory=dict)


class JobAccepted(BaseModel):
    job_id: str
    status: JobStatus
    status_url: str
    result_url: str


class JobProgress(BaseModel):
    stage: str
    completed_windows: int = 0
    total_windows: int = 0
    percent: float = Field(default=0, ge=0, le=100)


class JobError(BaseModel):
    code: str
    message: str
    retryable: bool = False


class ScoreDimension(BaseModel):
    score: float = Field(ge=0, le=1)
    raw_mean_activation: float
    trend: float
    interpretation: str


class TimelineWindow(BaseModel):
    index: int = Field(ge=0)
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    score: float = Field(ge=0, le=1)
    shot_id: str | None = None
    dominant_dimension: str
    weakest_dimension: str
    dimension_scores: dict[str, float]
    raw_group_activations: dict[str, float]
    timesteps: int = Field(ge=1)


class CriticIssue(BaseModel):
    code: str
    severity: Literal["info", "warning", "critical"]
    shot_id: str | None = None
    timestamp_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, ge=0)
    message: str
    correction: str


class RevisionTarget(BaseModel):
    priority: int = Field(ge=1)
    shot_id: str | None = None
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    reason: str
    changes: list[str]


class GeneratorFeedback(BaseModel):
    decision: Literal["accept", "revise"]
    retry_prompt: str | None = None
    revision_targets: list[RevisionTarget] = Field(default_factory=list)
    preserve: list[str] = Field(default_factory=list)


class CalibrationInfo(BaseModel):
    mode: Literal["experimental_default", "calibrated"]
    path: str | None = None
    confidence: Literal["low", "medium"]
    caveat: str


class SourceInfo(BaseModel):
    filename: str
    sha256: str
    bytes: int = Field(ge=1)
    duration_seconds: float = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    source_fps: float = Field(gt=0)


class CriticResult(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    job_id: str
    project_id: str | None = None
    scene_id: str | None = None
    attempt: int = Field(ge=1)
    passed: bool
    overall_score: float = Field(ge=0, le=1)
    engagement_score: int = Field(ge=0, le=100)
    dimensions: dict[str, ScoreDimension]
    timeline: list[TimelineWindow]
    issues: list[CriticIssue]
    retry_prompt: str | None = None
    generator_feedback: GeneratorFeedback
    source: SourceInfo
    model: str
    model_kind: Literal["predicted_fmri_response"] = "predicted_fmri_response"
    calibration: CalibrationInfo
    created_at: str


class JobRecord(BaseModel):
    job_id: str
    status: JobStatus
    created_at: str
    updated_at: str
    started_at: str | None = None
    completed_at: str | None = None
    input_path: str
    original_filename: str
    content_type: str | None = None
    source_sha256: str
    source_bytes: int = Field(ge=1)
    metadata: CriticJobMetadata
    progress: JobProgress
    result: CriticResult | None = None
    error: JobError | None = None


class JobResponse(BaseModel):
    job_id: str
    status: JobStatus
    created_at: str
    updated_at: str
    started_at: str | None = None
    completed_at: str | None = None
    original_filename: str
    source_sha256: str
    source_bytes: int
    metadata: CriticJobMetadata
    progress: JobProgress
    result: CriticResult | None = None
    error: JobError | None = None


class ReadinessResponse(BaseModel):
    status: Literal["ready", "initializing", "failed"]
    model: str
    device: str
    detail: str | None = None


class ErrorBody(BaseModel):
    code: str
    message: str
    retryable: bool = False
    request_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class UrlJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    video_url: str = Field(min_length=8, max_length=4096)
    metadata: CriticJobMetadata = Field(default_factory=CriticJobMetadata)

    @field_validator("video_url")
    @classmethod
    def require_https(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("video_url must use HTTPS")
        return value
