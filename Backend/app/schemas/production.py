from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.production import (
    ApprovalDecision,
    ApprovalGate,
    ArtifactKind,
    ArtifactState,
    AutopilotMode,
    CinematicProjectCreate,
    ProductionStage,
)


class ArtifactResponse(BaseModel):
    id: UUID
    project_id: UUID
    kind: ArtifactKind
    entity_id: str
    revision: int
    state: ArtifactState
    payload: dict[str, Any]
    content_hash: str
    parent_revision_id: UUID | None
    created_at: datetime
    updated_at: datetime


class ApprovalResponse(BaseModel):
    id: UUID
    project_id: UUID
    gate: ApprovalGate
    artifact_id: UUID
    artifact_hash: str
    decision: ApprovalDecision
    notes: str | None
    decided_by: UUID
    created_at: datetime


class ProductionTaskResponse(BaseModel):
    id: UUID
    project_id: UUID
    stage: ProductionStage
    operation: str
    status: str
    provider: str | None
    purpose: str | None
    input_payload: dict[str, Any]
    output_payload: dict[str, Any]
    estimated_cost_usd: float
    actual_cost_usd: float
    error: str | None
    created_at: datetime
    updated_at: datetime


class CinematicProjectResponse(BaseModel):
    id: UUID
    title: str
    status: str
    stage: ProductionStage
    pending_gate: ApprovalGate | None
    next_action: str
    progress: float = Field(ge=0, le=1)
    target_duration_seconds: int
    aspect_ratio: str
    output_resolution: str
    autopilot_mode: AutopilotMode
    budget_limit_usd: float | None
    estimated_cost_usd: float
    actual_cost_usd: float
    artifacts: list[ArtifactResponse]
    tasks: list[ProductionTaskResponse]
    created_at: datetime
    updated_at: datetime


class GateDecisionRequest(BaseModel):
    decision: ApprovalDecision = ApprovalDecision.APPROVED
    notes: str | None = Field(default=None, max_length=2000)
    artifact_ids: list[UUID] | None = None


class ArtifactRevisionRequest(BaseModel):
    instruction: str = Field(..., min_length=3, max_length=4000)
    preserve: list[str] = Field(default_factory=list)
    payload_patch: dict[str, Any] = Field(default_factory=dict)


class ProviderAssetRevisionRequest(BaseModel):
    instruction: str = Field(..., min_length=3, max_length=4000)
    expected_scene_version: int = Field(..., ge=1)
    expected_asset_version: int = Field(..., ge=1)


class ProductionRetryRequest(BaseModel):
    instruction: str | None = Field(default=None, max_length=4000)


class ProductionCommandResponse(BaseModel):
    project: CinematicProjectResponse
    message: str


__all__ = [
    "ApprovalResponse",
    "ArtifactResponse",
    "ArtifactRevisionRequest",
    "CinematicProjectCreate",
    "CinematicProjectResponse",
    "GateDecisionRequest",
    "ProductionCommandResponse",
    "ProductionRetryRequest",
    "ProductionTaskResponse",
    "ProviderAssetRevisionRequest",
]
