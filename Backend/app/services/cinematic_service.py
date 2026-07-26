from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.cinematic_director import WorldDraft, cinematic_director
from app.config import Settings, settings
from app.core.errors import AppError
from app.domain.enums import OutputFormat, ProjectStatus, SourceType
from app.domain.production import (
    ApprovalDecision,
    ApprovalGate,
    ArtifactKind,
    ArtifactState,
    CharacterSpec,
    CinematicProjectCreate,
    CinematicScript,
    CreativeBrief,
    DeliveryManifest,
    EditTimeline,
    GenerationCandidate,
    GenerationPurpose,
    LocationSpec,
    ProductionStage,
    PropSpec,
    ScriptBeat,
    ShotBeat,
    ShotSpec,
    VisualBible,
    VoiceProfile,
)
from app.integrations.media_service.cinematic_asset_service import (
    CinematicAssetServiceClient,
    cinematic_asset_service_client,
)
from app.integrations.media_service.cinematic_audio_service import (
    CinematicAudioServiceClient,
    cinematic_audio_service_client,
)
from app.integrations.media_service.cinematic_render import local_cinematic_renderer
from app.integrations.media_service.cinematic_video_service import (
    CinematicVideoServiceClient,
    VideoServicePackage,
    cinematic_video_service_client,
    cinematic_video_service_compiler,
)
from app.models.orm import (
    MediaAssetORM,
    ProductionApprovalORM,
    ProductionArtifactORM,
    ProductionTaskORM,
    ProjectORM,
    SourceAssetORM,
    WorkflowEventORM,
)
from app.schemas.production import (
    ArtifactResponse,
    CinematicProjectResponse,
    ProductionTaskResponse,
)

GATE_STAGE: dict[ApprovalGate, ProductionStage] = {
    ApprovalGate.BRIEF: ProductionStage.BRIEF_REVIEW,
    ApprovalGate.SCRIPT: ProductionStage.SCRIPT_REVIEW,
    ApprovalGate.WORLD: ProductionStage.WORLD_REVIEW,
    ApprovalGate.VOICE: ProductionStage.VOICE_REVIEW,
    ApprovalGate.STORYBOARD: ProductionStage.STORYBOARD_REVIEW,
    ApprovalGate.FINAL_CUT: ProductionStage.FINAL_CUT_REVIEW,
}

STAGE_GATE = {stage: gate for gate, stage in GATE_STAGE.items()}

GATE_KINDS: dict[ApprovalGate, set[ArtifactKind]] = {
    ApprovalGate.BRIEF: {ArtifactKind.CREATIVE_BRIEF},
    ApprovalGate.SCRIPT: {ArtifactKind.SCRIPT},
    ApprovalGate.WORLD: {
        ArtifactKind.CHARACTER,
        ArtifactKind.LOCATION,
        ArtifactKind.PROP,
        ArtifactKind.VISUAL_BIBLE,
    },
    ApprovalGate.VOICE: {ArtifactKind.VOICE},
    ApprovalGate.STORYBOARD: {ArtifactKind.SHOT, ArtifactKind.STORYBOARD},
    ApprovalGate.FINAL_CUT: {
        ArtifactKind.AUDIO,
        ArtifactKind.CAPTIONS,
        ArtifactKind.FINAL_CLIP,
        ArtifactKind.EDIT_TIMELINE,
        ArtifactKind.DELIVERY,
    },
}

STAGE_PROGRESS: dict[ProductionStage, float] = {
    ProductionStage.IDEA: 0.03,
    ProductionStage.BRIEF_REVIEW: 0.10,
    ProductionStage.SCRIPT_REVIEW: 0.22,
    ProductionStage.WORLD_REVIEW: 0.40,
    ProductionStage.VOICE_REVIEW: 0.52,
    ProductionStage.STORYBOARD_REVIEW: 0.66,
    ProductionStage.PREVIEW_GENERATION: 0.74,
    ProductionStage.FINAL_GENERATION: 0.84,
    ProductionStage.EDIT_ASSEMBLY: 0.92,
    ProductionStage.FINAL_CUT_REVIEW: 0.97,
    ProductionStage.COMPLETED: 1.0,
    ProductionStage.NEEDS_ATTENTION: 0.0,
}

NEXT_ACTION: dict[ProductionStage, str] = {
    ProductionStage.IDEA: "Complete the director brief.",
    ProductionStage.BRIEF_REVIEW: "Review and approve the creative brief.",
    ProductionStage.SCRIPT_REVIEW: "Review and approve the timed script.",
    ProductionStage.WORLD_REVIEW: "Approve the cast, locations, prop, and visual language.",
    ProductionStage.VOICE_REVIEW: "Approve the voice cast and performance direction.",
    ProductionStage.STORYBOARD_REVIEW: "Approve the shot plan before motion generation.",
    ProductionStage.PREVIEW_GENERATION: "Orpheus is testing motion at preview quality.",
    ProductionStage.FINAL_GENERATION: "Orpheus is generating final footage.",
    ProductionStage.EDIT_ASSEMBLY: "Orpheus is assembling the cinematic master.",
    ProductionStage.FINAL_CUT_REVIEW: "Review and approve the final cut.",
    ProductionStage.COMPLETED: "Download the approved master and production manifest.",
    ProductionStage.NEEDS_ATTENTION: "Resolve the flagged production issue.",
}


def _payload_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _sentences(value: str) -> list[str]:
    return [
        item.strip()
        for item in re.split(r"(?<=[.!?])\s+|\n+", value.strip())
        if item.strip()
    ]


def _slug(value: str) -> str:
    compact = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return compact[:64] or "entity"


def _to_artifact_response(row: ProductionArtifactORM) -> ArtifactResponse:
    return ArtifactResponse(
        id=row.id,
        project_id=row.project_id,
        kind=ArtifactKind(row.kind),
        entity_id=row.entity_id,
        revision=row.revision,
        state=ArtifactState(row.state),
        payload=row.payload or {},
        content_hash=row.content_hash,
        parent_revision_id=row.parent_revision_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_task_response(row: ProductionTaskORM) -> ProductionTaskResponse:
    return ProductionTaskResponse(
        id=row.id,
        project_id=row.project_id,
        stage=ProductionStage(row.stage),
        operation=row.operation,
        status=row.status,
        provider=row.provider,
        purpose=row.purpose,
        input_payload=row.input_payload or {},
        output_payload=row.output_payload or {},
        estimated_cost_usd=row.estimated_cost_usd or 0.0,
        actual_cost_usd=row.actual_cost_usd or 0.0,
        error=row.error,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


class CinematicProductionService:
    def __init__(
        self,
        *,
        runtime: Settings = settings,
        asset_client: CinematicAssetServiceClient = cinematic_asset_service_client,
        audio_client: CinematicAudioServiceClient = cinematic_audio_service_client,
        video_client: CinematicVideoServiceClient = cinematic_video_service_client,
    ):
        self.settings = runtime
        self.asset_client = asset_client
        self.audio_client = audio_client
        self.video_client = video_client

    async def create(
        self,
        session: AsyncSession,
        owner_id: UUID,
        data: CinematicProjectCreate,
    ) -> CinematicProjectResponse:
        project = ProjectORM(
            owner_id=owner_id,
            title=data.title,
            status=ProjectStatus.AWAITING_HUMAN_REVIEW,
            source_language="en",
            target_languages=["en"],
            genre=data.genre,
            target_audience=data.target_audience,
            target_duration_seconds=data.target_duration_seconds,
            output_formats=[OutputFormat.VIDEO.value],
            creative_preferences={
                "tone": data.tone,
                "narration_mode": data.narration_mode,
                "aspect_ratio": data.aspect_ratio,
                "output_resolution": data.output_resolution,
                "autopilot_mode": data.autopilot_mode,
            },
            production_stage=ProductionStage.BRIEF_REVIEW,
            production_profile=data.model_dump(mode="json", exclude={"story"}),
            budget_limit_usd=data.budget_limit_usd,
        )
        session.add(project)
        await session.flush()
        session.add(
            SourceAssetORM(
                project_id=project.id,
                source_type=SourceType.TEXT,
                mime_type="text/plain",
                normalized_text=data.story,
                metadata_={"role": "story_idea"},
            )
        )

        brief_draft = await cinematic_director.draft_brief(
            data,
            fallback=lambda: self._draft_brief(data),
        )
        brief_payload = brief_draft.value.model_dump(mode="json")
        brief_payload["generation_metadata"] = brief_draft.metadata()
        await self._create_artifact(
            session,
            project.id,
            ArtifactKind.CREATIVE_BRIEF,
            "project",
            brief_payload,
            created_by="director_agent",
        )
        self._record_event(
            session,
            project,
            event_type="cinematic_project_created",
            from_stage=ProductionStage.IDEA,
            to_stage=ProductionStage.BRIEF_REVIEW,
            payload={"design_center": "cinematic_short"},
        )
        await session.flush()
        return await self.snapshot(session, project.id, owner_id)

    async def snapshot(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
    ) -> CinematicProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        artifacts = await self._latest_artifacts(session, project.id)
        tasks_result = await session.execute(
            select(ProductionTaskORM)
            .where(ProductionTaskORM.project_id == project.id)
            .order_by(ProductionTaskORM.created_at.desc())
        )
        tasks = list(tasks_result.scalars().all())
        stage = ProductionStage(project.production_stage)
        profile = project.production_profile or {}
        next_action = NEXT_ACTION[stage]
        if stage == ProductionStage.STORYBOARD_REVIEW and profile.get(
            "remote_anchor_review"
        ):
            next_action = (
                "Review and approve the generated start and end keyframes "
                "before final motion generation."
            )
        return CinematicProjectResponse(
            id=project.id,
            title=project.title,
            status=str(project.status),
            stage=stage,
            pending_gate=STAGE_GATE.get(stage),
            next_action=next_action,
            progress=STAGE_PROGRESS[stage],
            target_duration_seconds=project.target_duration_seconds or 45,
            aspect_ratio=profile.get("aspect_ratio", "16:9"),
            output_resolution=profile.get("output_resolution", "1080p"),
            autopilot_mode=profile.get("autopilot_mode", "supervised"),
            budget_limit_usd=project.budget_limit_usd,
            estimated_cost_usd=project.estimated_cost_usd or 0.0,
            actual_cost_usd=project.actual_cost_usd or 0.0,
            artifacts=[_to_artifact_response(row) for row in artifacts],
            tasks=[_to_task_response(row) for row in tasks],
            created_at=project.created_at,
            updated_at=project.updated_at,
        )

    async def list_projects(
        self,
        session: AsyncSession,
        owner_id: UUID,
    ) -> list[CinematicProjectResponse]:
        result = await session.execute(
            select(ProjectORM.id)
            .where(
                ProjectORM.owner_id == owner_id,
                ProjectORM.deleted_at.is_(None),
                ProjectORM.production_profile["aspect_ratio"].astext == "16:9",
            )
            .order_by(ProjectORM.updated_at.desc())
        )
        return [
            await self.snapshot(session, project_id, owner_id)
            for project_id in result.scalars().all()
        ]

    async def decide_gate(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
        gate: ApprovalGate,
        decision: ApprovalDecision,
        *,
        notes: str | None = None,
        artifact_ids: list[UUID] | None = None,
    ) -> CinematicProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        stage = ProductionStage(project.production_stage)
        expected_stage = GATE_STAGE[gate]
        if stage != expected_stage:
            raise AppError(
                code="INVALID_PRODUCTION_GATE",
                message=f"{gate.value} cannot be decided during {stage.value}.",
                status_code=409,
                details={
                    "current_stage": stage.value,
                    "expected_stage": expected_stage.value,
                },
            )

        await self._ensure_gate_ready(session, project, gate)
        artifacts = [
            item
            for item in await self._latest_artifacts(session, project.id)
            if ArtifactKind(item.kind) in GATE_KINDS[gate]
        ]
        if artifact_ids is not None:
            selected = set(artifact_ids)
            artifacts = [item for item in artifacts if item.id in selected]
            missing = selected - {item.id for item in artifacts}
            if missing:
                raise AppError(
                    code="ARTIFACT_NOT_AT_GATE",
                    message="One or more selected artifacts are not part of this gate.",
                    status_code=409,
                    details={"artifact_ids": [str(value) for value in missing]},
                )
        if not artifacts:
            raise AppError(
                code="GATE_HAS_NO_ARTIFACTS",
                message="This approval gate has no reviewable artifacts.",
                status_code=409,
            )

        for artifact in artifacts:
            artifact.state = (
                ArtifactState.APPROVED
                if decision == ApprovalDecision.APPROVED
                else ArtifactState.REJECTED
            )
            session.add(
                ProductionApprovalORM(
                    project_id=project.id,
                    gate=gate,
                    artifact_id=artifact.id,
                    artifact_hash=artifact.content_hash,
                    decision=decision,
                    notes=notes,
                    decided_by=owner_id,
                )
            )

        if decision == ApprovalDecision.REJECTED:
            self._record_event(
                session,
                project,
                event_type="production_gate_rejected",
                from_stage=stage,
                to_stage=stage,
                payload={"gate": gate.value, "notes": notes},
            )
            await session.flush()
            return await self.snapshot(session, project.id, owner_id)

        await self._advance_after_gate(session, project, gate)
        await session.flush()
        return await self.snapshot(session, project.id, owner_id)

    async def revise_artifact(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
        artifact_id: UUID,
        *,
        instruction: str,
        preserve: list[str],
        payload_patch: dict[str, Any],
    ) -> CinematicProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        artifact = await session.get(ProductionArtifactORM, artifact_id)
        if not artifact or artifact.project_id != project.id:
            raise AppError(
                code="ARTIFACT_NOT_FOUND",
                message="Production artifact not found.",
                status_code=404,
            )
        payload = dict(artifact.payload or {})
        payload.update(payload_patch)
        payload["revision_instruction"] = instruction
        payload["preserve"] = preserve
        artifact.state = ArtifactState.SUPERSEDED
        await self._create_artifact(
            session,
            project.id,
            ArtifactKind(artifact.kind),
            artifact.entity_id,
            payload,
            parent_revision_id=artifact.id,
            created_by="director_revision",
        )
        stage = self._review_stage_for_kind(ArtifactKind(artifact.kind))
        before = ProductionStage(project.production_stage)
        project.production_stage = stage
        project.status = ProjectStatus.AWAITING_HUMAN_REVIEW
        self._record_event(
            session,
            project,
            event_type="production_artifact_revised",
            from_stage=before,
            to_stage=stage,
            payload={
                "artifact_id": str(artifact.id),
                "instruction": instruction,
                "preserve": preserve,
            },
        )
        await session.flush()
        return await self.snapshot(session, project.id, owner_id)

    async def master_path(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
    ) -> Path:
        await self._get_owned(session, project_id, owner_id)
        artifact = await self._latest_artifact(
            session, project_id, ArtifactKind.DELIVERY, "project"
        )
        if not artifact:
            raise AppError(
                code="MASTER_NOT_READY",
                message="The cinematic master has not been assembled yet.",
                status_code=409,
            )
        local_path = (artifact.payload or {}).get("local_path")
        if not local_path:
            raise AppError(
                code="MASTER_NOT_AVAILABLE",
                message="The cinematic master is stored by an external provider.",
                status_code=409,
            )
        path = Path(local_path).resolve()
        allowed_root = local_cinematic_renderer.root
        if allowed_root not in path.parents or not path.is_file():
            raise AppError(
                code="MASTER_NOT_FOUND",
                message="The cinematic master file is unavailable.",
                status_code=404,
            )
        return path

    async def provider_package(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
    ) -> VideoServicePackage:
        project = await self._get_owned(session, project_id, owner_id)
        return await self._compile_provider_package(session, project)

    async def _compile_provider_package(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> VideoServicePackage:
        latest = await self._latest_artifacts(session, project.id)
        by_kind: dict[ArtifactKind, list[ProductionArtifactORM]] = {}
        for artifact in latest:
            by_kind.setdefault(ArtifactKind(artifact.kind), []).append(artifact)
        required = {
            ArtifactKind.SCRIPT,
            ArtifactKind.CHARACTER,
            ArtifactKind.LOCATION,
            ArtifactKind.VISUAL_BIBLE,
            ArtifactKind.SHOT,
        }
        missing = sorted(item.value for item in required if not by_kind.get(item))
        if missing:
            raise AppError(
                code="PROVIDER_PACKAGE_NOT_READY",
                message="The production plan is not ready for media generation.",
                status_code=409,
                details={"missing_artifact_kinds": missing},
            )
        return cinematic_video_service_compiler.compile(
            project_id=project.id,
            title=project.title,
            script=CinematicScript.model_validate(
                by_kind[ArtifactKind.SCRIPT][0].payload
            ),
            characters=[
                CharacterSpec.model_validate(item.payload)
                for item in by_kind[ArtifactKind.CHARACTER]
            ],
            location=LocationSpec.model_validate(
                by_kind[ArtifactKind.LOCATION][0].payload
            ),
            visual_bible=VisualBible.model_validate(
                by_kind[ArtifactKind.VISUAL_BIBLE][0].payload
            ),
            shots=[
                ShotSpec.model_validate(item.payload)
                for item in by_kind[ArtifactKind.SHOT]
            ],
        )

    async def sync(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
    ) -> CinematicProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        if self.settings.cinematic_media_mode == "services":
            await self._sync_character_reference(session, project)
            await self._sync_remote_video(session, project)
        await session.flush()
        return await self.snapshot(session, project.id, owner_id)

    async def asset_path(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
        asset_type: str,
        entity_id: str,
    ) -> tuple[Path, str]:
        await self._get_owned(session, project_id, owner_id)
        result = await session.execute(
            select(MediaAssetORM)
            .where(
                MediaAssetORM.project_id == project_id,
                MediaAssetORM.asset_type == asset_type,
                MediaAssetORM.metadata_["entity_id"].astext == _slug(entity_id),
            )
            .order_by(MediaAssetORM.created_at.desc())
            .limit(1)
        )
        asset = result.scalar_one_or_none()
        if not asset:
            raise AppError(
                code="PRODUCTION_ASSET_NOT_FOUND",
                message="Production asset not found.",
                status_code=404,
            )
        try:
            path = local_cinematic_renderer.resolve_asset(asset.storage_key)
        except FileNotFoundError as error:
            raise AppError(
                code="PRODUCTION_ASSET_MISSING",
                message="Production asset is unavailable.",
                status_code=404,
            ) from error
        return path, asset.mime_type

    async def provider_asset(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
        job_id: str,
        asset_id: str,
        version: int | None,
    ) -> tuple[bytes, str]:
        project = await self._get_owned(session, project_id, owner_id)
        task = await self._remote_video_task(session, project.id)
        if not task or (task.output_payload or {}).get("job_id") != job_id:
            raise AppError(
                code="REMOTE_ASSET_NOT_FOUND",
                message="Remote production asset not found.",
                status_code=404,
            )
        remote_state = (task.output_payload or {}).get("remote_state") or {}
        known_assets = remote_state.get("assets") or {}
        if asset_id not in known_assets:
            raise AppError(
                code="REMOTE_ASSET_NOT_FOUND",
                message="Remote production asset not found.",
                status_code=404,
            )
        try:
            return await self.video_client.asset(
                job_id=job_id,
                asset_id=asset_id,
                version=version,
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            raise self._provider_app_error(
                "The remote production asset could not be downloaded.",
                error,
            ) from error

    async def _advance_after_gate(
        self,
        session: AsyncSession,
        project: ProjectORM,
        gate: ApprovalGate,
    ) -> None:
        current = ProductionStage(project.production_stage)
        if gate == ApprovalGate.BRIEF:
            brief = CreativeBrief.model_validate(
                await self._artifact_payload(
                    session, project.id, ArtifactKind.CREATIVE_BRIEF
                )
            )
            source = await self._story_source(session, project.id)
            script_draft = await cinematic_director.draft_script(
                brief=brief,
                story=source,
                fallback=lambda: self._draft_script(
                    brief.model_dump(mode="json"),
                    source,
                ),
            )
            script_payload = script_draft.value.model_dump(mode="json")
            script_payload["generation_metadata"] = script_draft.metadata()
            await self._create_artifact(
                session,
                project.id,
                ArtifactKind.SCRIPT,
                "project",
                script_payload,
                created_by="script_agent",
            )
            target = ProductionStage.SCRIPT_REVIEW
        elif gate == ApprovalGate.SCRIPT:
            script = await self._artifact_payload(
                session, project.id, ArtifactKind.SCRIPT
            )
            await self._create_world(session, project, script)
            target = ProductionStage.WORLD_REVIEW
        elif gate == ApprovalGate.WORLD:
            await self._create_voices(session, project)
            target = ProductionStage.VOICE_REVIEW
        elif gate == ApprovalGate.VOICE:
            if self.settings.cinematic_media_mode == "services":
                await self._prepare_audio(session, project)
            await self._create_storyboard(session, project)
            target = ProductionStage.STORYBOARD_REVIEW
        elif gate == ApprovalGate.STORYBOARD:
            if self.settings.cinematic_media_mode == "services":
                remote_task = await self._remote_video_task(session, project.id)
                if remote_task and remote_task.status == "awaiting_approval":
                    await self._approve_remote_anchors(
                        session,
                        project,
                        remote_task,
                    )
                    target = ProductionStage.FINAL_GENERATION
                    project.status = ProjectStatus.GENERATING_MEDIA
                elif remote_task is None:
                    await self._submit_remote_video(session, project)
                    target = ProductionStage.PREVIEW_GENERATION
                    project.status = ProjectStatus.GENERATING_MEDIA
                else:
                    raise AppError(
                        code="REMOTE_VIDEO_NOT_REVIEWABLE",
                        message="The remote video job is not ready for this approval.",
                        status_code=409,
                        details={"task_status": remote_task.status},
                    )
            else:
                await self._generate_and_assemble(session, project)
                target = ProductionStage.FINAL_CUT_REVIEW
                project.status = ProjectStatus.FINAL_REVIEW
        elif gate == ApprovalGate.FINAL_CUT:
            target = ProductionStage.COMPLETED
            project.status = ProjectStatus.COMPLETED
            for artifact in await self._latest_artifacts(session, project.id):
                if ArtifactKind(artifact.kind) in GATE_KINDS[gate]:
                    artifact.state = ArtifactState.LOCKED
        else:
            raise AssertionError(f"Unsupported approval gate {gate}")

        project.production_stage = target
        self._record_event(
            session,
            project,
            event_type="production_gate_approved",
            from_stage=current,
            to_stage=target,
            payload={"gate": gate.value},
        )

    async def _create_world(
        self,
        session: AsyncSession,
        project: ProjectORM,
        script_payload: dict[str, Any],
    ) -> None:
        brief = CreativeBrief.model_validate(
            await self._artifact_payload(
                session,
                project.id,
                ArtifactKind.CREATIVE_BRIEF,
            )
        )
        script = CinematicScript.model_validate(script_payload)
        story = await self._story_source(session, project.id)
        world_draft = await cinematic_director.draft_world(
            brief=brief,
            script=script,
            story=story,
            fallback=self._draft_world,
        )
        world = world_draft.value
        metadata = world_draft.metadata()
        await self._prepare_world_media(session, project, world)
        for kind, entity_id, model in (
            (ArtifactKind.CHARACTER, world.character.entity_id, world.character),
            (ArtifactKind.LOCATION, world.location.entity_id, world.location),
            (ArtifactKind.PROP, world.prop.entity_id, world.prop),
            (ArtifactKind.VISUAL_BIBLE, "project", world.visual_bible),
        ):
            payload = model.model_dump(mode="json")
            payload["generation_metadata"] = metadata
            await self._create_artifact(
                session,
                project.id,
                kind,
                entity_id,
                payload,
                created_by="world_development_agent",
            )

    async def _prepare_world_media(
        self,
        session: AsyncSession,
        project: ProjectORM,
        world: WorldDraft,
    ) -> None:
        if self.settings.cinematic_media_mode == "local":
            for index, (asset_type, entity_id) in enumerate(
                (
                    ("character_portrait", world.character.entity_id),
                    ("location_plate", world.location.entity_id),
                    ("prop_reference", world.prop.entity_id),
                )
            ):
                path, metadata = await asyncio.to_thread(
                    local_cinematic_renderer.render_still,
                    project_id=project.id,
                    entity_id=entity_id,
                    color=local_cinematic_renderer.palette[index],
                )
                await self._record_media_asset(
                    session,
                    project,
                    asset_type=asset_type,
                    entity_id=entity_id,
                    path=path,
                    mime_type="image/png",
                    metadata={
                        **metadata,
                        "mode": "local_reference_slate",
                        "not_for_publication": True,
                    },
                )
            world.character.reference_status = "generated"
            world.character.preview_url = self._world_asset_url(
                project.id,
                "character_portrait",
                world.character.entity_id,
            )
            world.location.preview_url = self._world_asset_url(
                project.id,
                "location_plate",
                world.location.entity_id,
            )
            world.prop.preview_url = self._world_asset_url(
                project.id,
                "prop_reference",
                world.prop.entity_id,
            )
            return

        self._require_service_resources(
            "MEDIA_SERVICE_TOKEN",
            "CINEMATIC_WORKER_PROXY_TOKEN",
            "CHARACTER_SERVICE_TOKEN",
        )
        character_prompt = self._character_image_prompt(
            world.character,
            world.visual_bible,
        )
        location_prompt = self._location_image_prompt(
            world.location,
            world.visual_bible,
        )
        prop_prompt = self._prop_image_prompt(
            world.prop,
            world.visual_bible,
        )
        try:
            character_image, location_image, prop_image = await asyncio.gather(
                self.asset_client.generate_image(prompt=character_prompt),
                self.asset_client.generate_image(prompt=location_prompt),
                self.asset_client.generate_image(prompt=prop_prompt),
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            raise self._provider_app_error(
                "The cinematic world references could not be generated.",
                error,
            ) from error
        generated = (
            (
                "character_portrait",
                world.character.entity_id,
                character_image,
            ),
            ("location_plate", world.location.entity_id, location_image),
            ("prop_reference", world.prop.entity_id, prop_image),
        )
        for asset_type, entity_id, image in generated:
            path, metadata = await asyncio.to_thread(
                local_cinematic_renderer.write_asset,
                project_id=project.id,
                category="world",
                name=entity_id,
                suffix=".png",
                content=image.content,
            )
            await self._record_media_asset(
                session,
                project,
                asset_type=asset_type,
                entity_id=entity_id,
                path=path,
                mime_type=image.mime_type,
                metadata={
                    **metadata,
                    "provider": "gpt_image_2",
                    "model": image.model,
                    "request_id": image.request_id,
                    "usage": image.usage,
                },
            )

        try:
            character_job = await self.asset_client.create_character_job(
                image=character_image.content,
                mime_type=character_image.mime_type,
                idempotency_key=(
                    f"{project.id}:character:{world.character.entity_id}:v1"
                ),
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            raise self._provider_app_error(
                "The multi-angle character reference could not be started.",
                error,
            ) from error
        task = self._new_task(
            project,
            stage=ProductionStage.WORLD_REVIEW,
            operation="prepare_character_reference",
            provider="character_service",
            purpose=GenerationPurpose.KEYFRAME,
            input_payload={
                "character_id": world.character.entity_id,
                "portrait_sha256": hashlib.sha256(
                    character_image.content
                ).hexdigest(),
            },
        )
        task.status = "running"
        task.output_payload = {
            "job_id": character_job.job_id,
            "status": character_job.status,
        }
        session.add(task)
        world.character.provider_job_id = character_job.job_id
        world.character.reference_status = "generated"
        world.character.preview_url = self._world_asset_url(
            project.id,
            "character_portrait",
            world.character.entity_id,
        )
        world.location.preview_url = self._world_asset_url(
            project.id,
            "location_plate",
            world.location.entity_id,
        )
        world.prop.preview_url = self._world_asset_url(
            project.id,
            "prop_reference",
            world.prop.entity_id,
        )

    @staticmethod
    def _draft_world() -> WorldDraft:
        character = CharacterSpec(
            entity_id="char_protagonist",
            name="The Protagonist",
            narrative_role="protagonist",
            identity_description=(
                "A distinctive fictional performer with an expressive, readable face "
                "and a grounded screen presence."
            ),
            immutable_traits=[
                "same facial structure in every shot",
                "same hair silhouette",
                "same apparent age",
            ],
            wardrobe_states=["hero wardrobe — clean", "hero wardrobe — story-worn"],
            performance_notes=[
                "restrained physicality",
                "emotion communicated through gaze before gesture",
            ],
            prohibited_drift=[
                "no face substitution",
                "no wardrobe redesign",
                "no unexplained age change",
            ],
        )
        location = LocationSpec(
            entity_id="loc_primary",
            name="Primary Story World",
            geography=(
                "A legible cinematic environment with a foreground threshold, "
                "central action zone, and a persistent background landmark."
            ),
            landmarks=["entry threshold", "central action zone", "distant landmark"],
            palette=["charcoal", "weathered umber", "restrained crimson accent"],
            lighting_states=["soft directional dawn", "motivated practical night"],
            prohibited_drift=[
                "landmarks do not swap sides",
                "entry remains screen-left",
                "palette remains restrained",
            ],
        )
        prop = PropSpec(
            entity_id="prop_story_token",
            name="Story Token",
            story_function="Carries the protagonist's choice across the film.",
            materials=["aged metal", "worn leather"],
            continuity_states=["unclaimed", "held in right hand", "released"],
        )
        visual = VisualBible(
            palette=["near-black", "weathered warm neutral", "single crimson accent"],
            contrast="deep blacks with protected facial detail",
            lighting_grammar=[
                "one motivated key source",
                "negative fill for shape",
                "practical light must belong to the location",
            ],
            camera_grammar=[
                "composed locked frames before movement",
                "slow movement only when story state changes",
                "respect screen direction and the 30-degree rule",
            ],
            texture=[
                "subtle film grain",
                "natural material detail",
                "no digital gloss",
            ],
            negative_style_rules=[
                "no generic neon sci-fi treatment",
                "no excessive shallow depth of field",
                "no text or logos in generated footage",
            ],
        )
        return WorldDraft(
            character=character,
            location=location,
            prop=prop,
            visual_bible=visual,
        )

    async def _create_voices(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        characters = [
            artifact
            for artifact in await self._latest_artifacts(session, project.id)
            if ArtifactKind(artifact.kind) == ArtifactKind.CHARACTER
        ]
        for artifact in characters:
            character = CharacterSpec.model_validate(artifact.payload)
            voice = VoiceProfile(
                entity_id=f"voice_{_slug(character.name)}",
                character_entity_id=character.entity_id,
                character_name=character.name,
                description=(
                    "Grounded adult voice; intimate microphone presence; controlled "
                    "breath; emotional detail without theatrical exaggeration."
                ),
                delivery_rules=[
                    "allow short reflective pauses",
                    "do not rush the final word of a beat",
                    "keep intensity below shouting unless explicitly scripted",
                ],
            )
            await self._create_artifact(
                session,
                project.id,
                ArtifactKind.VOICE,
                voice.entity_id,
                voice.model_dump(mode="json"),
                created_by="voice_casting_agent",
            )

    async def _ensure_gate_ready(
        self,
        session: AsyncSession,
        project: ProjectORM,
        gate: ApprovalGate,
    ) -> None:
        if (
            self.settings.cinematic_media_mode != "services"
            or gate != ApprovalGate.WORLD
        ):
            return
        await self._sync_character_reference(session, project)
        task = await self._latest_task(
            session,
            project.id,
            "prepare_character_reference",
        )
        if not task or task.status != "completed":
            raise AppError(
                code="CHARACTER_REFERENCE_NOT_READY",
                message=(
                    "The multi-angle character reference is still being prepared. "
                    "Orpheus will refresh it automatically."
                ),
                status_code=409,
                details={"task_status": task.status if task else "missing"},
            )

    async def _sync_character_reference(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        task = await self._latest_task(
            session,
            project.id,
            "prepare_character_reference",
        )
        if not task or task.status in {"completed", "failed"}:
            return
        job_id = str((task.output_payload or {}).get("job_id") or "")
        if not job_id:
            task.status = "failed"
            task.error = "Character task has no provider job ID."
            return
        try:
            state = await self.asset_client.character_status(job_id)
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            task.output_payload = {
                **(task.output_payload or {}),
                "last_poll_error": type(error).__name__,
            }
            return
        task.output_payload = {
            **(task.output_payload or {}),
            "status": state.status,
            "stage": state.stage,
            "costs": state.costs,
        }
        task.actual_cost_usd = float(
            state.costs.get("total_observed_usd") or 0
        )
        if state.status in {"failed", "cancelled", "deleted"}:
            task.status = "failed"
            task.error = str(
                (state.error or {}).get("message")
                or "Character reference generation failed."
            )
            project.production_stage = ProductionStage.NEEDS_ATTENTION
            project.status = ProjectStatus.FAILED
            return
        if state.status not in {"completed", "completed_with_warnings"}:
            task.status = "running"
            return

        character_artifact = await self._latest_artifact(
            session,
            project.id,
            ArtifactKind.CHARACTER,
            str((task.input_payload or {}).get("character_id") or ""),
        )
        if not character_artifact:
            task.status = "failed"
            task.error = "Character artifact is missing."
            return
        character = CharacterSpec.model_validate(character_artifact.payload)
        try:
            angle_grid, mime_type = await self.asset_client.character_asset(
                job_id=job_id,
                asset_name="angle_grid",
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            task.output_payload = {
                **(task.output_payload or {}),
                "last_asset_error": type(error).__name__,
            }
            return
        path, metadata = await asyncio.to_thread(
            local_cinematic_renderer.write_asset,
            project_id=project.id,
            category="world",
            name=f"{character.entity_id}-angle-grid",
            suffix=".png",
            content=angle_grid,
        )
        await self._record_media_asset(
            session,
            project,
            asset_type="character_angle_grid",
            entity_id=character.entity_id,
            path=path,
            mime_type=mime_type,
            metadata={
                **metadata,
                "provider": "character_service",
                "provider_job_id": job_id,
                "missing_angles": state.missing_angles,
            },
        )
        character.reference_status = "approved"
        character.angle_grid_url = self._world_asset_url(
            project.id,
            "character_angle_grid",
            character.entity_id,
        )
        payload = character.model_dump(mode="json")
        payload["generation_metadata"] = (
            character_artifact.payload or {}
        ).get("generation_metadata", {})
        character_artifact.state = ArtifactState.SUPERSEDED
        await self._create_artifact(
            session,
            project.id,
            ArtifactKind.CHARACTER,
            character.entity_id,
            payload,
            parent_revision_id=character_artifact.id,
            created_by="character_service_adapter",
        )
        task.status = "completed"
        task.output_payload = {
            **(task.output_payload or {}),
            "angle_grid_sha256": metadata["sha256"],
        }
        project.actual_cost_usd = (
            project.actual_cost_usd or 0
        ) + task.actual_cost_usd

    async def _prepare_audio(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        profile = project.production_profile or {}
        if profile.get("narration_mode") == "silent":
            return
        existing = await self._latest_task(
            session,
            project.id,
            "render_cinematic_audio",
        )
        if existing and existing.status == "completed":
            return
        self._require_service_resources("AUDIO_SERVICE_TOKEN")
        script = CinematicScript.model_validate(
            await self._artifact_payload(
                session,
                project.id,
                ArtifactKind.SCRIPT,
            )
        )
        audio_script = self._compile_audio_script(script)
        task = self._new_task(
            project,
            stage=ProductionStage.VOICE_REVIEW,
            operation="render_cinematic_audio",
            provider="elevenlabs",
            purpose=GenerationPurpose.FINAL,
            input_payload={
                "script_sha256": hashlib.sha256(
                    audio_script.encode("utf-8")
                ).hexdigest(),
                "music": True,
            },
        )
        task.status = "running"
        session.add(task)
        try:
            render = await self.audio_client.render(
                script=audio_script,
                music=True,
            )
            audio_content, audio_mime = await self.audio_client.asset(
                render.audio_url
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            task.status = "failed"
            task.error = type(error).__name__
            raise self._provider_app_error(
                "Cinematic audio generation failed.",
                error,
            ) from error

        audio_suffix = ".wav" if "wav" in audio_mime else ".mp3"
        audio_path, audio_metadata = await asyncio.to_thread(
            local_cinematic_renderer.write_asset,
            project_id=project.id,
            category="audio",
            name="final-mix",
            suffix=audio_suffix,
            content=audio_content,
        )
        await self._record_media_asset(
            session,
            project,
            asset_type="audio_master",
            entity_id="project",
            path=audio_path,
            mime_type=audio_mime,
            metadata={
                **audio_metadata,
                "provider": "elevenlabs",
                "provider_job_id": render.job_id,
                "duration_seconds": render.duration_seconds,
                "has_music": render.has_music,
            },
        )
        audio_artifact = await self._create_artifact(
            session,
            project.id,
            ArtifactKind.AUDIO,
            "project",
            {
                "provider": "elevenlabs",
                "provider_job_id": render.job_id,
                "duration_seconds": render.duration_seconds,
                "has_music": render.has_music,
                "voices": render.voices,
                "audio_url": self._world_asset_url(
                    project.id,
                    "audio_master",
                    "project",
                ),
                "sha256": audio_metadata["sha256"],
            },
            created_by="audio_service_adapter",
        )
        captions_artifact_id: str | None = None
        if render.captions_url:
            captions_content, captions_mime = await self.audio_client.asset(
                render.captions_url
            )
            captions_path, captions_metadata = await asyncio.to_thread(
                local_cinematic_renderer.write_asset,
                project_id=project.id,
                category="audio",
                name="captions",
                suffix=".srt",
                content=captions_content,
            )
            await self._record_media_asset(
                session,
                project,
                asset_type="captions",
                entity_id="project",
                path=captions_path,
                mime_type=captions_mime,
                metadata={
                    **captions_metadata,
                    "provider": "elevenlabs",
                },
            )
            captions_artifact = await self._create_artifact(
                session,
                project.id,
                ArtifactKind.CAPTIONS,
                "project",
                {
                    "format": "srt",
                    "captions": render.captions,
                    "cue_sheet": render.cue_sheet,
                    "captions_url": self._world_asset_url(
                        project.id,
                        "captions",
                        "project",
                    ),
                    "sha256": captions_metadata["sha256"],
                },
                created_by="audio_service_adapter",
            )
            captions_artifact_id = str(captions_artifact.id)
        task.status = "completed"
        task.output_payload = {
            "artifact_id": str(audio_artifact.id),
            "captions_artifact_id": captions_artifact_id,
            "provider_job_id": render.job_id,
            "duration_seconds": render.duration_seconds,
        }

    async def _submit_remote_video(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        self._require_service_resources("MEDIA_SERVICE_TOKEN")
        package = await self._compile_provider_package(session, project)
        if not package.ready:
            raise AppError(
                code="PROVIDER_PACKAGE_BLOCKED",
                message="The approved production package has unresolved blockers.",
                status_code=409,
                details={"blockers": package.blockers},
            )
        storyboard = await self._latest_artifact(
            session,
            project.id,
            ArtifactKind.STORYBOARD,
            "project",
        )
        if not storyboard:
            raise AppError(
                code="STORYBOARD_MISSING",
                message="The approved storyboard is missing.",
                status_code=409,
            )
        idempotency_key = (
            f"{project.id}:remote-video:{storyboard.content_hash[:24]}"
        )
        task = self._new_task(
            project,
            stage=ProductionStage.PREVIEW_GENERATION,
            operation="orchestrate_remote_video",
            provider="orpheus_video_service",
            purpose=GenerationPurpose.FINAL,
            input_payload={
                "package": package.request,
                "trim_plan": [
                    item.model_dump(mode="json")
                    for item in package.trim_plan
                ],
            },
        )
        task.idempotency_key = idempotency_key
        task.status = "running"
        session.add(task)
        try:
            accepted = await self.video_client.create_job(
                package,
                idempotency_key=idempotency_key,
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            task.status = "failed"
            task.error = type(error).__name__
            raise self._provider_app_error(
                "The cinematic video job could not be submitted.",
                error,
            ) from error
        task.output_payload = {
            "job_id": str(accepted["job_id"]),
            "status": str(accepted.get("status") or "accepted"),
            "status_url": accepted.get("status_url"),
            "trim_plan": [
                item.model_dump(mode="json") for item in package.trim_plan
            ],
            "target_duration_seconds": package.target_duration_seconds,
            "generation_duration_seconds": package.generation_duration_seconds,
        }

    async def _approve_remote_anchors(
        self,
        session: AsyncSession,
        project: ProjectORM,
        task: ProductionTaskORM,
    ) -> None:
        output = task.output_payload or {}
        job_id = str(output.get("job_id") or "")
        state = output.get("remote_state") or {}
        assets = state.get("assets") or {}
        scenes = state.get("scenes") or []
        if not job_id or not scenes:
            raise AppError(
                code="REMOTE_ANCHORS_MISSING",
                message="Remote keyframes are not available for approval.",
                status_code=409,
            )
        for scene in scenes:
            if scene.get("status") != "awaiting_approval":
                continue
            approval_assets: list[dict[str, Any]] = []
            for asset_id in scene.get("asset_ids") or []:
                asset = assets.get(asset_id)
                if not asset:
                    continue
                current_version = int(asset.get("current_version") or 1)
                version = next(
                    (
                        item
                        for item in asset.get("versions") or []
                        if int(item.get("version") or 0) == current_version
                    ),
                    None,
                )
                if not version:
                    continue
                approval_assets.append(
                    {
                        "asset_id": asset_id,
                        "version": current_version,
                        "sha256": version["sha256"],
                    }
                )
            if not approval_assets:
                raise AppError(
                    code="REMOTE_ANCHORS_MISSING",
                    message=f"{scene.get('title', 'Scene')} has no keyframes.",
                    status_code=409,
                )
            await self.video_client.approve_scene(
                job_id=job_id,
                scene_id=str(scene["scene_id"]),
                scene_version=int(scene.get("scene_version") or 1),
                assets=approval_assets,
                actor_id=str(project.owner_id),
                idempotency_key=(
                    f"{project.id}:approve:{scene['scene_id']}:"
                    f"{scene.get('scene_version', 1)}"
                ),
                audio_version=scene.get("audio_version"),
            )
        task.status = "running"
        task.output_payload = {
            **output,
            "status": "generating_videos",
            "anchors_approved": True,
        }
        profile = dict(project.production_profile or {})
        profile["remote_anchor_review"] = False
        project.production_profile = profile

    async def _create_storyboard(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        script = CinematicScript.model_validate(
            await self._artifact_payload(session, project.id, ArtifactKind.SCRIPT)
        )
        camera_patterns = [
            ("wide", "eye level", 35, "locked frame"),
            ("medium", "three-quarter", 50, "slow lateral track"),
            ("close-up", "eye level", 75, "subtle push in"),
            ("medium wide", "low angle", 32, "measured handheld drift"),
            ("close-up", "eye level", 85, "locked frame"),
        ]
        shots: list[ShotSpec] = []
        previous = ["protagonist enters without the story token"]
        for index, beat in enumerate(script.beats, start=1):
            size, angle, lens, movement = camera_patterns[
                (index - 1) % len(camera_patterns)
            ]
            continuity_out = [
                f"emotional state resolves to {beat.emotional_state}",
                (
                    "story token remains in right hand"
                    if index < len(script.beats)
                    else "story token is released"
                ),
            ]
            shot = ShotSpec(
                entity_id=f"shot_{index:03d}",
                sequence=index,
                scene_beat_sequence=beat.sequence,
                title=beat.title,
                story_function=beat.story_function,
                duration_seconds=beat.duration_seconds,
                character_ids=["char_protagonist"],
                location_id="loc_primary",
                prop_ids=["prop_story_token"],
                action_beats=[
                    ShotBeat(at_seconds=0.0, action=beat.action),
                    ShotBeat(
                        at_seconds=max(0.5, beat.duration_seconds * 0.65),
                        action=f"Settle into {beat.emotional_state} without a cut.",
                    ),
                ],
                shot_size=size,
                camera_angle=angle,
                lens_mm=lens,
                camera_movement=movement,
                lighting="motivated directional key with restrained crimson practical",
                continuity_in=previous,
                continuity_out=continuity_out,
                must=[
                    "preserve the approved protagonist identity",
                    "preserve location landmarks and screen direction",
                    "show exactly one primary action",
                ],
                may_vary=["micro-expression", "background atmospheric motion"],
                must_not=[
                    "no extra people",
                    "no wardrobe change",
                    "no prop hand swap",
                    "no internal cut",
                    "no text",
                ],
                prompt=self._compile_shot_prompt(beat, size, angle, lens, movement),
            )
            previous = continuity_out
            shots.append(shot)
            await self._create_artifact(
                session,
                project.id,
                ArtifactKind.SHOT,
                shot.entity_id,
                shot.model_dump(mode="json"),
                created_by="shot_compiler",
            )

        storyboard = {
            "title": script.title,
            "duration_seconds": script.total_duration_seconds,
            "shot_ids": [shot.entity_id for shot in shots],
            "approval_summary": (
                "Identity, geography, coverage, timing, and edit points are ready "
                "for motion testing."
            ),
            "estimated_generation_cost_usd": round(len(shots) * 1.75, 2),
        }
        project.estimated_cost_usd = storyboard["estimated_generation_cost_usd"]
        self._enforce_budget(project)
        await self._create_artifact(
            session,
            project.id,
            ArtifactKind.STORYBOARD,
            "project",
            storyboard,
            created_by="shot_compiler",
        )

    async def _sync_remote_video(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        task = await self._remote_video_task(session, project.id)
        if not task or task.status in {"completed", "failed"}:
            return
        output = task.output_payload or {}
        job_id = str(output.get("job_id") or "")
        if not job_id:
            task.status = "failed"
            task.error = "Remote video task has no provider job ID."
            return
        try:
            state = await self.video_client.status(job_id)
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            task.output_payload = {
                **output,
                "last_poll_error": type(error).__name__,
            }
            return

        remote_status = str(state.get("status") or "unknown")
        task.output_payload = {
            **output,
            "status": remote_status,
            "remote_state": state,
        }
        costs = state.get("costs") or {}
        task.actual_cost_usd = float(costs.get("total_observed_usd") or 0)
        if remote_status in {"failed", "cancelled"}:
            task.status = "failed"
            task.error = str(
                (state.get("error") or {}).get("message")
                or f"Remote video job {remote_status}."
            )
            project.production_stage = ProductionStage.NEEDS_ATTENTION
            project.status = ProjectStatus.FAILED
            return
        if remote_status == "needs_attention":
            task.status = "needs_attention"
            project.production_stage = ProductionStage.NEEDS_ATTENTION
            project.status = ProjectStatus.REVISION_REQUIRED
            return
        if remote_status == "awaiting_scene_approval":
            state_version = int(state.get("state_version") or 1)
            if output.get("anchor_state_version") != state_version:
                current = await self._latest_artifact(
                    session,
                    project.id,
                    ArtifactKind.STORYBOARD,
                    "provider_anchors",
                )
                if current:
                    current.state = ArtifactState.SUPERSEDED
                anchor_payload = self._remote_anchor_payload(
                    project.id,
                    job_id,
                    state,
                )
                await self._create_artifact(
                    session,
                    project.id,
                    ArtifactKind.STORYBOARD,
                    "provider_anchors",
                    anchor_payload,
                    parent_revision_id=current.id if current else None,
                    created_by="video_service_adapter",
                )
                task.output_payload = {
                    **(task.output_payload or {}),
                    "anchor_state_version": state_version,
                }
            task.status = "awaiting_approval"
            project.production_stage = ProductionStage.STORYBOARD_REVIEW
            project.status = ProjectStatus.AWAITING_HUMAN_REVIEW
            profile = dict(project.production_profile or {})
            profile["remote_anchor_review"] = True
            project.production_profile = profile
            return
        if remote_status == "assembling":
            task.status = "running"
            project.production_stage = ProductionStage.EDIT_ASSEMBLY
            project.status = ProjectStatus.GENERATING_MEDIA
            return
        if remote_status == "completed":
            await self._assemble_remote_delivery(
                session,
                project,
                task,
                state,
            )
            return
        task.status = "running"
        project.status = ProjectStatus.GENERATING_MEDIA
        if remote_status in {
            "generating_videos",
            "critic_evaluating",
        }:
            project.production_stage = ProductionStage.FINAL_GENERATION
        else:
            project.production_stage = ProductionStage.PREVIEW_GENERATION

    async def _assemble_remote_delivery(
        self,
        session: AsyncSession,
        project: ProjectORM,
        task: ProductionTaskORM,
        state: dict[str, Any],
    ) -> None:
        job_id = str(state["job_id"])
        asset_id = state.get("final_video_asset_id")
        if not asset_id:
            task.status = "failed"
            task.error = "Completed remote job has no final video asset."
            project.production_stage = ProductionStage.NEEDS_ATTENTION
            return
        asset = (state.get("assets") or {}).get(asset_id) or {}
        version = int(asset.get("current_version") or 1)
        try:
            video_content, video_mime = await self.video_client.asset(
                job_id=job_id,
                asset_id=str(asset_id),
                version=version,
            )
        except (httpx.HTTPError, RuntimeError, ValueError) as error:
            task.output_payload = {
                **(task.output_payload or {}),
                "last_asset_error": type(error).__name__,
            }
            return
        try:
            source_path, source_metadata = await asyncio.to_thread(
                local_cinematic_renderer.write_asset,
                project_id=project.id,
                category="provider",
                name="remote-master-source",
                suffix=".mp4",
                content=video_content,
            )
        except (OSError, RuntimeError, ValueError) as error:
            task.status = "failed"
            task.error = f"Provider master storage failed: {type(error).__name__}"
            project.production_stage = ProductionStage.NEEDS_ATTENTION
            project.status = ProjectStatus.FAILED
            return
        await self._record_media_asset(
            session,
            project,
            asset_type="provider_video_master",
            entity_id="project",
            path=source_path,
            mime_type=video_mime,
            metadata={
                **source_metadata,
                "provider": "veo_3_1",
                "provider_job_id": job_id,
                "provider_asset_id": asset_id,
                "provider_asset_version": version,
            },
        )
        audio_asset = await self._latest_media_asset(
            session,
            project.id,
            "audio_master",
            "project",
        )
        try:
            narration_path = (
                local_cinematic_renderer.resolve_asset(audio_asset.storage_key)
                if audio_asset
                else None
            )
            project.production_stage = ProductionStage.EDIT_ASSEMBLY
            master_path, render_metadata = await asyncio.to_thread(
                local_cinematic_renderer.conform_provider_master,
                project_id=project.id,
                source_video=source_path,
                target_duration_seconds=float(
                    project.target_duration_seconds or 45
                ),
                narration_audio=narration_path,
            )
        except (OSError, RuntimeError, ValueError) as error:
            task.status = "failed"
            task.error = f"Final conformance failed: {type(error).__name__}"
            project.production_stage = ProductionStage.NEEDS_ATTENTION
            project.status = ProjectStatus.FAILED
            return
        shots = [
            ShotSpec.model_validate(item.payload)
            for item in await self._latest_artifacts(session, project.id)
            if ArtifactKind(item.kind) == ArtifactKind.SHOT
        ]
        shots.sort(key=lambda item: item.sequence)
        scene_by_id = {
            str(item.get("scene_id")): item for item in state.get("scenes") or []
        }
        final_artifacts: list[ProductionArtifactORM] = []
        for shot in shots:
            remote_scene = scene_by_id.get(shot.entity_id, {})
            candidate = GenerationCandidate(
                candidate_id=f"{job_id}:{shot.entity_id}",
                shot_id=shot.entity_id,
                purpose=GenerationPurpose.FINAL,
                provider="veo_3_1",
                model=str(
                    (state.get("model_versions") or {}).get("video")
                    or "veo-3.1"
                ),
                status="completed",
                media_url=(
                    self._provider_asset_url(
                        project.id,
                        job_id,
                        str(remote_scene["completed_video_asset_id"]),
                    )
                    if remote_scene.get("completed_video_asset_id")
                    else None
                ),
                prompt=shot.prompt,
                scores=self._scene_scores(remote_scene),
                passed=True,
                estimated_cost_usd=0,
            )
            final_artifacts.append(
                await self._create_artifact(
                    session,
                    project.id,
                    ArtifactKind.FINAL_CLIP,
                    shot.entity_id,
                    candidate.model_dump(mode="json"),
                    created_by="video_service_adapter",
                )
            )

        timeline = EditTimeline(
            duration_seconds=float(project.target_duration_seconds or 45),
            clips=[
                {
                    "shot_id": shot.entity_id,
                    "source_artifact_id": str(artifact.id),
                    "duration_seconds": shot.duration_seconds,
                    "transition": "cut",
                }
                for shot, artifact in zip(shots, final_artifacts, strict=True)
            ],
            audio_tracks=[
                {
                    "kind": "provider_native",
                    "status": (
                        "mixed_at_minus_13db"
                        if render_metadata["native_audio_preserved"]
                        else "unavailable"
                    ),
                },
                {
                    "kind": "narration_music_mix",
                    "status": "mixed" if narration_path else "not_requested",
                },
            ],
            finishing={
                "color": "approved visual bible",
                "frame_rate": 24,
                "loudness_target_lufs": -14,
                "provider_trim_plan": (task.output_payload or {}).get(
                    "trim_plan",
                    [],
                ),
            },
        )
        timeline_artifact = await self._create_artifact(
            session,
            project.id,
            ArtifactKind.EDIT_TIMELINE,
            "project",
            timeline.model_dump(mode="json"),
            created_by="editorial_assembler",
        )
        captions = await self._latest_artifact(
            session,
            project.id,
            ArtifactKind.CAPTIONS,
            "project",
        )
        master_url = f"/v1/cinematic/projects/{project.id}/master"
        delivery_payload = DeliveryManifest(
            master_url=master_url,
            duration_seconds=timeline.duration_seconds,
            captions_url=(
                str((captions.payload or {}).get("captions_url"))
                if captions
                else None
            ),
            timeline_artifact_id=timeline_artifact.id,
            provenance={
                **render_metadata,
                "mode": "provider_cinematic_render",
                "not_for_publication": False,
                "video_provider": "veo_3_1",
                "video_job_id": job_id,
                "costs": state.get("costs") or {},
                "provider_events": state.get("provider_events") or [],
            },
        ).model_dump(mode="json")
        delivery_payload["local_path"] = master_path.as_posix()
        delivery_artifact = await self._create_artifact(
            session,
            project.id,
            ArtifactKind.DELIVERY,
            "project",
            delivery_payload,
            created_by="delivery_service",
        )
        task.status = "completed"
        task.output_payload = {
            **(task.output_payload or {}),
            "artifact_id": str(delivery_artifact.id),
            "master_url": master_url,
            "source_sha256": source_metadata["sha256"],
            "master_sha256": render_metadata["sha256"],
        }
        project.actual_cost_usd = float(
            (project.actual_cost_usd or 0) + task.actual_cost_usd
        )
        project.production_stage = ProductionStage.FINAL_CUT_REVIEW
        project.status = ProjectStatus.FINAL_REVIEW
        self._record_event(
            session,
            project,
            event_type="remote_cinematic_master_ready",
            from_stage=ProductionStage.EDIT_ASSEMBLY,
            to_stage=ProductionStage.FINAL_CUT_REVIEW,
            payload={"video_job_id": job_id},
        )

    async def _generate_and_assemble(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> None:
        shots = [
            ShotSpec.model_validate(artifact.payload)
            for artifact in await self._latest_artifacts(session, project.id)
            if ArtifactKind(artifact.kind) == ArtifactKind.SHOT
        ]
        shots.sort(key=lambda item: item.sequence)

        project.production_stage = ProductionStage.PREVIEW_GENERATION
        preview_artifacts: list[ProductionArtifactORM] = []
        for shot in shots:
            task = self._new_task(
                project,
                stage=ProductionStage.PREVIEW_GENERATION,
                operation="generate_motion_preview",
                provider="local_simulator",
                purpose=GenerationPurpose.PREVIEW,
                input_payload={"shot_id": shot.entity_id, "prompt": shot.prompt},
            )
            session.add(task)
            preview = GenerationCandidate(
                candidate_id=f"preview_{shot.entity_id}",
                shot_id=shot.entity_id,
                purpose=GenerationPurpose.PREVIEW,
                provider="local_simulator",
                model="slate-v1",
                status="completed",
                prompt=shot.prompt,
                scores={
                    "identity": 1.0,
                    "continuity": 1.0,
                    "action": 1.0,
                    "temporal_stability": 1.0,
                },
                passed=True,
            )
            artifact = await self._create_artifact(
                session,
                project.id,
                ArtifactKind.PREVIEW_CLIP,
                shot.entity_id,
                preview.model_dump(mode="json"),
                created_by="local_media_adapter",
            )
            preview_artifacts.append(artifact)
            task.status = "completed"
            task.output_payload = {"artifact_id": str(artifact.id), "passed": True}

        project.production_stage = ProductionStage.FINAL_GENERATION
        final_artifacts: list[ProductionArtifactORM] = []
        for shot in shots:
            task = self._new_task(
                project,
                stage=ProductionStage.FINAL_GENERATION,
                operation="generate_final_clip",
                provider="local_simulator",
                purpose=GenerationPurpose.FINAL,
                input_payload={"shot_id": shot.entity_id, "prompt": shot.prompt},
            )
            session.add(task)
            candidate = GenerationCandidate(
                candidate_id=f"final_{shot.entity_id}",
                shot_id=shot.entity_id,
                purpose=GenerationPurpose.FINAL,
                provider="local_simulator",
                model="slate-v1",
                status="completed",
                prompt=shot.prompt,
                scores={
                    "identity": 1.0,
                    "asset_fidelity": 1.0,
                    "action": 1.0,
                    "continuity": 1.0,
                    "audio": 1.0,
                },
                passed=True,
            )
            artifact = await self._create_artifact(
                session,
                project.id,
                ArtifactKind.FINAL_CLIP,
                shot.entity_id,
                candidate.model_dump(mode="json"),
                created_by="local_media_adapter",
            )
            final_artifacts.append(artifact)
            task.status = "completed"
            task.output_payload = {"artifact_id": str(artifact.id), "passed": True}

        project.production_stage = ProductionStage.EDIT_ASSEMBLY
        render_task = self._new_task(
            project,
            stage=ProductionStage.EDIT_ASSEMBLY,
            operation="assemble_cinematic_master",
            provider="local_ffmpeg",
            purpose=GenerationPurpose.FINAL,
            input_payload={"shot_ids": [shot.entity_id for shot in shots]},
        )
        render_task.status = "running"
        session.add(render_task)
        await session.flush()
        path, render_metadata = await asyncio.to_thread(
            local_cinematic_renderer.render,
            project_id=project.id,
            title=project.title,
            shots=[shot.model_dump(mode="json") for shot in shots],
        )
        master_url = f"/v1/cinematic/projects/{project.id}/master"
        timeline = EditTimeline(
            duration_seconds=sum(shot.duration_seconds for shot in shots),
            clips=[
                {
                    "shot_id": shot.entity_id,
                    "source_artifact_id": str(artifact.id),
                    "duration_seconds": shot.duration_seconds,
                    "transition": "cut",
                }
                for shot, artifact in zip(shots, final_artifacts, strict=True)
            ],
            audio_tracks=[
                {"kind": "dialogue", "status": "planned"},
                {"kind": "ambience", "status": "local_preview"},
                {"kind": "music", "status": "planned"},
            ],
            finishing={
                "color": "project visual bible",
                "grain": "subtle",
                "captions": "delivery dependent",
                "loudness_target_lufs": -14,
            },
        )
        timeline_artifact = await self._create_artifact(
            session,
            project.id,
            ArtifactKind.EDIT_TIMELINE,
            "project",
            timeline.model_dump(mode="json"),
            created_by="editorial_assembler",
        )
        delivery = DeliveryManifest(
            master_url=master_url,
            duration_seconds=timeline.duration_seconds,
            timeline_artifact_id=timeline_artifact.id,
            provenance={
                **render_metadata,
                "mode": "local_validation_render",
                "not_for_publication": True,
            },
        ).model_dump(mode="json")
        delivery["local_path"] = path.as_posix()
        delivery_artifact = await self._create_artifact(
            session,
            project.id,
            ArtifactKind.DELIVERY,
            "project",
            delivery,
            created_by="delivery_service",
        )
        render_task.status = "completed"
        render_task.output_payload = {
            "artifact_id": str(delivery_artifact.id),
            "master_url": master_url,
            **render_metadata,
        }

    async def _record_media_asset(
        self,
        session: AsyncSession,
        project: ProjectORM,
        *,
        asset_type: str,
        entity_id: str,
        path: Path,
        mime_type: str,
        metadata: dict[str, Any],
    ) -> MediaAssetORM:
        asset = MediaAssetORM(
            project_id=project.id,
            asset_type=asset_type,
            storage_key=local_cinematic_renderer.storage_key(path),
            mime_type=mime_type,
            checksum=str(metadata.get("sha256") or "") or None,
            metadata_={
                **metadata,
                "entity_id": _slug(entity_id),
                "source_entity_id": entity_id,
            },
        )
        session.add(asset)
        await session.flush()
        return asset

    async def _latest_media_asset(
        self,
        session: AsyncSession,
        project_id: UUID,
        asset_type: str,
        entity_id: str,
    ) -> MediaAssetORM | None:
        result = await session.execute(
            select(MediaAssetORM)
            .where(
                MediaAssetORM.project_id == project_id,
                MediaAssetORM.asset_type == asset_type,
                MediaAssetORM.metadata_["entity_id"].astext == _slug(entity_id),
            )
            .order_by(MediaAssetORM.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _latest_task(
        self,
        session: AsyncSession,
        project_id: UUID,
        operation: str,
    ) -> ProductionTaskORM | None:
        result = await session.execute(
            select(ProductionTaskORM)
            .where(
                ProductionTaskORM.project_id == project_id,
                ProductionTaskORM.operation == operation,
            )
            .order_by(ProductionTaskORM.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _remote_video_task(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> ProductionTaskORM | None:
        return await self._latest_task(
            session,
            project_id,
            "orchestrate_remote_video",
        )

    @staticmethod
    def _world_asset_url(
        project_id: UUID,
        asset_type: str,
        entity_id: str,
    ) -> str:
        return (
            f"/v1/cinematic/projects/{project_id}/assets/"
            f"{_slug(asset_type)}/{_slug(entity_id)}"
        )

    @staticmethod
    def _provider_asset_url(
        project_id: UUID,
        job_id: str,
        asset_id: str,
        *,
        version: int | None = None,
    ) -> str:
        base = (
            f"/v1/cinematic/projects/{project_id}/provider-assets/"
            f"{job_id}/{asset_id}"
        )
        return f"{base}?version={version}" if version else base

    def _require_service_resources(self, *names: str) -> None:
        missing = [
            name
            for name in names
            if not getattr(self.settings, name.lower(), None)
        ]
        if missing:
            raise AppError(
                code="CINEMATIC_SERVICE_CONFIGURATION_MISSING",
                message=(
                    "The service-backed cinematic pipeline is not configured."
                ),
                status_code=503,
                details={"missing_resources": missing},
            )

    @staticmethod
    def _provider_app_error(message: str, error: Exception) -> AppError:
        response = getattr(error, "response", None)
        status_code = getattr(response, "status_code", None)
        return AppError(
            code="CINEMATIC_PROVIDER_ERROR",
            message=message,
            status_code=502,
            details={
                "provider_error": type(error).__name__,
                **(
                    {"provider_status_code": int(status_code)}
                    if isinstance(status_code, int)
                    else {}
                ),
            },
        )

    @staticmethod
    def _character_image_prompt(
        character: CharacterSpec,
        bible: VisualBible,
    ) -> str:
        return (
            "Create a production-ready fictional character identity portrait, "
            "waist-up, neutral pose, direct readable face, 16:9 canvas. "
            f"Identity: {character.identity_description}. "
            f"Immutable traits: {'; '.join(character.immutable_traits)}. "
            f"Wardrobe: {character.wardrobe_states[0]}. "
            f"Medium: {bible.medium}. Palette: {', '.join(bible.palette)}. "
            f"Lighting: {'; '.join(bible.lighting_grammar)}. "
            "No text, watermark, duplicate person, celebrity likeness, or collage."
        )

    @staticmethod
    def _location_image_prompt(
        location: LocationSpec,
        bible: VisualBible,
    ) -> str:
        return (
            "Create a clean cinematic location reference plate with no people, "
            "16:9, wide establishing composition, stable production geography. "
            f"Location: {location.name}. Geography: {location.geography}. "
            f"Landmarks: {'; '.join(location.landmarks)}. "
            f"Palette: {', '.join(location.palette or bible.palette)}. "
            f"Lighting: {'; '.join(location.lighting_states)}. "
            "No text, watermark, signage, collage, or impossible architecture."
        )

    @staticmethod
    def _prop_image_prompt(prop: PropSpec, bible: VisualBible) -> str:
        return (
            "Create a single hero-prop continuity reference on a simple dark "
            "studio surface, centered, three-quarter product view, 16:9 canvas. "
            f"Object: {prop.name}. Story function: {prop.story_function}. "
            f"Materials: {', '.join(prop.materials)}. "
            f"Continuity states: {'; '.join(prop.continuity_states)}. "
            f"Texture language: {', '.join(bible.texture)}. "
            "Exactly one object. No hands, people, text, labels, or watermark."
        )

    @staticmethod
    def _compile_audio_script(script: CinematicScript) -> str:
        lines: list[str] = []
        for beat in script.beats:
            lines.append(f"[SCENE {beat.sequence} — {beat.title}]")
            if beat.narration:
                lines.append(beat.narration)
            for turn in beat.dialogue:
                text = str(turn.get("text") or "").strip()
                if not text:
                    continue
                speaker = str(
                    turn.get("speaker")
                    or turn.get("character")
                    or turn.get("name")
                    or "Protagonist"
                ).strip()
                lines.append(f"{speaker}: {text}")
            if not beat.narration and not beat.dialogue:
                lines.append(beat.action)
            lines.append("")
        return "\n".join(lines).strip()

    def _remote_anchor_payload(
        self,
        project_id: UUID,
        job_id: str,
        state: dict[str, Any],
    ) -> dict[str, Any]:
        assets = state.get("assets") or {}
        review_scenes: list[dict[str, Any]] = []
        for scene in state.get("scenes") or []:
            scene_assets: list[dict[str, Any]] = []
            for asset_id in scene.get("asset_ids") or []:
                asset = assets.get(asset_id) or {}
                current_version = int(asset.get("current_version") or 1)
                version = next(
                    (
                        item
                        for item in asset.get("versions") or []
                        if int(item.get("version") or 0) == current_version
                    ),
                    {},
                )
                scene_assets.append(
                    {
                        "asset_id": asset_id,
                        "kind": asset.get("kind"),
                        "version": current_version,
                        "sha256": version.get("sha256"),
                        "mime_type": version.get("mime_type", "image/png"),
                        "preview_url": self._provider_asset_url(
                            project_id,
                            job_id,
                            str(asset_id),
                            version=current_version,
                        ),
                        "prompt": version.get("prompt"),
                        "shared_by": asset.get("shared_by") or [],
                    }
                )
            review_scenes.append(
                {
                    "scene_id": scene.get("scene_id"),
                    "sequence": scene.get("sequence_number"),
                    "title": scene.get("title"),
                    "scene_version": scene.get("scene_version", 1),
                    "status": scene.get("status"),
                    "assets": scene_assets,
                }
            )
        return {
            "provider_job_id": job_id,
            "provider_state_version": state.get("state_version"),
            "review_type": "generated_keyframes",
            "scenes": review_scenes,
            "approval_summary": (
                "Generated start and end frames are ready for identity, "
                "geography, action, and continuity approval."
            ),
        }

    @staticmethod
    def _scene_scores(scene: dict[str, Any]) -> dict[str, float]:
        reports = [
            item.get("critic")
            for item in scene.get("video_attempts") or []
            if item.get("critic")
        ]
        report = reports[-1] if reports else {}
        mappings = {
            "identity": "identity_score",
            "anchor": "anchor_score",
            "continuity": "continuity_score",
            "action": "action_score",
            "camera": "camera_score",
            "dialogue": "dialogue_score",
            "overall": "overall_score",
        }
        return {
            output: float(report[source])
            for output, source in mappings.items()
            if report.get(source) is not None
        }

    async def _create_artifact(
        self,
        session: AsyncSession,
        project_id: UUID,
        kind: ArtifactKind,
        entity_id: str,
        payload: dict[str, Any],
        *,
        parent_revision_id: UUID | None = None,
        created_by: str,
    ) -> ProductionArtifactORM:
        revision_result = await session.execute(
            select(func.max(ProductionArtifactORM.revision)).where(
                ProductionArtifactORM.project_id == project_id,
                ProductionArtifactORM.kind == kind,
                ProductionArtifactORM.entity_id == entity_id,
            )
        )
        revision = int(revision_result.scalar_one_or_none() or 0) + 1
        artifact = ProductionArtifactORM(
            project_id=project_id,
            kind=kind,
            entity_id=entity_id,
            revision=revision,
            state=ArtifactState.CANDIDATE,
            payload=payload,
            content_hash=_payload_hash(payload),
            parent_revision_id=parent_revision_id,
            created_by=created_by,
        )
        session.add(artifact)
        await session.flush()
        return artifact

    async def _latest_artifacts(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> list[ProductionArtifactORM]:
        result = await session.execute(
            select(ProductionArtifactORM)
            .where(ProductionArtifactORM.project_id == project_id)
            .order_by(
                ProductionArtifactORM.kind,
                ProductionArtifactORM.entity_id,
                ProductionArtifactORM.revision.desc(),
            )
        )
        latest: dict[tuple[str, str], ProductionArtifactORM] = {}
        for row in result.scalars().all():
            latest.setdefault((row.kind, row.entity_id), row)
        return sorted(
            latest.values(),
            key=lambda item: (item.kind, item.entity_id),
        )

    async def _latest_artifact(
        self,
        session: AsyncSession,
        project_id: UUID,
        kind: ArtifactKind,
        entity_id: str = "project",
    ) -> ProductionArtifactORM | None:
        result = await session.execute(
            select(ProductionArtifactORM)
            .where(
                ProductionArtifactORM.project_id == project_id,
                ProductionArtifactORM.kind == kind,
                ProductionArtifactORM.entity_id == entity_id,
            )
            .order_by(ProductionArtifactORM.revision.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _artifact_payload(
        self,
        session: AsyncSession,
        project_id: UUID,
        kind: ArtifactKind,
        entity_id: str = "project",
    ) -> dict[str, Any]:
        artifact = await self._latest_artifact(session, project_id, kind, entity_id)
        if not artifact:
            raise AppError(
                code="PRODUCTION_ARTIFACT_MISSING",
                message=f"Required {kind.value} artifact is missing.",
                status_code=409,
            )
        return artifact.payload or {}

    async def _story_source(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> str:
        result = await session.execute(
            select(SourceAssetORM)
            .where(
                SourceAssetORM.project_id == project_id,
                SourceAssetORM.source_type == SourceType.TEXT,
            )
            .order_by(SourceAssetORM.created_at)
            .limit(1)
        )
        source = result.scalar_one_or_none()
        if not source or not source.normalized_text:
            raise AppError(
                code="STORY_SOURCE_MISSING",
                message="The project story source is missing.",
                status_code=409,
            )
        return source.normalized_text

    async def _get_owned(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: UUID,
    ) -> ProjectORM:
        result = await session.execute(
            select(ProjectORM).where(
                ProjectORM.id == project_id,
                ProjectORM.owner_id == owner_id,
                ProjectORM.deleted_at.is_(None),
            )
        )
        project = result.scalar_one_or_none()
        if not project:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Cinematic project not found.",
                status_code=404,
            )
        return project

    @staticmethod
    def _draft_brief(data: CinematicProjectCreate) -> CreativeBrief:
        sentences = _sentences(data.story)
        while len(sentences) < 3:
            sentences.append(sentences[-1] if sentences else data.story)
        return CreativeBrief(
            title=data.title,
            logline=sentences[0][:280],
            story_spine=[
                sentences[0][:360],
                sentences[len(sentences) // 2][:360],
                sentences[-1][:360],
            ],
            protagonist="The Protagonist",
            objective="Complete the central action described by the story.",
            obstacle="The story's conflict makes that action personally costly.",
            emotional_change="Moves from uncertainty to a deliberate final choice.",
            genre=data.genre,
            tone=data.tone,
            audience=data.target_audience,
            duration_seconds=data.target_duration_seconds,
            narration_mode=data.narration_mode,
            assumptions=[
                "The cast is fictional unless the user supplies documented rights.",
                "The first master is 16:9, 1080p, and 24 fps.",
                "One protagonist, one primary world, and one hero prop anchor continuity.",
            ],
        )

    @staticmethod
    def _draft_script(
        brief_payload: dict[str, Any],
        story: str,
    ) -> CinematicScript:
        brief = CreativeBrief.model_validate(brief_payload)
        sentences = _sentences(story)
        if not sentences:
            sentences = brief.story_spine
        groups: list[str] = []
        for index in range(5):
            start = round(index * len(sentences) / 5)
            end = round((index + 1) * len(sentences) / 5)
            selection = sentences[start:end] or [
                sentences[min(index, len(sentences) - 1)]
            ]
            groups.append(" ".join(selection))
        duration = brief.duration_seconds / 5
        functions = [
            ("Threshold", "Establish the protagonist, desire, and world.", "uncertain"),
            ("Pressure", "Make the obstacle visible and unavoidable.", "tense"),
            ("Choice", "Force an irreversible decision.", "resolved"),
            ("Consequence", "Reveal the cost of the decision.", "exposed"),
            (
                "Afterimage",
                "Land the emotional change in one final image.",
                "transformed",
            ),
        ]
        beats = [
            ScriptBeat(
                sequence=index,
                title=title,
                story_function=story_function,
                action=groups[index - 1][:600],
                emotional_state=emotion,
                duration_seconds=duration,
                narration=groups[index - 1][:280],
            )
            for index, (title, story_function, emotion) in enumerate(functions, start=1)
        ]
        return CinematicScript(
            title=brief.title,
            logline=brief.logline,
            total_duration_seconds=brief.duration_seconds,
            beats=beats,
            continuity_facts=[
                "The protagonist's identity and base wardrobe remain fixed.",
                "The story token changes state only at scripted beats.",
                "Screen direction remains left-to-right until the final choice.",
                "The visual palette may intensify but must not change genre.",
            ],
        )

    @staticmethod
    def _compile_shot_prompt(
        beat: ScriptBeat,
        size: str,
        angle: str,
        lens: int,
        movement: str,
    ) -> str:
        settle = max(0.5, beat.duration_seconds * 0.65)
        return (
            "@protagonist = approved identity portrait plus approved body/wardrobe.\n"
            "@location = approved primary-world plate and geography map.\n"
            "@story_token = approved recurring hero prop.\n\n"
            f"Scene context: {beat.story_function} {beat.action}\n\n"
            "Technical look: grounded cinematic live action; deep blacks with "
            "protected facial detail; subtle grain; motivated practical light.\n\n"
            f"SHOT 01 — {beat.duration_seconds:.1f}s continuous {size}, {angle}, "
            f"{lens}mm lens, {movement}.\n"
            f"[0.0s] {beat.action}\n"
            f"[{settle:.1f}s] The protagonist settles into {beat.emotional_state}; "
            "hold the reaction through the cut point.\n\n"
            "RULES: preserve identity, wardrobe, prop state, location landmarks, "
            "and screen direction. Exactly one protagonist. No text, extra people, "
            "internal cuts, prop hand swap, or unmotivated camera move."
        )

    @staticmethod
    def _new_task(
        project: ProjectORM,
        *,
        stage: ProductionStage,
        operation: str,
        provider: str,
        purpose: GenerationPurpose,
        input_payload: dict[str, Any],
    ) -> ProductionTaskORM:
        return ProductionTaskORM(
            project_id=project.id,
            stage=stage,
            operation=operation,
            status="queued",
            provider=provider,
            purpose=purpose,
            idempotency_key=f"{project.id}:{operation}:{purpose}:{uuid4()}",
            input_payload=input_payload,
            output_payload={},
        )

    @staticmethod
    def _record_event(
        session: AsyncSession,
        project: ProjectORM,
        *,
        event_type: str,
        from_stage: ProductionStage,
        to_stage: ProductionStage,
        payload: dict[str, Any],
    ) -> None:
        session.add(
            WorkflowEventORM(
                workflow_run_id=project.current_workflow_run_id,
                project_id=project.id,
                event_type=event_type,
                from_state=from_stage,
                to_state=to_stage,
                payload=payload,
            )
        )

    @staticmethod
    def _review_stage_for_kind(kind: ArtifactKind) -> ProductionStage:
        for gate, kinds in GATE_KINDS.items():
            if kind in kinds:
                return GATE_STAGE[gate]
        return ProductionStage.NEEDS_ATTENTION

    @staticmethod
    def _enforce_budget(project: ProjectORM) -> None:
        if (
            project.budget_limit_usd is not None
            and project.estimated_cost_usd > project.budget_limit_usd
        ):
            raise AppError(
                code="PRODUCTION_BUDGET_EXCEEDED",
                message="The estimated generation cost exceeds the project budget.",
                status_code=409,
                details={
                    "estimated_cost_usd": project.estimated_cost_usd,
                    "budget_limit_usd": project.budget_limit_usd,
                },
            )


cinematic_production_service = CinematicProductionService()
