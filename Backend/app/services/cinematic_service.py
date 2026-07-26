from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.cinematic_director import WorldDraft, cinematic_director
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
from app.integrations.media_service.cinematic_render import local_cinematic_renderer
from app.integrations.media_service.cinematic_video_service import (
    VideoServicePackage,
    cinematic_video_service_compiler,
)
from app.models.orm import (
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
        return CinematicProjectResponse(
            id=project.id,
            title=project.title,
            status=str(project.status),
            stage=stage,
            pending_gate=STAGE_GATE.get(stage),
            next_action=NEXT_ACTION[stage],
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
            await self._create_storyboard(session, project)
            target = ProductionStage.STORYBOARD_REVIEW
        elif gate == ApprovalGate.STORYBOARD:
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
