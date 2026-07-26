from __future__ import annotations

import base64
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

from .media import probe_video, run_ffmpeg
from .models import (
    AssetRecord,
    AssetVersion,
    CriticReport,
    JobState,
    JobStatus,
    ProviderEvent,
    SceneRecord,
    SceneStatus,
    VideoAttempt,
    utc_now_iso,
)
from .planning import (
    accept_enrichment,
    build_base_plan,
    enrichment_prompt,
    image_prompt,
    video_prompt,
)
from .ports import (
    CharacterGateway,
    ImageGenerator,
    JobRunner,
    Planner,
    StructuredResult,
    Transcriber,
    VideoGenerator,
)
from .storage import (
    WorkflowStore,
    atomic_write_bytes,
    atomic_write_json,
    read_json,
    sha256_bytes,
)
from .workflow import VideoWorkflowService, stable_seed


class VideoWorkers:
    """Deep worker boundary for planning, media generation, critique, and assembly."""

    def __init__(
        self,
        *,
        workflow: VideoWorkflowService,
        store: WorkflowStore,
        characters: CharacterGateway,
        planner: Planner | None,
        images: ImageGenerator,
        videos: VideoGenerator,
        transcriber: Transcriber | None,
        jobs: JobRunner,
    ):
        self.workflow = workflow
        self.store = store
        self.characters = characters
        self.planner = planner
        self.images = images
        self.videos = videos
        self.transcriber = transcriber
        self.jobs = jobs

    @staticmethod
    def _structured_value(
        result: StructuredResult | dict[str, Any],
    ) -> dict[str, Any]:
        return result.value if isinstance(result, StructuredResult) else result

    @staticmethod
    def _event(
        *,
        provider: str,
        operation: str,
        model: str,
        started_at: str,
        request_id: str | None = None,
        usage: dict[str, Any] | None = None,
        scene_id: str | None = None,
        shot_id: str | None = None,
        attempt: int = 1,
        artifact_sha256: str | None = None,
    ) -> ProviderEvent:
        return ProviderEvent(
            event_id=str(uuid.uuid4()),
            provider=provider,
            operation=operation,
            model=model,
            request_id=request_id,
            usage=usage,
            scene_id=scene_id,
            shot_id=shot_id,
            attempt=attempt,
            status="completed",
            started_at=started_at,
            finished_at=utc_now_iso(),
            artifact_sha256=artifact_sha256,
        )

    @staticmethod
    def _append_events(
        state: JobState, events: list[ProviderEvent]
    ) -> None:
        state.provider_events.extend(events)
        state.costs.provider_usage_events = len(state.provider_events)
        if events:
            state.costs.cost_status = "usage_recorded_pricing_pending"

    def _generate_image(
        self,
        *,
        prompt: str,
        references: list[bytes],
        scene_id: str,
        shot_id: str,
        operation: str,
    ) -> tuple[Any, ProviderEvent]:
        started_at = utc_now_iso()
        generated = self.images.generate(
            prompt=prompt,
            references=references,
        )
        return generated, self._event(
            provider="openai",
            operation=operation,
            model=generated.model,
            request_id=generated.request_id,
            usage=generated.usage,
            scene_id=scene_id,
            shot_id=shot_id,
            started_at=started_at,
            artifact_sha256=sha256_bytes(generated.value),
        )

    @staticmethod
    def _label_references(prompt: str, labels: list[str]) -> str:
        if not labels:
            return prompt
        mapping = "\n".join(
            f"- Input image {index + 1}: {label}"
            for index, label in enumerate(labels)
        )
        return (
            f"{prompt}\n\nREFERENCE IMAGE ORDER\n{mapping}\n"
            "Treat each character label as an identity lock; never blend "
            "features between labeled inputs."
        )

    def _paths(self, job_id: str):
        paths = self.store.locate(job_id)
        if paths is None:
            raise FileNotFoundError(job_id)
        return paths

    def _character_references(
        self, state: JobState, paths: Any
    ) -> dict[str, bytes]:
        references: dict[str, bytes] = {}
        binding_by_id = {
            binding.character_id: binding for binding in state.character_bindings
        }
        for dependency in state.character_dependencies:
            if not dependency.ready or not dependency.angle_grid_sha256:
                raise RuntimeError(
                    f"Character {dependency.character_id} is no longer ready"
                )
            target = (
                paths.root
                / "characters"
                / dependency.character_id
                / f"{dependency.angle_grid_sha256}.png"
            )
            if target.is_file():
                value = target.read_bytes()
            else:
                value = self.characters.fetch_asset(dependency, "angle_grid")
                if sha256_bytes(value) != dependency.angle_grid_sha256:
                    raise RuntimeError(
                        f"Character checksum mismatch for {dependency.character_id}"
                    )
                atomic_write_bytes(target, value)
            if dependency.normalized_sha256:
                normalized_target = (
                    paths.root
                    / "characters"
                    / dependency.character_id
                    / f"{dependency.normalized_sha256}.normalized.png"
                )
                if normalized_target.is_file():
                    normalized = normalized_target.read_bytes()
                else:
                    normalized = self.characters.fetch_asset(
                        dependency, "normalized"
                    )
                    if (
                        sha256_bytes(normalized)
                        != dependency.normalized_sha256
                    ):
                        raise RuntimeError(
                            "Character checksum mismatch for "
                            f"{dependency.character_id} normalized asset"
                        )
                    atomic_write_bytes(normalized_target, normalized)
            binding = binding_by_id[dependency.character_id]
            references[binding.name] = value
        return references

    @staticmethod
    def _embedded_references(
        project: dict[str, Any],
        *,
        scene_id: str,
    ) -> dict[str, tuple[bytes, str]]:
        scene = next(
            (
                item
                for item in project.get("scene_prompts") or []
                if str(item.get("scene_id")) == scene_id
            ),
            {},
        )
        wanted = {
            str(value) for value in scene.get("reference_asset_ids") or []
        }
        references: dict[str, tuple[bytes, str]] = {}
        for item in project.get("reference_assets") or []:
            entity_id = str(item.get("entity_id") or "")
            if not entity_id or entity_id not in wanted:
                continue
            encoded = str(item.get("data_base64") or "")
            try:
                value = base64.b64decode(encoded, validate=True)
            except ValueError as error:
                raise RuntimeError(
                    f"Embedded reference {entity_id} is invalid"
                ) from error
            if not value or len(value) > 20 * 1024 * 1024:
                raise RuntimeError(
                    f"Embedded reference {entity_id} has an invalid size"
                )
            expected = str(item.get("sha256") or "")
            if expected and sha256_bytes(value) != expected:
                raise RuntimeError(
                    f"Embedded reference checksum mismatch for {entity_id}"
                )
            label = (
                f"authoritative {item.get('kind') or 'world'} reference for "
                f"{item.get('name') or entity_id}"
            )
            references[entity_id] = (value, label)
        return references

    @staticmethod
    def _bounded_references(
        pairs: list[tuple[bytes, str]],
        *,
        required_tail: tuple[bytes, str] | None = None,
    ) -> tuple[list[bytes], list[str]]:
        values = pairs[: 11 if required_tail else 12]
        if required_tail is not None:
            values.append(required_tail)
        return (
            [value for value, _ in values],
            [label for _, label in values],
        )

    def preprocess(self, job_id: str) -> JobState:
        paths = self._paths(job_id)
        project = read_json(paths.source)
        state = self.workflow.mutate_internal(
            job_id, self._mark_image_generation
        )
        try:
            base = build_base_plan(
                project,
                supported_durations=self.workflow.video_durations,
            )
            plan = base
            provider_events: list[ProviderEvent] = []
            if self.planner is not None:
                started_at = utc_now_iso()
                enriched = self.planner.normalize(
                    enrichment_prompt(project, base)
                )
                plan = accept_enrichment(
                    base, self._structured_value(enriched)
                )
                if isinstance(enriched, StructuredResult):
                    provider_events.append(
                        self._event(
                            provider="openai",
                            operation="normalize_project",
                            model=enriched.model,
                            request_id=enriched.request_id,
                            usage=enriched.usage,
                            started_at=started_at,
                        )
                    )
            references_by_name = self._character_references(state, paths)
            project_references = {
                scene.scene_id: self._embedded_references(
                    project,
                    scene_id=scene.scene_id,
                )
                for scene in plan.scenes
            }
            generated_assets: dict[str, AssetRecord] = {}
            scene_asset_ids: dict[str, list[str]] = {}
            previous_scene_boundary: bytes | None = None

            for scene in plan.scenes:
                boundaries: list[str] = []
                first_shot = scene.shots[0]
                start_id = f"{scene.scene_id}-start"
                start_references = [
                    (
                        references_by_name[name],
                        f"authoritative angle grid for character {name}",
                    )
                    for name in first_shot.characters_present
                    if name in references_by_name
                ]
                start_references.extend(
                    project_references[scene.scene_id].values()
                )
                required_tail = None
                if previous_scene_boundary is not None:
                    required_tail = (
                        previous_scene_boundary,
                        "preceding scene boundary for continuity",
                    )
                start_values, start_labels = self._bounded_references(
                    start_references,
                    required_tail=required_tail,
                )
                start_prompt = image_prompt(
                    plan=plan,
                    scene=scene,
                    shot=first_shot,
                    boundary="start",
                )
                start_prompt = self._label_references(
                    start_prompt, start_labels
                )
                start, start_event = self._generate_image(
                    prompt=start_prompt,
                    references=start_values,
                    scene_id=scene.scene_id,
                    shot_id=first_shot.shot_id,
                    operation="generate_start_frame",
                )
                provider_events.append(start_event)
                generated_assets[start_id] = self._store_image(
                    paths=paths,
                    job_id=job_id,
                    scene_id=scene.scene_id,
                    shot_id=first_shot.shot_id,
                    asset_id=start_id,
                    kind="start_frame",
                    value=start.value,
                    prompt=start_prompt,
                    shared_by=[f"{first_shot.shot_id}:start"],
                )
                boundaries.append(start_id)
                prior = start.value
                for index, shot in enumerate(scene.shots):
                    final = index == len(scene.shots) - 1
                    boundary_id = (
                        f"{scene.scene_id}-end"
                        if final
                        else f"{scene.scene_id}-boundary-{index + 1}"
                    )
                    character_refs = [
                        (
                            references_by_name[name],
                            f"authoritative angle grid for character {name}",
                        )
                        for name in shot.characters_present
                        if name in references_by_name
                    ]
                    character_refs.extend(
                        project_references[scene.scene_id].values()
                    )
                    reference_values, reference_labels = self._bounded_references(
                        character_refs,
                        required_tail=(
                            prior,
                            "approved prior boundary for this shot",
                        ),
                    )
                    end_prompt = image_prompt(
                        plan=plan,
                        scene=scene,
                        shot=shot,
                        boundary="end",
                    )
                    end_prompt = self._label_references(
                        end_prompt, reference_labels
                    )
                    generated, generated_event = self._generate_image(
                        prompt=end_prompt,
                        references=reference_values,
                        scene_id=scene.scene_id,
                        shot_id=shot.shot_id,
                        operation="generate_end_frame",
                    )
                    provider_events.append(generated_event)
                    shared = [f"{shot.shot_id}:end"]
                    if not final:
                        shared.append(f"{scene.shots[index + 1].shot_id}:start")
                    generated_assets[boundary_id] = self._store_image(
                        paths=paths,
                        job_id=job_id,
                        scene_id=scene.scene_id,
                        shot_id=shot.shot_id,
                        asset_id=boundary_id,
                        kind="end_frame",
                        value=generated.value,
                        prompt=end_prompt,
                        shared_by=shared,
                    )
                    boundaries.append(boundary_id)
                    prior = generated.value
                previous_scene_boundary = prior
                scene_asset_ids[scene.scene_id] = boundaries

            atomic_write_json(paths.normalized_plan, plan.model_dump(mode="json"))

            def complete(current: JobState) -> None:
                current.normalized_plan = plan
                current.assets.update(generated_assets)
                self._append_events(current, provider_events)
                for scene in current.scenes:
                    scene.asset_ids = scene_asset_ids[scene.scene_id]
                    scene.status = SceneStatus.AWAITING_APPROVAL
                    scene.scene_version = 1
                current.status = JobStatus.AWAITING_SCENE_APPROVAL
                current.stage = "awaiting_scene_approval"
                current.error = None

            return self.workflow.mutate_internal(job_id, complete)
        except Exception as error:
            self.fail_job(job_id, "scene_image_generation_failed", error)
            raise

    @staticmethod
    def _mark_image_generation(state: JobState) -> None:
        state.status = JobStatus.GENERATING_SCENE_IMAGES
        state.stage = "generating_scene_images"
        state.error = None
        for scene in state.scenes:
            scene.status = SceneStatus.IMAGES_GENERATING

    def revise_image(
        self,
        job_id: str,
        scene_id: str,
        asset_id: str,
        revision_request: Path,
    ) -> JobState:
        paths = self._paths(job_id)
        request = read_json(revision_request)
        state = self.workflow.internal_state(job_id)
        if state.normalized_plan is None:
            raise RuntimeError("Normalized plan is missing")
        scene_plan = next(
            item
            for item in state.normalized_plan.scenes
            if item.scene_id == scene_id
        )
        asset = state.assets[asset_id]
        shot = next(
            item
            for item in scene_plan.shots
            if item.shot_id == asset.shot_id
        )
        references_by_name = self._character_references(state, paths)
        project = read_json(paths.source)
        reference_pairs = [
            (
                references_by_name[name],
                f"authoritative angle grid for character {name}",
            )
            for name in shot.characters_present
            if name in references_by_name
        ]
        reference_pairs.extend(
            self._embedded_references(
                project,
                scene_id=scene_id,
            ).values()
        )
        required_tail = (
            self.store.resolve_asset(
                job_id, asset.current.storage_path
            ).read_bytes(),
            "current boundary image being revised",
        )
        reference_path = request.get("reference_path")
        if reference_path:
            reference_pairs.append(
                (
                    self.store.resolve_asset(job_id, reference_path).read_bytes(),
                    "optional user-supplied revision reference",
                )
            )
        references, reference_labels = self._bounded_references(
            reference_pairs,
            required_tail=required_tail,
        )
        boundary = "start" if asset.kind == "start_frame" else "end"
        prompt = image_prompt(
            plan=state.normalized_plan,
            scene=scene_plan,
            shot=shot,
            boundary=boundary,
            instruction=str(request["instruction"]),
        )
        prompt = self._label_references(prompt, reference_labels)
        generated, generated_event = self._generate_image(
            prompt=prompt,
            references=references,
            scene_id=scene_id,
            shot_id=shot.shot_id,
            operation="revise_boundary_frame",
        )
        version = int(request["next_version"])
        path = paths.asset_version(scene_id, asset_id, version, ".png")
        metadata = self.store.save_asset(path, generated.value)
        new_version = AssetVersion(
            version=version,
            sha256=metadata["sha256"],
            bytes=metadata["bytes"],
            mime_type="image/png",
            content_url=(
                f"/v1/video-jobs/{job_id}/assets/{asset_id}?version={version}"
            ),
            storage_path=metadata["storage_path"],
            created_at=utc_now_iso(),
            prompt=prompt,
            reference_sha256=request.get("reference_sha256"),
        )

        def complete(current: JobState) -> None:
            current_asset = current.assets[asset_id]
            if current_asset.current_version != version - 1:
                raise RuntimeError("Asset changed during revision")
            current_asset.current.review_state = "superseded"
            current_asset.versions.append(new_version)
            current_asset.current_version = version
            self._append_events(current, [generated_event])
            scene = self._scene(current, scene_id)
            scene.scene_version += 1
            scene.status = SceneStatus.AWAITING_APPROVAL
            scene.approval = None
            current.status = JobStatus.AWAITING_SCENE_APPROVAL
            current.stage = f"image_revision_completed:{scene_id}:{asset_id}"
            current.error = None

        return self.workflow.mutate_internal(job_id, complete)

    def generate_scene_video(
        self,
        job_id: str,
        scene_id: str,
        *,
        manual_instruction: str | None = None,
    ) -> JobState:
        paths = self._paths(job_id)

        def started(state: JobState) -> None:
            scene = self._scene(state, scene_id)
            if scene.approval is None:
                raise RuntimeError("Scene is not approved")
            scene.status = SceneStatus.VIDEO_GENERATING
            state.status = JobStatus.GENERATING_VIDEOS
            state.stage = f"video_generating:{scene_id}"

        state = self.workflow.mutate_internal(job_id, started)
        if state.normalized_plan is None:
            raise RuntimeError("Normalized plan is missing")
        scene_plan = next(
            item
            for item in state.normalized_plan.scenes
            if item.scene_id == scene_id
        )
        scene_record = self._scene(state, scene_id)
        boundaries = [state.assets[item] for item in scene_record.asset_ids]
        character_refs = self._character_references(state, paths)
        prior_outputs: dict[str, Path] = {}
        correction: str | None = manual_instruction
        max_creative_attempts = 2
        first_attempt_number = len(scene_record.video_attempts) + 1

        for creative_index in range(max_creative_attempts):
            attempt_number = first_attempt_number + creative_index
            attempt_root = paths.video_attempt(scene_id, attempt_number)
            attempt_root.mkdir(parents=True, exist_ok=True)
            attempt_started = utc_now_iso()
            attempt_events: list[ProviderEvent] = []
            targets = set(shot.shot_id for shot in scene_plan.shots)
            if creative_index and correction:
                latest_report = (
                    scene_record.video_attempts[-1].critic
                    if scene_record.video_attempts
                    else None
                )
                issue_targets = {
                    issue.shot_id
                    for issue in (latest_report.issues if latest_report else [])
                    if issue.shot_id
                }
                if issue_targets:
                    targets = issue_targets

            for index, shot in enumerate(scene_plan.shots):
                if shot.shot_id not in targets and shot.shot_id in prior_outputs:
                    continue
                start = self.store.resolve_asset(
                    job_id, boundaries[index].current.storage_path
                ).read_bytes()
                end = (
                    self.store.resolve_asset(
                        job_id, boundaries[index + 1].current.storage_path
                    ).read_bytes()
                    if shot.requires_end_frame
                    else None
                )
                video_started_at = utc_now_iso()
                generated_video = self.videos.generate(
                    prompt=video_prompt(
                        plan=state.normalized_plan,
                        scene=scene_plan,
                        shot=shot,
                        correction=correction,
                    ),
                    negative_prompt=shot.negative_prompt,
                    start_image=start,
                    end_image=end,
                    character_images=[
                        character_refs[name]
                        for name in shot.characters_present
                        if name in character_refs
                    ],
                    duration_seconds=shot.duration_seconds,
                    seed=stable_seed(
                        job_id,
                        scene_id,
                        shot.shot_id,
                        str(scene_record.scene_version),
                        str(attempt_number),
                    ),
                )
                attempt_events.append(
                    self._event(
                        provider=getattr(
                            self.videos, "provider_name", "video_provider"
                        ),
                        operation="generate_shot_video",
                        model=generated_video.model,
                        request_id=generated_video.request_id,
                        scene_id=scene_id,
                        shot_id=shot.shot_id,
                        attempt=attempt_number,
                        started_at=video_started_at,
                        artifact_sha256=sha256_bytes(
                            generated_video.value
                        ),
                    )
                )
                raw_path = attempt_root / f"{shot.shot_id}.raw.mp4"
                normalized_path = attempt_root / f"{shot.shot_id}.mp4"
                atomic_write_bytes(raw_path, generated_video.value)
                self._normalize_video(
                    raw_path, normalized_path, shot.duration_seconds
                )
                prior_outputs[shot.shot_id] = normalized_path

            scene_candidate = attempt_root / "scene.mp4"
            self._concat(
                [prior_outputs[shot.shot_id] for shot in scene_plan.shots],
                scene_candidate,
            )
            editorial_target = float(
                scene_plan.editorial_target_duration_seconds
            )
            if editorial_target < float(scene_plan.duration_seconds):
                conformed_scene = attempt_root / "scene-editorial.mp4"
                self._normalize_video(
                    scene_candidate,
                    conformed_scene,
                    editorial_target,
                )
                scene_candidate = conformed_scene
            if scene_record.audio_asset_id:
                audio = state.assets[scene_record.audio_asset_id].current
                with_audio = attempt_root / "scene-with-audio.mp4"
                self._replace_audio(
                    scene_candidate,
                    self.store.resolve_asset(job_id, audio.storage_path),
                    with_audio,
                )
                scene_candidate = with_audio
            report = self._critique(
                state=state,
                scene_plan=scene_plan,
                boundaries=boundaries,
                candidate=scene_candidate,
                character_references=character_refs,
                attempt=attempt_number,
                event_sink=attempt_events,
            )
            atomic_write_json(
                attempt_root / "critic.json", report.model_dump(mode="json")
            )
            video_attempt = VideoAttempt(
                attempt=attempt_number,
                status="passed" if report.passed else "failed_critic",
                started_at=attempt_started,
                completed_at=utc_now_iso(),
                critic=report,
            )

            def record_attempt(
                current: JobState,
                *,
                saved_attempt: VideoAttempt = video_attempt,
                saved_report: CriticReport = report,
                saved_index: int = creative_index,
                saved_attempt_number: int = attempt_number,
                saved_events: list[ProviderEvent] = attempt_events,
            ) -> None:
                scene = self._scene(current, scene_id)
                scene.video_attempts.append(saved_attempt)
                self._append_events(current, saved_events)
                scene.status = (
                    SceneStatus.COMPLETED
                    if saved_report.passed
                    else (
                        SceneStatus.VIDEO_RETRYING
                        if saved_index == 0
                        else SceneStatus.NEEDS_ATTENTION
                    )
                )
                current.stage = (
                    f"critic_passed:{scene_id}"
                    if saved_report.passed
                    else (
                        f"critic_failed:{scene_id}:"
                        f"attempt:{saved_attempt_number}"
                    )
                )

            state = self.workflow.mutate_internal(job_id, record_attempt)
            scene_record = self._scene(state, scene_id)
            if report.passed:
                return self._publish_scene(
                    state, scene_record, scene_candidate, report
                )
            correction = report.retry_prompt or "\n".join(
                issue.correction for issue in report.issues
            )

        def attention(current: JobState) -> None:
            scene = self._scene(current, scene_id)
            scene.status = SceneStatus.NEEDS_ATTENTION
            current.status = JobStatus.NEEDS_ATTENTION
            current.stage = f"needs_attention:{scene_id}"

        return self.workflow.mutate_internal(job_id, attention)

    def assemble_project(self, job_id: str) -> JobState:
        paths = self._paths(job_id)
        state = self.workflow.internal_state(job_id)
        if not state.scenes or any(
            scene.status != SceneStatus.COMPLETED for scene in state.scenes
        ):
            raise RuntimeError("All scenes must pass before project assembly")
        videos = [
            self.store.resolve_asset(
                job_id,
                state.assets[scene.completed_video_asset_id or ""].current.storage_path,
            )
            for scene in sorted(state.scenes, key=lambda item: item.sequence_number)
        ]
        final_path = paths.final_video()
        self._concat(videos, final_path)
        value = final_path.read_bytes()
        asset_id = f"{job_id}-final"
        version = AssetVersion(
            version=1,
            sha256=sha256_bytes(value),
            bytes=len(value),
            mime_type="video/mp4",
            content_url=f"/v1/video-jobs/{job_id}/assets/{asset_id}",
            storage_path=final_path.as_posix(),
            created_at=utc_now_iso(),
            review_state="approved",
        )

        def complete(current: JobState) -> None:
            current.assets[asset_id] = AssetRecord(
                asset_id=asset_id,
                scene_id="project",
                kind="project_video",
                current_version=1,
                versions=[version],
            )
            current.final_video_asset_id = asset_id
            current.status = JobStatus.COMPLETED
            current.stage = "completed"
            current.completed_at = utc_now_iso()

        completed = self.workflow.mutate_internal(job_id, complete)
        atomic_write_json(
            paths.manifest,
            {
                "schema_version": 1,
                "job_id": job_id,
                "status": "completed",
                "project_id": completed.project_id,
                "project_revision": completed.project_revision,
                "completed_at": completed.completed_at,
                "final_video": version.model_dump(mode="json"),
                "scene_assets": {
                    scene.scene_id: scene.completed_video_asset_id
                    for scene in completed.scenes
                },
                "models": {
                    **completed.model_versions,
                },
            },
        )
        return completed

    def _publish_scene(
        self,
        state: JobState,
        scene: SceneRecord,
        candidate: Path,
        report: CriticReport,
    ) -> JobState:
        paths = self._paths(state.job_id)
        final = paths.root / "scenes" / scene.scene_id / "scene.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate, final)
        value = final.read_bytes()
        asset_id = f"{scene.scene_id}-video"
        version_number = (
            state.assets[asset_id].current_version + 1
            if asset_id in state.assets
            else 1
        )
        version = AssetVersion(
            version=version_number,
            sha256=sha256_bytes(value),
            bytes=len(value),
            mime_type="video/mp4",
            content_url=(
                f"/v1/video-jobs/{state.job_id}/assets/{asset_id}"
                f"?version={version_number}"
            ),
            storage_path=final.as_posix(),
            created_at=utc_now_iso(),
            review_state="approved",
        )

        def publish(current: JobState) -> None:
            current_scene = self._scene(current, scene.scene_id)
            existing = current.assets.get(asset_id)
            if existing:
                existing.current.review_state = "superseded"
                existing.current_version = version_number
                existing.versions.append(version)
            else:
                current.assets[asset_id] = AssetRecord(
                    asset_id=asset_id,
                    scene_id=scene.scene_id,
                    kind="scene_video",
                    current_version=version_number,
                    versions=[version],
                )
            current_scene.completed_video_asset_id = asset_id
            current_scene.status = SceneStatus.COMPLETED
            if all(
                item.status == SceneStatus.COMPLETED for item in current.scenes
            ):
                current.status = JobStatus.ASSEMBLING
                current.stage = "assembly_queued"
            elif any(
                item.status == SceneStatus.AWAITING_APPROVAL
                for item in current.scenes
            ):
                current.status = JobStatus.AWAITING_SCENE_APPROVAL
                current.stage = "awaiting_scene_approval"
            else:
                current.status = JobStatus.GENERATING_VIDEOS
                current.stage = "generating_videos"

        published = self.workflow.mutate_internal(state.job_id, publish)
        if published.status == JobStatus.ASSEMBLING:
            published = self.workflow.queue_internal_submission(
                state.job_id,
                submission_id="assemble:v1",
                operation="assemble",
                parameters={"job_id": state.job_id},
                idempotency_token=f"{state.job_id}:assemble:v1",
                run_key="assemble",
                success_stage="assembly_queued",
                unknown_stage="assembly_submission_unknown",
            )
        return published

    def _critique(
        self,
        *,
        state: JobState,
        scene_plan: Any,
        boundaries: list[AssetRecord],
        candidate: Path,
        character_references: dict[str, bytes],
        attempt: int,
        event_sink: list[ProviderEvent],
    ) -> CriticReport:
        if self.planner is None:
            raise RuntimeError("A critic provider is required")
        frame_values = self._sample_frames(candidate, count=8)
        anchors = [
            self.store.resolve_asset(
                state.job_id, asset.current.storage_path
            ).read_bytes()
            for asset in boundaries
        ]
        transcript = ""
        if self.transcriber is not None and any(
            shot.sound_intent for shot in scene_plan.shots
        ):
            with tempfile.NamedTemporaryFile(suffix=".wav") as audio:
                run_ffmpeg(
                    [
                        "-i",
                        candidate.as_posix(),
                        "-vn",
                        "-ac",
                        "1",
                        "-ar",
                        "16000",
                        audio.name,
                    ]
                )
                transcript = self.transcriber.transcribe(audio.name)
        payload = {
            "project_id": state.project_id,
            "scene": scene_plan.model_dump(mode="json"),
            "attempt": attempt,
            "video_probe": probe_video(candidate),
            "transcript": transcript,
            "expected_dialogue": scene_plan.dialogue,
            "character_names": sorted(character_references),
            "anchor_data_urls": [
                self._data_url(value, "image/png") for value in anchors
            ],
            "frame_data_urls": [
                self._data_url(value, "image/jpeg") for value in frame_values
            ],
        }
        started_at = utc_now_iso()
        result = self.planner.critique(payload)
        raw = self._structured_value(result)
        if isinstance(result, StructuredResult):
            event_sink.append(
                self._event(
                    provider="openai",
                    operation="critic_review",
                    model=result.model,
                    request_id=result.request_id,
                    usage=result.usage,
                    scene_id=scene_plan.scene_id,
                    attempt=attempt,
                    started_at=started_at,
                )
            )
        raw.setdefault("attempt", attempt)
        raw.setdefault("model", getattr(self.planner, "planner_model", "critic"))
        raw.setdefault("created_at", utc_now_iso())
        report = CriticReport.model_validate(raw)
        report.passed = self._passes(report)
        return report

    @staticmethod
    def _passes(report: CriticReport) -> bool:
        return (
            not any(issue.severity == "critical" for issue in report.issues)
            and report.identity_score >= 0.85
            and report.anchor_score >= 0.85
            and report.continuity_score >= 0.80
            and report.action_score >= 0.75
            and report.camera_score >= 0.75
            and (
                report.dialogue_score is None or report.dialogue_score >= 0.80
            )
            and report.overall_score >= 0.80
        )

    @staticmethod
    def _data_url(value: bytes, mime_type: str) -> str:
        return f"data:{mime_type};base64,{base64.b64encode(value).decode()}"

    @staticmethod
    def _sample_frames(path: Path, *, count: int) -> list[bytes]:
        with tempfile.TemporaryDirectory(prefix="critic-frames-") as directory:
            output = Path(directory) / "frame-%02d.jpg"
            duration = float(probe_video(path)["format"]["duration"])
            run_ffmpeg(
                [
                    "-i",
                    path.as_posix(),
                    "-vf",
                    f"fps={count / max(duration, 0.001)}",
                    "-frames:v",
                    str(count),
                    "-q:v",
                    "2",
                    output.as_posix(),
                ]
            )
            return [
                item.read_bytes() for item in sorted(Path(directory).glob("*.jpg"))
            ]

    @staticmethod
    def _normalize_video(
        source: Path, target: Path, duration_seconds: float
    ) -> None:
        run_ffmpeg(
            [
                "-i",
                source.as_posix(),
                "-t",
                str(duration_seconds),
                "-vf",
                (
                    "scale=1920:1080:force_original_aspect_ratio=decrease,"
                    "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24"
                ),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-movflags",
                "+faststart",
                target.as_posix(),
            ]
        )

    @staticmethod
    def _concat(inputs: list[Path], target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", encoding="utf-8"
        ) as listing:
            for path in inputs:
                escaped = path.resolve().as_posix().replace("'", "'\\''")
                listing.write(f"file '{escaped}'\n")
            listing.flush()
            run_ffmpeg(
                [
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    listing.name,
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    target.as_posix(),
                ]
            )

    @staticmethod
    def _replace_audio(video: Path, audio: Path, target: Path) -> None:
        run_ffmpeg(
            [
                "-i",
                video.as_posix(),
                "-i",
                audio.as_posix(),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-ar",
                "48000",
                "-shortest",
                "-movflags",
                "+faststart",
                target.as_posix(),
            ]
        )

    @staticmethod
    def _scene(state: JobState, scene_id: str) -> SceneRecord:
        return next(scene for scene in state.scenes if scene.scene_id == scene_id)

    def _store_image(
        self,
        *,
        paths: Any,
        job_id: str,
        scene_id: str,
        shot_id: str,
        asset_id: str,
        kind: str,
        value: bytes,
        prompt: str,
        shared_by: list[str],
    ) -> AssetRecord:
        path = paths.asset_version(scene_id, asset_id, 1, ".png")
        metadata = self.store.save_asset(path, value)
        return AssetRecord(
            asset_id=asset_id,
            scene_id=scene_id,
            shot_id=shot_id,
            kind=kind,
            current_version=1,
            versions=[
                AssetVersion(
                    version=1,
                    sha256=metadata["sha256"],
                    bytes=metadata["bytes"],
                    mime_type="image/png",
                    content_url=(
                        f"/v1/video-jobs/{job_id}/assets/{asset_id}?version=1"
                    ),
                    storage_path=metadata["storage_path"],
                    created_at=utc_now_iso(),
                    prompt=prompt,
                )
            ],
            shared_by=shared_by,
        )

    def fail_scene(
        self,
        job_id: str,
        scene_id: str,
        code: str,
        error: Exception,
    ) -> None:
        def fail(state: JobState) -> None:
            scene = self._scene(state, scene_id)
            scene.status = SceneStatus.FAILED
            error_payload: dict[str, Any] = {
                "code": code,
                "message": "The scene generation worker failed.",
                "type": type(error).__name__,
            }
            provider_code = getattr(error, "code", None)
            if provider_code:
                error_payload.update(
                    {
                        "message": str(error),
                        "provider_code": str(provider_code),
                        "retryable": bool(
                            getattr(error, "retryable", False)
                        ),
                    }
                )
            scene.error = error_payload
            state.status = JobStatus.FAILED
            state.stage = f"failed:{scene_id}"
            state.error = scene.error

        self.workflow.mutate_internal(job_id, fail)

    def fail_job(self, job_id: str, code: str, error: Exception) -> None:
        def fail(state: JobState) -> None:
            state.status = JobStatus.FAILED
            state.stage = "failed"
            state.error = {
                "code": code,
                "message": "The generation worker failed.",
                "type": type(error).__name__,
            }

        self.workflow.mutate_internal(job_id, fail)
