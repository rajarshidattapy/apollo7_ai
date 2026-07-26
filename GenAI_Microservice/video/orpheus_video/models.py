from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class JobStatus(StrEnum):
    ACCEPTED = "accepted"
    BLOCKED_CHARACTERS = "blocked_characters"
    PREPROCESSING = "preprocessing"
    GENERATING_SCENE_IMAGES = "generating_scene_images"
    AWAITING_SCENE_APPROVAL = "awaiting_scene_approval"
    GENERATING_VIDEOS = "generating_videos"
    NEEDS_ATTENTION = "needs_attention"
    ASSEMBLING = "assembling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SceneStatus(StrEnum):
    PLANNED = "planned"
    IMAGES_GENERATING = "images_generating"
    AWAITING_APPROVAL = "awaiting_approval"
    VIDEO_QUEUED = "video_queued"
    VIDEO_GENERATING = "video_generating"
    CRITIC_EVALUATING = "critic_evaluating"
    VIDEO_RETRYING = "video_retrying"
    COMPLETED = "completed"
    NEEDS_ATTENTION = "needs_attention"
    FAILED = "failed"


class OutputProfile(BaseModel):
    aspect_ratio: Literal["16:9"] = "16:9"
    resolution: Literal["1080p"] = "1080p"


class CharacterBinding(BaseModel):
    character_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    character_job_id: str = Field(min_length=1, max_length=128)

    @field_validator("character_id", "name", "character_job_id")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class CreateVideoJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project: dict[str, Any]
    character_bindings: list[CharacterBinding]
    output: OutputProfile = Field(default_factory=OutputProfile)


class CharacterDependency(BaseModel):
    character_id: str
    name: str
    character_job_id: str
    status: str
    ready: bool = False
    reason_code: str | None = None
    angle_grid_sha256: str | None = None
    angle_grid_url: str | None = None
    angle_grid_service_url: str | None = None
    normalized_sha256: str | None = None
    normalized_url: str | None = None
    normalized_service_url: str | None = None


class ValidationIssue(BaseModel):
    code: str
    path: str
    message: str
    severity: Literal["error", "warning"] = "error"


class ProvenanceValue(BaseModel):
    value: str | int | float | bool | list[str]
    provenance: Literal["source", "default", "llm"]


class CameraPlan(BaseModel):
    shot_size: str
    camera_angle: str
    movement: str
    lens_mm: int
    composition_notes: str
    blocking: str
    observable_action: str


class VisualBible(BaseModel):
    style: ProvenanceValue
    aspect_ratio: ProvenanceValue
    color_palette: ProvenanceValue
    lighting_policy: ProvenanceValue
    weather_policy: ProvenanceValue
    wardrobe_policy: ProvenanceValue
    identity_policy: ProvenanceValue
    continuity_policy: ProvenanceValue


class LocationBibleEntry(BaseModel):
    location: str
    description: ProvenanceValue
    lighting: ProvenanceValue
    weather: ProvenanceValue
    immutable_details: ProvenanceValue


class ShotPlan(BaseModel):
    shot_id: str
    sequence_number: int
    duration_seconds: int
    start_seconds: float
    end_seconds: float
    characters_present: list[str] = Field(default_factory=list)
    source_facts: str
    source_negative_constraints: str
    prompt: str
    negative_prompt: str = ""
    camera: CameraPlan
    start_frame_description: str
    end_frame_description: str | None = None
    requires_end_frame: bool = True
    continuity: Literal["continuous", "transition"] = "continuous"
    sound_intent: str = ""


class NormalizedScenePlan(BaseModel):
    scene_id: str
    sequence_number: int
    title: str
    duration_seconds: float
    editorial_target_duration_seconds: float
    location: str
    dialogue: str = ""
    narration: str = ""
    emotional_beat: str = ""
    shots: list[ShotPlan]


class NormalizedProjectPlan(BaseModel):
    schema_version: Literal[1] = 1
    project_id: str
    title: str
    fps: int
    total_duration_seconds: float
    visual_bible: VisualBible
    location_bible: list[LocationBibleEntry]
    scenes: list[NormalizedScenePlan]


class AssetVersion(BaseModel):
    version: int
    sha256: str
    bytes: int
    mime_type: str
    content_url: str
    storage_path: str
    created_at: str
    prompt: str | None = None
    reference_sha256: str | None = None
    review_state: Literal["pending", "approved", "superseded"] = "pending"


class AssetRecord(BaseModel):
    asset_id: str
    scene_id: str
    shot_id: str | None = None
    kind: Literal[
        "start_frame",
        "end_frame",
        "scene_audio",
        "shot_video",
        "scene_video",
        "project_video",
        "critic_frame",
    ]
    current_version: int
    versions: list[AssetVersion]
    shared_by: list[str] = Field(default_factory=list)

    @property
    def current(self) -> AssetVersion:
        for version in self.versions:
            if version.version == self.current_version:
                return version
        raise ValueError(f"Asset {self.asset_id} has no current version")


class ApprovalRecord(BaseModel):
    actor_id: str
    approved_at: str
    scene_version: int
    assets: list[dict[str, Any]]
    audio_version: int | None = None


class CriticIssue(BaseModel):
    code: str
    severity: Literal["info", "warning", "critical"]
    shot_id: str | None = None
    timestamp_seconds: float | None = None
    message: str
    correction: str


class CriticReport(BaseModel):
    passed: bool
    attempt: int
    identity_score: float
    anchor_score: float
    continuity_score: float
    action_score: float
    camera_score: float
    dialogue_score: float | None = None
    overall_score: float
    issues: list[CriticIssue] = Field(default_factory=list)
    retry_prompt: str | None = None
    model: str
    created_at: str


class VideoAttempt(BaseModel):
    attempt: int
    status: str
    started_at: str
    completed_at: str | None = None
    shot_asset_ids: list[str] = Field(default_factory=list)
    scene_asset_id: str | None = None
    critic: CriticReport | None = None
    error: dict[str, Any] | None = None


class SceneRecord(BaseModel):
    scene_id: str
    sequence_number: int
    title: str
    status: SceneStatus
    scene_version: int = 1
    shot_ids: list[str]
    asset_ids: list[str] = Field(default_factory=list)
    audio_asset_id: str | None = None
    approval: ApprovalRecord | None = None
    video_attempts: list[VideoAttempt] = Field(default_factory=list)
    completed_video_asset_id: str | None = None
    error: dict[str, Any] | None = None


class CostSummary(BaseModel):
    openai_estimated_usd: float | None = None
    gemini_estimated_usd: float | None = None
    databricks_job_list_cost_usd: float | None = None
    cost_status: str = "pending"
    total_observed_usd: float = 0.0
    currency: Literal["USD"] = "USD"
    provider_usage_events: int = 0


class ProviderEvent(BaseModel):
    event_id: str
    provider: Literal["openai", "gemini", "databricks"]
    operation: str
    model: str
    request_id: str | None = None
    scene_id: str | None = None
    shot_id: str | None = None
    attempt: int = 1
    status: Literal["completed", "failed", "unknown"]
    started_at: str
    finished_at: str
    usage: dict[str, Any] | None = None
    artifact_sha256: str | None = None
    cost_usd: float | None = None
    cost_status: str = "pending_pricing"
    error: dict[str, Any] | None = None


class PendingSubmission(BaseModel):
    submission_id: str
    operation: str
    parameters: dict[str, Any]
    idempotency_token: str
    run_key: str
    success_stage: str
    unknown_stage: str
    mutation_key: str | None = None
    mutation_payload: dict[str, Any] | None = None
    created_at: str


class PublicCharacterDependency(BaseModel):
    character_id: str
    name: str
    character_job_id: str
    status: str
    ready: bool
    reason_code: str | None = None
    angle_grid_sha256: str | None = None
    normalized_sha256: str | None = None


class PublicAssetVersion(BaseModel):
    version: int
    sha256: str
    bytes: int
    mime_type: str
    content_url: str
    created_at: str
    prompt: str | None = None
    reference_sha256: str | None = None
    review_state: Literal["pending", "approved", "superseded"]


class PublicAssetRecord(BaseModel):
    asset_id: str
    scene_id: str
    shot_id: str | None = None
    kind: Literal[
        "start_frame",
        "end_frame",
        "scene_audio",
        "shot_video",
        "scene_video",
        "project_video",
        "critic_frame",
    ]
    current_version: int
    versions: list[PublicAssetVersion]
    shared_by: list[str]


class PublicPendingSubmission(BaseModel):
    submission_id: str
    operation: str
    run_key: str
    success_stage: str
    unknown_stage: str
    created_at: str


class JobProgress(BaseModel):
    scenes_total: int
    scenes_completed: int
    scenes_awaiting_approval: int
    percent: float


class JobState(BaseModel):
    schema_version: Literal[1] = 1
    state_version: int = 1
    job_id: str
    project_id: str
    project_revision: int
    source_hash: str
    status: JobStatus
    stage: str
    created_at: str
    updated_at: str
    completed_at: str | None = None
    output: OutputProfile
    prompt_version: str
    model_versions: dict[str, str]
    character_bindings: list[CharacterBinding]
    character_dependencies: list[CharacterDependency]
    validation: list[ValidationIssue] = Field(default_factory=list)
    normalized_plan: NormalizedProjectPlan | None = None
    scenes: list[SceneRecord] = Field(default_factory=list)
    assets: dict[str, AssetRecord] = Field(default_factory=dict)
    final_video_asset_id: str | None = None
    costs: CostSummary = Field(default_factory=CostSummary)
    provider_events: list[ProviderEvent] = Field(default_factory=list)
    run_ids: dict[str, int] = Field(default_factory=dict)
    pending_submissions: dict[str, PendingSubmission] = Field(
        default_factory=dict
    )
    error: dict[str, Any] | None = None
    cancelled_at: str | None = None


class JobStatusResponse(BaseModel):
    schema_version: Literal[1]
    state_version: int
    job_id: str
    project_id: str
    project_revision: int
    source_hash: str
    status: JobStatus
    stage: str
    created_at: str
    updated_at: str
    completed_at: str | None = None
    output: OutputProfile
    prompt_version: str
    model_versions: dict[str, str]
    character_bindings: list[CharacterBinding]
    character_dependencies: list[PublicCharacterDependency]
    validation: list[ValidationIssue]
    normalized_plan: NormalizedProjectPlan | None = None
    scenes: list[SceneRecord]
    assets: dict[str, PublicAssetRecord]
    final_video_asset_id: str | None = None
    costs: CostSummary
    provider_events: list[ProviderEvent]
    run_ids: dict[str, int]
    pending_submissions: dict[str, PublicPendingSubmission]
    error: dict[str, Any] | None = None
    cancelled_at: str | None = None
    progress: JobProgress


class JobAccepted(BaseModel):
    job_id: str
    project_id: str
    project_revision: int
    status: JobStatus
    status_url: str
    character_dependencies: list[CharacterDependency]
    idempotent_replay: bool = False


class ApproveAsset(BaseModel):
    asset_id: str
    version: int
    sha256: str


class ApproveSceneRequest(BaseModel):
    scene_version: int
    assets: list[ApproveAsset]
    audio_version: int | None = None


class RetryVideoRequest(BaseModel):
    instruction: str | None = Field(default=None, max_length=4000)


class MutationAccepted(BaseModel):
    job_id: str
    status: JobStatus
    scene_id: str | None = None
    scene_status: SceneStatus | None = None
    state_version: int
    status_url: str


class ErrorBody(BaseModel):
    code: str
    message: str
    retryable: bool
    request_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorBody
