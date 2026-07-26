from __future__ import annotations

import copy
import hashlib
import threading
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .models import (
    ApprovalRecord,
    ApproveSceneRequest,
    AssetRecord,
    AssetVersion,
    CharacterDependency,
    CreateVideoJobRequest,
    JobAccepted,
    JobState,
    JobStatus,
    MutationAccepted,
    PendingSubmission,
    ProviderEvent,
    SceneRecord,
    SceneStatus,
    utc_now_iso,
)
from .ports import CharacterGateway, JobRunner
from .storage import (
    StateVersionConflict,
    WorkflowStore,
    canonical_json,
    sha256_bytes,
)
from .validation import partition_duration, validate_project


class WorkflowError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
        self.details = details or {}


def _created_date() -> str:
    return datetime.now(UTC).date().isoformat()


class VideoWorkflowService:
    """Owns workflow invariants; API and workers call this boundary."""

    def __init__(
        self,
        *,
        store: WorkflowStore,
        characters: CharacterGateway,
        jobs: JobRunner,
        prompt_version: str = "video-workflow-v1",
        model_versions: dict[str, str] | None = None,
        video_durations: tuple[int, ...] = (8, 6, 4),
        state_observer: Any | None = None,
    ):
        self.store = store
        self.characters = characters
        self.jobs = jobs
        self.prompt_version = prompt_version
        self.video_durations = video_durations
        self.model_versions = model_versions or {
            "planner": "gpt-5.6",
            "image": "gpt-image-2",
            "transcription": "gpt-4o-transcribe",
            "video": "sora-2-pro",
        }
        self.state_observer = state_observer
        self._global_lock = threading.RLock()
        self._locks: defaultdict[str, threading.RLock] = defaultdict(
            threading.RLock
        )
        self.store.initialize()

    def _state(self, job_id: str) -> JobState:
        try:
            return JobState.model_validate(self.store.read_state(job_id))
        except (FileNotFoundError, ValueError) as error:
            raise WorkflowError(
                "video_job_not_found",
                "Video job not found.",
                status_code=404,
            ) from error

    def _save(self, state: JobState) -> JobState:
        state.state_version += 1
        state.updated_at = utc_now_iso()
        paths = self.store.locate(state.job_id)
        if paths is None:
            raise RuntimeError("Workflow locator disappeared")
        try:
            self.store.write_state(paths, state.model_dump(mode="json"))
        except StateVersionConflict as error:
            raise WorkflowError(
                "state_version_conflict",
                "Workflow state changed during this operation.",
                status_code=409,
                retryable=True,
            ) from error
        if self.state_observer is not None:
            self.state_observer.persist(state)
        return state

    def _dependencies(
        self, bindings: list[Any]
    ) -> list[CharacterDependency]:
        return [self.characters.inspect(binding) for binding in bindings]

    def _scene_records(self, project: dict[str, Any]) -> list[SceneRecord]:
        records: list[SceneRecord] = []
        for scene in project["scene_prompts"]:
            durations = (
                partition_duration(
                    float(scene["duration_seconds"]),
                    self.video_durations,
                )
                or []
            )
            scene_id = str(scene["scene_id"])
            records.append(
                SceneRecord(
                    scene_id=scene_id,
                    sequence_number=int(scene["sequence_number"]),
                    title=str(scene.get("title") or scene_id),
                    status=SceneStatus.PLANNED,
                    shot_ids=[
                        f"{scene_id}_shot_{index + 1}"
                        for index in range(len(durations))
                    ],
                )
            )
        return records

    def create(
        self,
        request: CreateVideoJobRequest,
        *,
        idempotency_key: str,
    ) -> JobAccepted:
        self._require_idempotency_key(idempotency_key)
        payload = request.model_dump(mode="json")
        payload_hash = sha256_bytes(canonical_json(payload))
        namespace_key = f"create:{idempotency_key}"
        with self._global_lock:
            existing = self.store.find_idempotency(namespace_key)
            if existing:
                return self._replay_create(existing, payload_hash)

            issues = validate_project(
                request.project,
                request.character_bindings,
                supported_durations=self.video_durations,
            )
            errors = [issue for issue in issues if issue.severity == "error"]
            if errors:
                raise WorkflowError(
                    "project_validation_failed",
                    "The project JSON is invalid.",
                    status_code=422,
                    details={"issues": [item.model_dump() for item in errors]},
                )

            job_id = str(uuid.uuid4())
            reserved, existing = self.store.reserve_idempotency(
                namespace_key,
                payload_hash=payload_hash,
                job_id=job_id,
            )
            if not reserved:
                return self._replay_create(existing, payload_hash)
            source_hash = payload_hash
            project_id = str(request.project["project_id"])
            try:
                revision, identical_job_id = self.store.reserve_revision(
                    project_id, source_hash, job_id
                )
                if identical_job_id:
                    state = self._state(identical_job_id)
                    self.store.save_idempotency(
                        namespace_key,
                        payload_hash=payload_hash,
                        job_id=identical_job_id,
                    )
                    return self._accepted(state, idempotent_replay=True)

                dependencies = self._dependencies(request.character_bindings)
                ready = all(item.ready for item in dependencies)
                now = utc_now_iso()
                state = JobState(
                    job_id=job_id,
                    project_id=project_id,
                    project_revision=revision,
                    source_hash=source_hash,
                    status=(
                        JobStatus.ACCEPTED
                        if ready
                        else JobStatus.BLOCKED_CHARACTERS
                    ),
                    stage="accepted" if ready else "waiting_for_characters",
                    created_at=now,
                    updated_at=now,
                    output=request.output,
                    prompt_version=self.prompt_version,
                    model_versions=self.model_versions,
                    character_bindings=request.character_bindings,
                    character_dependencies=dependencies,
                    validation=issues,
                    scenes=self._scene_records(request.project),
                )
                paths = self.store.paths(_created_date(), job_id)
                self.store.create_directory(paths.root)
                self.store.write_state(paths, state.model_dump(mode="json"))
                if self.state_observer is not None:
                    self.state_observer.persist(state)
                self.store.register(paths)
                self.store.write_json(paths.source, request.project)
                self.store.write_json(
                    paths.request,
                    {
                        "schema_version": 1,
                        "job_id": job_id,
                        "project_id": project_id,
                        "project_revision": revision,
                        "source_hash": source_hash,
                        "request": payload,
                        "created_at": now,
                    },
                )
                self.store.save_idempotency(
                    namespace_key, payload_hash=payload_hash, job_id=job_id
                )

                accepted = self._accepted(state)
                if ready:
                    self._queue_preprocessing(state)
                return accepted
            except Exception:
                if self.store.locate(job_id) is None:
                    self.store.release_idempotency(namespace_key, job_id)
                raise

    def _replay_create(
        self,
        existing: dict[str, Any],
        payload_hash: str,
    ) -> JobAccepted:
        if existing["payload_hash"] != payload_hash:
            raise WorkflowError(
                "idempotency_payload_mismatch",
                "The Idempotency-Key was already used with different content.",
                status_code=409,
            )
        job_id = str(existing["job_id"])
        for _ in range(100):
            try:
                state = self._state(job_id)
                state = self._recover_pending_operation(
                    state, operation="preprocess"
                )
                return self._accepted(state, idempotent_replay=True)
            except WorkflowError as error:
                if error.code != "video_job_not_found":
                    raise
                time.sleep(0.02)
        raise WorkflowError(
            "idempotency_replay_pending",
            "The original create request is still being committed.",
            status_code=409,
            retryable=True,
            details={"job_id": job_id},
        )

    def _accepted(
        self, state: JobState, *, idempotent_replay: bool = False
    ) -> JobAccepted:
        return JobAccepted(
            job_id=state.job_id,
            project_id=state.project_id,
            project_revision=state.project_revision,
            status=state.status,
            status_url=f"/v1/video-jobs/{state.job_id}",
            character_dependencies=[
                self._public_dependency(item)
                for item in state.character_dependencies
                if not item.ready
            ],
            idempotent_replay=idempotent_replay,
        )

    @staticmethod
    def _public_dependency(
        dependency: CharacterDependency,
    ) -> CharacterDependency:
        return dependency.model_copy(
            update={
                "angle_grid_url": None,
                "angle_grid_service_url": None,
                "normalized_url": None,
                "normalized_service_url": None,
            }
        )

    def _queue_preprocessing(
        self,
        state: JobState,
        *,
        mutation_key: str | None = None,
        mutation_payload: dict[str, Any] | None = None,
    ) -> None:
        state.status = JobStatus.PREPROCESSING
        self._queue_submission(
            state,
            submission_id="preprocess:v1",
            operation="preprocess",
            parameters={"job_id": state.job_id},
            idempotency_token=f"{state.job_id}:preprocess:v1",
            run_key="preprocess",
            success_stage="preprocessing_queued",
            unknown_stage="preprocessing_submission_unknown",
            mutation_key=mutation_key,
            mutation_payload=mutation_payload,
        )

    def status(self, job_id: str) -> dict[str, Any]:
        state = self._state(job_id)
        value = state.model_dump(mode="json")
        for dependency in value.get("character_dependencies", []):
            dependency.pop("angle_grid_url", None)
            dependency.pop("angle_grid_service_url", None)
            dependency.pop("normalized_url", None)
            dependency.pop("normalized_service_url", None)
        for asset in value.get("assets", {}).values():
            for version in asset.get("versions", []):
                version.pop("storage_path", None)
        for pending in value.get("pending_submissions", {}).values():
            pending.pop("parameters", None)
            pending.pop("idempotency_token", None)
            pending.pop("mutation_key", None)
            pending.pop("mutation_payload", None)
        value["progress"] = self._progress(state)
        return value

    @staticmethod
    def _progress(state: JobState) -> dict[str, Any]:
        total = len(state.scenes)
        completed = sum(
            scene.status == SceneStatus.COMPLETED for scene in state.scenes
        )
        awaiting = sum(
            scene.status == SceneStatus.AWAITING_APPROVAL
            for scene in state.scenes
        )
        return {
            "scenes_total": total,
            "scenes_completed": completed,
            "scenes_awaiting_approval": awaiting,
            "percent": round((completed / total * 100) if total else 0, 2),
        }

    def resume(
        self,
        job_id: str,
        *,
        idempotency_key: str,
    ) -> MutationAccepted:
        self._require_idempotency_key(idempotency_key)
        with self._locks[job_id]:
            state = self._state(job_id)
            if state.status != JobStatus.BLOCKED_CHARACTERS:
                state = self._recover_pending_operation(
                    state, operation="preprocess"
                )
                return self._mutation(state)
            mutation_key = f"resume:{job_id}:{idempotency_key}"
            payload = {"job_id": job_id}
            if self._claim_mutation(mutation_key, payload):
                state = self._recover_mutation_submission(
                    state, mutation_key
                )
                return self._mutation(state)
            state.character_dependencies = self._dependencies(
                state.character_bindings
            )
            if self._reserve_mutation(
                mutation_key, payload, job_id
            ):
                return self._mutation(self._state(job_id))
            if not all(item.ready for item in state.character_dependencies):
                self._save(state)
                self._record_mutation(mutation_key, payload, job_id)
                return self._mutation(state)
            state.status = JobStatus.ACCEPTED
            state.stage = "characters_ready"
            self._save(state)
            self._queue_preprocessing(
                state,
                mutation_key=mutation_key,
                mutation_payload=payload,
            )
            return self._mutation(self._state(job_id))

    def queue_image_revision(
        self,
        job_id: str,
        scene_id: str,
        asset_id: str,
        *,
        instruction: str,
        expected_scene_version: int,
        expected_asset_version: int,
        reference: bytes | None,
        reference_suffix: str,
        idempotency_key: str,
    ) -> MutationAccepted:
        self._require_idempotency_key(idempotency_key)
        if not instruction.strip():
            raise WorkflowError(
                "revision_instruction_required",
                "A revision instruction is required.",
                status_code=422,
            )
        payload = {
            "job_id": job_id,
            "scene_id": scene_id,
            "asset_id": asset_id,
            "instruction": instruction,
            "expected_scene_version": expected_scene_version,
            "expected_asset_version": expected_asset_version,
            "reference_sha256": sha256_bytes(reference) if reference else None,
        }
        with self._locks[job_id]:
            mutation_key = (
                f"image-revision:{job_id}:{scene_id}:{idempotency_key}"
            )
            replay = self._claim_mutation(mutation_key, payload)
            if replay:
                state = self._recover_mutation_submission(
                    self._state(job_id), mutation_key
                )
                return self._mutation(state, scene_id)
            state = self._state(job_id)
            scene = self._scene(state, scene_id)
            if scene.status != SceneStatus.AWAITING_APPROVAL:
                raise WorkflowError(
                    "scene_not_editable",
                    "Only scenes awaiting approval can be revised.",
                    status_code=409,
                )
            if scene.scene_version != expected_scene_version:
                raise self._stale_scene(scene)
            asset = state.assets.get(asset_id)
            if asset is None or asset.scene_id != scene_id:
                raise WorkflowError(
                    "asset_not_found", "Scene asset not found.", status_code=404
                )
            if asset.current_version != expected_asset_version:
                raise WorkflowError(
                    "stale_asset_version",
                    "The image changed after it was loaded.",
                    status_code=409,
                    details={"current_asset_version": asset.current_version},
                )
            if self._reserve_mutation(
                mutation_key, payload, job_id
            ):
                return self._mutation(self._state(job_id), scene_id)
            next_version = asset.current_version + 1
            paths = self.store.locate(job_id)
            assert paths is not None
            request_path = paths.asset_version(
                scene_id, asset_id, next_version, ".revision.json"
            )
            revision_record: dict[str, Any] = {
                **payload,
                "next_version": next_version,
                "created_at": utc_now_iso(),
            }
            if reference:
                reference_path = paths.asset_version(
                    scene_id, asset_id, next_version, reference_suffix
                ).with_name(f"reference{reference_suffix}")
                metadata = self.store.save_asset(reference_path, reference)
                revision_record["reference_path"] = metadata["storage_path"]
            self.store.write_json(request_path, revision_record)
            scene.status = SceneStatus.IMAGES_GENERATING
            state.status = JobStatus.GENERATING_SCENE_IMAGES
            state = self._queue_submission(
                state,
                submission_id=(
                    f"image:{scene_id}:{asset_id}:v{next_version}"
                ),
                operation="preprocess",
                parameters={
                    "job_id": job_id,
                    "operation": "revise_image",
                    "scene_id": scene_id,
                    "asset_id": asset_id,
                    "revision_request": request_path.as_posix(),
                },
                idempotency_token=(
                    f"{job_id}:{scene_id}:{asset_id}:image-v{next_version}"
                ),
                run_key=f"image:{scene_id}:{asset_id}:v{next_version}",
                success_stage=f"revising_image:{scene_id}:{asset_id}",
                unknown_stage=(
                    f"image_revision_submission_unknown:{scene_id}:{asset_id}"
                ),
                mutation_key=mutation_key,
                mutation_payload=payload,
            )
            return self._mutation(state, scene_id)

    def attach_audio(
        self,
        job_id: str,
        scene_id: str,
        *,
        value: bytes,
        suffix: str,
        mime_type: str,
        idempotency_key: str,
    ) -> MutationAccepted:
        self._require_idempotency_key(idempotency_key)
        payload_hash = sha256_bytes(value)
        with self._locks[job_id]:
            mutation_key = f"audio:{job_id}:{scene_id}:{idempotency_key}"
            payload = {"sha256": payload_hash, "suffix": suffix}
            replay = self._claim_mutation(mutation_key, payload)
            if replay:
                return self._mutation(self._state(job_id), scene_id)
            state = self._state(job_id)
            scene = self._scene(state, scene_id)
            if scene.status != SceneStatus.AWAITING_APPROVAL:
                raise WorkflowError(
                    "scene_not_editable",
                    "Audio can only be attached before scene approval.",
                    status_code=409,
                )
            if self._reserve_mutation(
                mutation_key, payload, job_id
            ):
                return self._mutation(self._state(job_id), scene_id)
            asset_id = scene.audio_asset_id or f"{scene_id}-audio"
            existing = state.assets.get(asset_id)
            version = existing.current_version + 1 if existing else 1
            paths = self.store.locate(job_id)
            assert paths is not None
            path = paths.asset_version(scene_id, asset_id, version, suffix)
            metadata = self.store.save_asset(path, value)
            asset_version = AssetVersion(
                version=version,
                mime_type=mime_type,
                content_url=f"/v1/video-jobs/{job_id}/assets/{asset_id}?version={version}",
                created_at=utc_now_iso(),
                **metadata,
            )
            if existing:
                existing.current.review_state = "superseded"
                existing.current_version = version
                existing.versions.append(asset_version)
            else:
                state.assets[asset_id] = AssetRecord(
                    asset_id=asset_id,
                    scene_id=scene_id,
                    kind="scene_audio",
                    current_version=version,
                    versions=[asset_version],
                )
            scene.audio_asset_id = asset_id
            scene.scene_version += 1
            state.stage = f"audio_attached:{scene_id}"
            self._save(state)
            self._record_mutation(mutation_key, payload, job_id)
            return self._mutation(state, scene_id)

    def approve(
        self,
        job_id: str,
        scene_id: str,
        request: ApproveSceneRequest,
        *,
        actor_id: str,
        idempotency_key: str,
    ) -> MutationAccepted:
        self._require_idempotency_key(idempotency_key)
        payload = request.model_dump(mode="json")
        with self._locks[job_id]:
            mutation_key = f"approve:{job_id}:{scene_id}:{idempotency_key}"
            replay = self._claim_mutation(mutation_key, payload)
            if replay:
                state = self._recover_mutation_submission(
                    self._state(job_id), mutation_key
                )
                return self._mutation(state, scene_id)
            state = self._state(job_id)
            scene = self._scene(state, scene_id)
            if scene.status != SceneStatus.AWAITING_APPROVAL:
                raise WorkflowError(
                    "scene_not_awaiting_approval",
                    "The scene is not awaiting approval.",
                    status_code=409,
                )
            if scene.scene_version != request.scene_version:
                raise self._stale_scene(scene)
            expected: dict[str, tuple[int, str]] = {}
            for asset_id in scene.asset_ids:
                asset = state.assets[asset_id]
                current = asset.current
                expected[asset_id] = (current.version, current.sha256)
            received = {
                item.asset_id: (item.version, item.sha256)
                for item in request.assets
            }
            if received != expected:
                raise WorkflowError(
                    "approval_asset_mismatch",
                    "Approval must name every current scene image exactly.",
                    status_code=409,
                    details={"expected": expected},
                )
            audio_version = None
            if scene.audio_asset_id:
                audio_version = state.assets[scene.audio_asset_id].current_version
                if request.audio_version != audio_version:
                    raise WorkflowError(
                        "approval_audio_mismatch",
                        "The current scene audio version must be approved.",
                        status_code=409,
                        details={"expected_audio_version": audio_version},
                    )
            elif request.audio_version is not None:
                raise WorkflowError(
                    "approval_audio_mismatch",
                    "The scene has no audio asset.",
                    status_code=409,
                )
            if self._reserve_mutation(
                mutation_key, payload, job_id
            ):
                return self._mutation(self._state(job_id), scene_id)
            scene.approval = ApprovalRecord(
                actor_id=actor_id,
                approved_at=utc_now_iso(),
                scene_version=scene.scene_version,
                assets=[item.model_dump() for item in request.assets],
                audio_version=audio_version,
            )
            for item in request.assets:
                state.assets[item.asset_id].current.review_state = "approved"
            if scene.audio_asset_id:
                state.assets[
                    scene.audio_asset_id
                ].current.review_state = "approved"
            scene.status = SceneStatus.VIDEO_QUEUED
            state.status = JobStatus.GENERATING_VIDEOS
            state = self._queue_submission(
                state,
                submission_id=(
                    f"scene-video:{scene_id}:v{scene.scene_version}"
                ),
                operation="scene_video",
                parameters={"job_id": job_id, "scene_id": scene_id},
                idempotency_token=(
                    f"{job_id}:{scene_id}:video:scene-v{scene.scene_version}"
                ),
                run_key=f"video:{scene_id}:v{scene.scene_version}",
                success_stage=f"video_queued:{scene_id}",
                unknown_stage=f"video_submission_unknown:{scene_id}",
                mutation_key=mutation_key,
                mutation_payload=payload,
            )
            return self._mutation(state, scene_id)

    def retry_video(
        self,
        job_id: str,
        scene_id: str,
        *,
        instruction: str | None,
        idempotency_key: str,
    ) -> MutationAccepted:
        self._require_idempotency_key(idempotency_key)
        with self._locks[job_id]:
            mutation_key = (
                f"video-retry:{job_id}:{scene_id}:{idempotency_key}"
            )
            payload = {"instruction": instruction}
            replay = self._claim_mutation(mutation_key, payload)
            if replay:
                state = self._recover_mutation_submission(
                    self._state(job_id), mutation_key
                )
                return self._mutation(state, scene_id)
            state = self._state(job_id)
            scene = self._scene(state, scene_id)
            if scene.status != SceneStatus.NEEDS_ATTENTION:
                raise WorkflowError(
                    "scene_not_needing_attention",
                    "Manual retry is only available after critic failure.",
                    status_code=409,
                )
            if self._reserve_mutation(
                mutation_key, payload, job_id
            ):
                return self._mutation(self._state(job_id), scene_id)
            next_attempt = len(scene.video_attempts) + 1
            scene.status = SceneStatus.VIDEO_QUEUED
            state.status = JobStatus.GENERATING_VIDEOS
            state = self._queue_submission(
                state,
                submission_id=(
                    f"manual-video:{scene_id}:attempt:{next_attempt}"
                ),
                operation="scene_video",
                parameters={
                    "job_id": job_id,
                    "scene_id": scene_id,
                    "manual_instruction": instruction or "",
                },
                idempotency_token=(
                    f"{job_id}:{scene_id}:manual-video-attempt-{next_attempt}"
                ),
                run_key=f"video:{scene_id}:attempt:{next_attempt}",
                success_stage=f"manual_video_retry:{scene_id}",
                unknown_stage=f"video_retry_submission_unknown:{scene_id}",
                mutation_key=mutation_key,
                mutation_payload=payload,
            )
            return self._mutation(state, scene_id)

    def cancel(
        self,
        job_id: str,
        *,
        idempotency_key: str,
    ) -> MutationAccepted:
        self._require_idempotency_key(idempotency_key)
        with self._locks[job_id]:
            mutation_key = f"cancel:{job_id}:{idempotency_key}"
            payload = {"job_id": job_id}
            replay = self._claim_mutation(mutation_key, payload)
            if replay:
                return self._mutation(self._state(job_id))
            state = self._state(job_id)
            if state.status in {
                JobStatus.COMPLETED,
                JobStatus.FAILED,
                JobStatus.CANCELLED,
            }:
                return self._mutation(state)
            if self._reserve_mutation(
                mutation_key, payload, job_id
            ):
                return self._mutation(self._state(job_id))
            state.status = JobStatus.CANCELLED
            state.stage = "cancelled"
            state.cancelled_at = utc_now_iso()
            state.pending_submissions.clear()
            self._save(state)
            for run_id in set(state.run_ids.values()):
                try:
                    self.jobs.cancel(run_id)
                except Exception:
                    continue
            self._record_mutation(mutation_key, payload, job_id)
            return self._mutation(state)

    def asset_content(
        self, job_id: str, asset_id: str, version: int | None = None
    ) -> tuple[bytes, str, str]:
        state = self._state(job_id)
        asset = state.assets.get(asset_id)
        if asset is None:
            raise WorkflowError(
                "asset_not_found", "Asset not found.", status_code=404
            )
        selected = (
            asset.current
            if version is None
            else next(
                (item for item in asset.versions if item.version == version),
                None,
            )
        )
        if selected is None:
            raise WorkflowError(
                "asset_version_not_found",
                "Asset version not found.",
                status_code=404,
            )
        return (
            self.store.load_asset(job_id, selected.storage_path),
            selected.mime_type,
            Path(selected.storage_path).name,
        )

    def scene_duration(self, job_id: str, scene_id: str) -> float:
        state = self._state(job_id)
        self._scene(state, scene_id)
        paths = self.store.locate(job_id)
        assert paths is not None
        project = self.store.read_json(paths.source)
        for scene in project.get("scene_prompts") or []:
            if scene.get("scene_id") == scene_id:
                return float(scene["duration_seconds"])
        raise WorkflowError(
            "scene_not_found", "Scene not found.", status_code=404
        )

    def _claim_mutation(
        self,
        key: str,
        payload: dict[str, Any],
    ) -> bool:
        if key.endswith(":"):
            raise WorkflowError(
                "idempotency_key_required",
                "Idempotency-Key is required.",
                status_code=400,
            )
        payload_hash = sha256_bytes(canonical_json(payload))
        existing = self.store.find_idempotency(key)
        if existing:
            if existing["payload_hash"] != payload_hash:
                raise WorkflowError(
                    "idempotency_payload_mismatch",
                    "The Idempotency-Key was already used with different content.",
                    status_code=409,
                )
            if existing.get("status") == "reserved":
                created_at = datetime.fromisoformat(existing["created_at"])
                age = (datetime.now(UTC) - created_at).total_seconds()
                if age > 30:
                    self.store.release_idempotency(
                        key, str(existing["job_id"])
                    )
                    return False
                raise WorkflowError(
                    "idempotency_operation_in_progress",
                    "An identical operation is still being committed.",
                    status_code=409,
                    retryable=True,
                )
            return True
        return False

    def _queue_submission(
        self,
        state: JobState,
        *,
        submission_id: str,
        operation: str,
        parameters: dict[str, Any],
        idempotency_token: str,
        run_key: str,
        success_stage: str,
        unknown_stage: str,
        mutation_key: str | None = None,
        mutation_payload: dict[str, Any] | None = None,
    ) -> JobState:
        state.pending_submissions[submission_id] = PendingSubmission(
            submission_id=submission_id,
            operation=operation,
            parameters=parameters,
            idempotency_token=idempotency_token,
            run_key=run_key,
            success_stage=success_stage,
            unknown_stage=unknown_stage,
            mutation_key=mutation_key,
            mutation_payload=mutation_payload,
            created_at=utc_now_iso(),
        )
        state.stage = success_stage
        state.error = None
        self._save(state)
        return self._recover_submission(state.job_id, submission_id)

    def queue_internal_submission(
        self,
        job_id: str,
        *,
        submission_id: str,
        operation: str,
        parameters: dict[str, Any],
        idempotency_token: str,
        run_key: str,
        success_stage: str,
        unknown_stage: str,
    ) -> JobState:
        with self._locks[job_id]:
            state = self._state(job_id)
            if run_key in state.run_ids:
                return state
            if submission_id in state.pending_submissions:
                return self._recover_submission(job_id, submission_id)
            return self._queue_submission(
                state,
                submission_id=submission_id,
                operation=operation,
                parameters=parameters,
                idempotency_token=idempotency_token,
                run_key=run_key,
                success_stage=success_stage,
                unknown_stage=unknown_stage,
            )

    def recover_pending_submissions(self, job_id: str) -> int:
        with self._locks[job_id]:
            state = self._state(job_id)
            if state.status in {
                JobStatus.CANCELLED,
                JobStatus.COMPLETED,
                JobStatus.FAILED,
            }:
                return 0
            recovered = 0
            for submission_id in list(state.pending_submissions):
                self._recover_submission(job_id, submission_id)
                recovered += 1
            return recovered

    def recover_all_pending_submissions(self) -> int:
        recovered = 0
        for job_id in self.store.list_job_ids():
            try:
                recovered += self.recover_pending_submissions(job_id)
            except WorkflowError:
                continue
        return recovered

    def _recover_mutation_submission(
        self, state: JobState, mutation_key: str
    ) -> JobState:
        pending = next(
            (
                item
                for item in state.pending_submissions.values()
                if item.mutation_key == mutation_key
            ),
            None,
        )
        if pending is None:
            return state
        return self._recover_submission(state.job_id, pending.submission_id)

    def _recover_pending_operation(
        self, state: JobState, *, operation: str
    ) -> JobState:
        pending = next(
            (
                item
                for item in state.pending_submissions.values()
                if item.operation == operation
            ),
            None,
        )
        if pending is None:
            return state
        return self._recover_submission(state.job_id, pending.submission_id)

    def _recover_submission(
        self, job_id: str, submission_id: str
    ) -> JobState:
        state = self._state(job_id)
        pending = state.pending_submissions.get(submission_id)
        if pending is None:
            return state
        started_at = utc_now_iso()
        try:
            run_id = self.jobs.submit(
                pending.operation,
                pending.parameters,
                idempotency_token=pending.idempotency_token,
            )
        except Exception as error:
            state = self._state(job_id)
            pending = state.pending_submissions.get(submission_id)
            if pending is not None:
                state.stage = pending.unknown_stage
                state.error = {
                    "code": "lakeflow_submission_uncertain",
                    "message": (
                        "The Lakeflow submission could not be confirmed."
                    ),
                    "type": type(error).__name__,
                    "submission_id": submission_id,
                }
                self._upsert_lakeflow_event(
                    state,
                    pending=pending,
                    status="unknown",
                    started_at=started_at,
                    error=state.error,
                )
                self._save(state)
                self._complete_pending_mutation(pending, job_id)
            raise WorkflowError(
                "lakeflow_submission_uncertain",
                "The Lakeflow submission could not be confirmed.",
                status_code=503,
                retryable=True,
                details={"job_id": job_id, "submission_id": submission_id},
            ) from error

        state = self._state(job_id)
        pending = state.pending_submissions.get(submission_id)
        if pending is None:
            return state
        state.run_ids[pending.run_key] = run_id
        state.pending_submissions.pop(submission_id)
        state.stage = pending.success_stage
        state.error = None
        self._upsert_lakeflow_event(
            state,
            pending=pending,
            status="completed",
            started_at=started_at,
            run_id=run_id,
        )
        self._save(state)
        self._complete_pending_mutation(pending, job_id)
        return state

    def _complete_pending_mutation(
        self, pending: PendingSubmission, job_id: str
    ) -> None:
        if (
            pending.mutation_key is not None
            and pending.mutation_payload is not None
        ):
            self._record_mutation(
                pending.mutation_key, pending.mutation_payload, job_id
            )

    @staticmethod
    def _upsert_lakeflow_event(
        state: JobState,
        *,
        pending: PendingSubmission,
        status: Literal["completed", "unknown"],
        started_at: str,
        run_id: int | None = None,
        error: dict[str, Any] | None = None,
    ) -> None:
        event_id = f"lakeflow:{pending.submission_id}"
        state.provider_events = [
            event for event in state.provider_events if event.event_id != event_id
        ]
        state.provider_events.append(
            ProviderEvent(
                event_id=event_id,
                provider="databricks",
                operation=pending.operation,
                model="lakeflow-job",
                request_id=str(run_id) if run_id is not None else None,
                status=status,
                started_at=started_at,
                finished_at=utc_now_iso(),
                cost_status="pending_billing_export",
                error=error,
            )
        )

    @staticmethod
    def _require_idempotency_key(value: str) -> None:
        if not value.strip() or len(value) > 200:
            raise WorkflowError(
                "idempotency_key_required",
                "Idempotency-Key must contain 1 to 200 characters.",
                status_code=400,
            )

    def _record_mutation(
        self,
        key: str,
        payload: dict[str, Any],
        job_id: str,
    ) -> None:
        payload_hash = sha256_bytes(canonical_json(payload))
        self.store.save_idempotency(
            key, payload_hash=payload_hash, job_id=job_id
        )

    def _reserve_mutation(
        self,
        key: str,
        payload: dict[str, Any],
        job_id: str,
    ) -> bool:
        """Return True when another replica already owns this mutation."""
        payload_hash = sha256_bytes(canonical_json(payload))
        reserved, existing = self.store.reserve_idempotency(
            key,
            payload_hash=payload_hash,
            job_id=job_id,
        )
        if reserved:
            return False
        if existing["payload_hash"] != payload_hash:
            raise WorkflowError(
                "idempotency_payload_mismatch",
                "The Idempotency-Key was already used with different content.",
                status_code=409,
            )
        if existing.get("status") == "reserved":
            raise WorkflowError(
                "idempotency_operation_in_progress",
                "An identical operation is still being committed.",
                status_code=409,
                retryable=True,
            )
        return True

    @staticmethod
    def _scene(state: JobState, scene_id: str) -> SceneRecord:
        for scene in state.scenes:
            if scene.scene_id == scene_id:
                return scene
        raise WorkflowError(
            "scene_not_found", "Scene not found.", status_code=404
        )

    @staticmethod
    def _stale_scene(scene: SceneRecord) -> WorkflowError:
        return WorkflowError(
            "stale_scene_version",
            "The scene changed after it was loaded.",
            status_code=409,
            details={"current_scene_version": scene.scene_version},
        )

    @staticmethod
    def _mutation(
        state: JobState, scene_id: str | None = None
    ) -> MutationAccepted:
        scene = None
        if scene_id:
            scene = next(
                (item for item in state.scenes if item.scene_id == scene_id),
                None,
            )
        return MutationAccepted(
            job_id=state.job_id,
            status=state.status,
            scene_id=scene_id,
            scene_status=scene.status if scene else None,
            state_version=state.state_version,
            status_url=f"/v1/video-jobs/{state.job_id}",
        )

    def internal_state(self, job_id: str) -> JobState:
        return copy.deepcopy(self._state(job_id))

    def commit_internal(self, state: JobState) -> JobState:
        with self._locks[state.job_id]:
            current = self._state(state.job_id)
            if current.state_version != state.state_version:
                raise WorkflowError(
                    "state_version_conflict",
                    "Workflow state changed during worker execution.",
                    status_code=409,
                    retryable=True,
                )
            return self._save(state)

    def mutate_internal(
        self,
        job_id: str,
        mutation: Callable[[JobState], None],
    ) -> JobState:
        """Atomically merge one worker transition into the latest state."""
        with self._locks[job_id]:
            state = self._state(job_id)
            if state.status == JobStatus.CANCELLED:
                raise WorkflowError(
                    "job_cancelled",
                    "The video job was cancelled.",
                    status_code=409,
                )
            mutation(state)
            return self._save(state)


def stable_seed(*parts: str) -> int:
    digest = hashlib.sha256(":".join(parts).encode()).digest()
    return int.from_bytes(digest[:4], "big")
