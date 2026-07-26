from __future__ import annotations

import base64
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import MethodType

import pytest
from PIL import Image

from orpheus_video.adapters import StaticCharacterGateway
from orpheus_video.jobs import RecordingJobRunner
from orpheus_video.models import (
    ApproveAsset,
    ApproveSceneRequest,
    AssetRecord,
    AssetVersion,
    CharacterDependency,
    CreateVideoJobRequest,
    CriticReport,
    SceneStatus,
    utc_now_iso,
)
from orpheus_video.providers import StaticImageGenerator, StaticVideoGenerator
from orpheus_video.storage import WorkflowStore, sha256_bytes
from orpheus_video.workers import VideoWorkers
from orpheus_video.workflow import VideoWorkflowService, WorkflowError

FIXTURE = (
    Path(__file__).parents[1] / "examples" / "old_kind_man_request.json"
)


def png_bytes(color: str = "navy") -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (320, 180), color).save(output, format="PNG")
    return output.getvalue()


def configured(
    tmp_path: Path,
    *,
    embedded_reference: bytes | None = None,
):
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if embedded_reference is not None:
        payload["project"]["reference_assets"] = [
            {
                "entity_id": "loc_kolkata_airport",
                "name": "Kolkata airport",
                "kind": "location_plate",
                "mime_type": "image/png",
                "sha256": sha256_bytes(embedded_reference),
                "data_base64": base64.b64encode(
                    embedded_reference
                ).decode("ascii"),
            }
        ]
        payload["project"]["scene_prompts"][0]["reference_asset_ids"] = [
            "loc_kolkata_airport"
        ]
    request = CreateVideoJobRequest.model_validate(payload)
    grid = png_bytes("purple")
    dependencies = {
        binding.character_job_id: CharacterDependency(
            **binding.model_dump(),
            status="completed",
            ready=True,
            angle_grid_sha256=sha256_bytes(grid),
            angle_grid_url=f"/{binding.character_id}/grid",
            normalized_sha256=sha256_bytes(grid),
            normalized_url=f"/{binding.character_id}/normalized",
        )
        for binding in request.character_bindings
    }
    assets = {
        (binding.character_job_id, "angle_grid"): grid
        for binding in request.character_bindings
    }
    assets.update(
        {
            (binding.character_job_id, "normalized"): grid
            for binding in request.character_bindings
        }
    )
    gateway = StaticCharacterGateway(dependencies=dependencies, assets=assets)
    store = WorkflowStore(tmp_path)
    jobs = RecordingJobRunner()
    workflow = VideoWorkflowService(
        store=store, characters=gateway, jobs=jobs
    )
    accepted = workflow.create(request, idempotency_key="worker-fixture")
    workers = VideoWorkers(
        workflow=workflow,
        store=store,
        characters=gateway,
        planner=None,
        images=StaticImageGenerator(png_bytes()),
        videos=StaticVideoGenerator(b"video"),
        transcriber=None,
        jobs=jobs,
    )
    return accepted, workflow, workers, jobs


def test_preprocess_generates_versioned_shared_boundaries(tmp_path: Path) -> None:
    accepted, workflow, workers, _ = configured(tmp_path)
    state = workers.preprocess(accepted.job_id)
    assert state.status == "awaiting_scene_approval"
    assert [len(scene.shot_ids) for scene in state.scenes] == [1, 2, 1, 1, 2]
    assert sum(len(scene.asset_ids) for scene in state.scenes) == 12
    assert len(state.provider_events) == 13
    assert sum(event.provider == "databricks" for event in state.provider_events) == 1
    assert state.costs.provider_usage_events == 13
    assert state.model_versions["image"] == "gpt-image-2"
    assert state.prompt_version == "video-workflow-v1"
    scene_2 = next(scene for scene in state.scenes if scene.scene_id == "scene_2")
    shared = state.assets[scene_2.asset_ids[1]]
    assert shared.shared_by == [
        "scene_2_shot_1:end",
        "scene_2_shot_2:start",
    ]
    public = workflow.status(accepted.job_id)
    first_version = public["assets"][scene_2.asset_ids[0]]["versions"][0]
    assert "storage_path" not in first_version
    assert first_version["content_url"].startswith("/v1/video-jobs/")


def test_preprocess_uses_embedded_location_reference(tmp_path: Path) -> None:
    location_plate = png_bytes("gold")
    accepted, _, workers, _ = configured(
        tmp_path,
        embedded_reference=location_plate,
    )

    workers.preprocess(accepted.job_id)

    first_call = workers.images.calls[0]
    assert first_call["references"] == 4
    assert "authoritative location_plate reference" in first_call["prompt"]
    assert "Kolkata airport" in first_call["prompt"]


def test_targeted_revision_then_exact_approval(tmp_path: Path) -> None:
    accepted, workflow, workers, jobs = configured(tmp_path)
    state = workers.preprocess(accepted.job_id)
    scene = state.scenes[0]
    asset = state.assets[scene.asset_ids[0]]
    queued = workflow.queue_image_revision(
        accepted.job_id,
        scene.scene_id,
        asset.asset_id,
        instruction="Make the rain slightly heavier",
        expected_scene_version=scene.scene_version,
        expected_asset_version=asset.current_version,
        reference=None,
        reference_suffix=".png",
        idempotency_key="revise-image",
    )
    assert queued.scene_status == "images_generating"
    revision_submission = jobs.submissions[-1]
    revised = workers.revise_image(
        accepted.job_id,
        scene.scene_id,
        asset.asset_id,
        Path(revision_submission["parameters"]["revision_request"]),
    )
    scene = revised.scenes[0]
    asset = revised.assets[asset.asset_id]
    assert scene.scene_version == 2
    assert asset.current_version == 2
    assert len(asset.versions) == 2

    approval = ApproveSceneRequest(
        scene_version=scene.scene_version,
        assets=[
            ApproveAsset(
                asset_id=asset_id,
                version=revised.assets[asset_id].current.version,
                sha256=revised.assets[asset_id].current.sha256,
            )
            for asset_id in scene.asset_ids
        ],
    )
    result = workflow.approve(
        accepted.job_id,
        scene.scene_id,
        approval,
        actor_id="frontend-user-7",
        idempotency_key="approve-scene",
    )
    assert result.scene_status == "video_queued"
    approved = workflow.internal_state(accepted.job_id).scenes[0]
    assert approved.approval is not None
    assert approved.approval.actor_id == "frontend-user-7"
    assert all(
        workflow.internal_state(accepted.job_id)
        .assets[asset_id]
        .current.review_state
        == "approved"
        for asset_id in approved.asset_ids
    )
    assert jobs.submissions[-1]["operation"] == "scene_video"


def test_critic_thresholds_reject_critical_or_low_identity() -> None:
    base = dict(
        passed=True,
        attempt=1,
        identity_score=0.9,
        anchor_score=0.9,
        continuity_score=0.9,
        action_score=0.9,
        camera_score=0.9,
        dialogue_score=0.9,
        overall_score=0.9,
        issues=[],
        retry_prompt=None,
        model="critic",
        created_at=utc_now_iso(),
    )
    assert VideoWorkers._passes(CriticReport(**base))
    base["identity_score"] = 0.84
    assert not VideoWorkers._passes(CriticReport(**base))
    base["identity_score"] = 0.9
    base["issues"] = [
        {
            "code": "identity_swap",
            "severity": "critical",
            "message": "Identity changed",
            "correction": "Preserve the approved face",
        }
    ]
    assert not VideoWorkers._passes(CriticReport(**base))


def test_stale_approval_is_rejected_before_lakeflow_submit(
    tmp_path: Path,
) -> None:
    accepted, workflow, workers, jobs = configured(tmp_path)
    state = workers.preprocess(accepted.job_id)
    scene = state.scenes[0]
    approval = ApproveSceneRequest(
        scene_version=scene.scene_version - 1,
        assets=[
            ApproveAsset(
                asset_id=asset_id,
                version=state.assets[asset_id].current.version,
                sha256=state.assets[asset_id].current.sha256,
            )
            for asset_id in scene.asset_ids
        ],
    )
    before = len(jobs.submissions)
    with pytest.raises(WorkflowError) as caught:
        workflow.approve(
            accepted.job_id,
            scene.scene_id,
            approval,
            actor_id="reviewer",
            idempotency_key="stale-approval",
        )
    assert caught.value.code == "stale_scene_version"
    assert len(jobs.submissions) == before


def test_concurrent_duplicate_approval_queues_one_lakeflow_run(
    tmp_path: Path,
) -> None:
    accepted, workflow, workers, jobs = configured(tmp_path)
    state = workers.preprocess(accepted.job_id)
    scene = state.scenes[0]
    approval = ApproveSceneRequest(
        scene_version=scene.scene_version,
        assets=[
            ApproveAsset(
                asset_id=asset_id,
                version=state.assets[asset_id].current.version,
                sha256=state.assets[asset_id].current.sha256,
            )
            for asset_id in scene.asset_ids
        ],
    )

    def approve():
        return workflow.approve(
            accepted.job_id,
            scene.scene_id,
            approval,
            actor_id="reviewer",
            idempotency_key="duplicate-approval",
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: approve(), range(2)))
    assert all(result.scene_status == "video_queued" for result in results)
    assert (
        sum(
            submission["operation"] == "scene_video"
            for submission in jobs.submissions
        )
        == 1
    )


def approval_for(state, scene):
    return ApproveSceneRequest(
        scene_version=scene.scene_version,
        assets=[
            ApproveAsset(
                asset_id=asset_id,
                version=state.assets[asset_id].current.version,
                sha256=state.assets[asset_id].current.sha256,
            )
            for asset_id in scene.asset_ids
        ],
    )


def critic_report(
    *,
    attempt: int,
    passed: bool,
    shot_id: str,
) -> CriticReport:
    score = 0.9 if passed else 0.7
    return CriticReport(
        passed=passed,
        attempt=attempt,
        identity_score=score,
        anchor_score=score,
        continuity_score=score,
        action_score=score,
        camera_score=score,
        dialogue_score=score,
        overall_score=score,
        issues=(
            []
            if passed
            else [
                {
                    "code": "anchor_drift",
                    "severity": "warning",
                    "shot_id": shot_id,
                    "timestamp_seconds": 2.0,
                    "message": "The face drifts from the approved anchor.",
                    "correction": "Lock the face to the approved anchor.",
                }
            ]
        ),
        retry_prompt=(
            None if passed else "Lock the face to the approved anchor."
        ),
        model="critic",
        created_at=utc_now_iso(),
    )


def prepare_scene_for_video(tmp_path: Path):
    accepted, workflow, workers, jobs = configured(tmp_path)
    state = workers.preprocess(accepted.job_id)
    scene = state.scenes[0]
    workflow.approve(
        accepted.job_id,
        scene.scene_id,
        approval_for(state, scene),
        actor_id="reviewer",
        idempotency_key="approve-for-video",
    )

    def normalize(source: Path, target: Path, _: int) -> None:
        target.write_bytes(source.read_bytes())

    def concatenate(inputs: list[Path], target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"".join(path.read_bytes() for path in inputs))

    workers._normalize_video = normalize
    workers._concat = concatenate
    return accepted, workflow, workers, jobs


class UncertainOnceJobRunner(RecordingJobRunner):
    def __init__(self) -> None:
        super().__init__()
        self.failed_tokens: set[str] = set()

    def submit(self, operation, parameters, *, idempotency_token):
        run_id = super().submit(
            operation,
            parameters,
            idempotency_token=idempotency_token,
        )
        if (
            operation == "scene_video"
            and idempotency_token not in self.failed_tokens
        ):
            self.failed_tokens.add(idempotency_token)
            raise TimeoutError("Lakeflow response was lost")
        return run_id


class UncertainAssemblyJobRunner(RecordingJobRunner):
    def __init__(self) -> None:
        super().__init__()
        self.failed = False

    def submit(self, operation, parameters, *, idempotency_token):
        run_id = super().submit(
            operation,
            parameters,
            idempotency_token=idempotency_token,
        )
        if operation == "assemble" and not self.failed:
            self.failed = True
            raise TimeoutError("Assembly submission response was lost")
        return run_id


def test_uncertain_lakeflow_submission_recovers_with_same_token(
    tmp_path: Path,
) -> None:
    accepted, workflow, workers, _ = configured(tmp_path)
    jobs = UncertainOnceJobRunner()
    workflow.jobs = jobs
    workers.jobs = jobs
    state = workers.preprocess(accepted.job_id)
    scene = state.scenes[0]
    approval = approval_for(state, scene)

    with pytest.raises(WorkflowError) as caught:
        workflow.approve(
            accepted.job_id,
            scene.scene_id,
            approval,
            actor_id="reviewer",
            idempotency_key="uncertain-approval",
        )
    assert caught.value.code == "lakeflow_submission_uncertain"
    uncertain = workflow.internal_state(accepted.job_id)
    assert uncertain.pending_submissions
    assert uncertain.stage.startswith("video_submission_unknown")
    public_pending = workflow.status(accepted.job_id)["pending_submissions"]
    pending_value = next(iter(public_pending.values()))
    assert "parameters" not in pending_value
    assert "idempotency_token" not in pending_value

    recovered = workflow.approve(
        accepted.job_id,
        scene.scene_id,
        approval,
        actor_id="reviewer",
        idempotency_key="uncertain-approval",
    )
    final = workflow.internal_state(accepted.job_id)
    assert recovered.scene_status == "video_queued"
    assert not final.pending_submissions
    run_key = f"video:{scene.scene_id}:v{scene.scene_version}"
    submissions = [
        item for item in jobs.submissions if item["operation"] == "scene_video"
    ]
    assert len(submissions) == 1
    assert final.run_ids[run_key] == submissions[0]["run_id"]
    events = [
        item
        for item in final.provider_events
        if item.event_id.startswith("lakeflow:scene-video:")
    ]
    assert len(events) == 1
    assert events[0].status == "completed"


def test_background_outbox_recovers_internal_assembly_submission(
    tmp_path: Path,
) -> None:
    accepted, workflow, _, _ = configured(tmp_path)
    jobs = UncertainAssemblyJobRunner()
    workflow.jobs = jobs
    with pytest.raises(WorkflowError) as caught:
        workflow.queue_internal_submission(
            accepted.job_id,
            submission_id="assemble:v1",
            operation="assemble",
            parameters={"job_id": accepted.job_id},
            idempotency_token=f"{accepted.job_id}:assemble:v1",
            run_key="assemble",
            success_stage="assembly_queued",
            unknown_stage="assembly_submission_unknown",
        )
    assert caught.value.code == "lakeflow_submission_uncertain"
    assert workflow.recover_all_pending_submissions() == 1
    state = workflow.internal_state(accepted.job_id)
    assert not state.pending_submissions
    assert state.run_ids["assemble"] == jobs.submissions[0]["run_id"]
    assert len(jobs.submissions) == 1


def test_critic_failure_regenerates_implicated_shot_once_then_passes(
    tmp_path: Path,
) -> None:
    accepted, workflow, workers, _ = prepare_scene_for_video(tmp_path)
    scene = workflow.internal_state(accepted.job_id).scenes[0]
    reports = [
        critic_report(
            attempt=1, passed=False, shot_id=scene.shot_ids[0]
        ),
        critic_report(attempt=2, passed=True, shot_id=scene.shot_ids[0]),
    ]

    def critique(self, **_):
        return reports.pop(0)

    workers._critique = MethodType(critique, workers)
    completed = workers.generate_scene_video(
        accepted.job_id, scene.scene_id
    )
    completed_scene = completed.scenes[0]
    assert completed_scene.status == "completed"
    assert [attempt.status for attempt in completed_scene.video_attempts] == [
        "failed_critic",
        "passed",
    ]
    assert len(workers.videos.calls) == 2
    assert completed_scene.completed_video_asset_id


def test_second_creative_failure_needs_attention_and_manual_retry_queues(
    tmp_path: Path,
) -> None:
    accepted, workflow, workers, jobs = prepare_scene_for_video(tmp_path)
    scene = workflow.internal_state(accepted.job_id).scenes[0]
    reports = [
        critic_report(
            attempt=1, passed=False, shot_id=scene.shot_ids[0]
        ),
        critic_report(
            attempt=2, passed=False, shot_id=scene.shot_ids[0]
        ),
    ]

    def critique(self, **_):
        return reports.pop(0)

    workers._critique = MethodType(critique, workers)
    attention = workers.generate_scene_video(
        accepted.job_id, scene.scene_id
    )
    assert attention.status == "needs_attention"
    assert attention.scenes[0].status == "needs_attention"
    assert len(attention.scenes[0].video_attempts) == 2

    retry = workflow.retry_video(
        accepted.job_id,
        scene.scene_id,
        instruction="Keep the face stable in profile.",
        idempotency_key="manual-retry",
    )
    assert retry.scene_status == "video_queued"
    assert jobs.submissions[-1]["parameters"]["manual_instruction"] == (
        "Keep the face stable in profile."
    )


def test_final_assembly_orders_scenes_and_writes_manifest_last(
    tmp_path: Path,
) -> None:
    accepted, workflow, workers, _ = configured(tmp_path)
    workers.preprocess(accepted.job_id)
    paths = workers.store.locate(accepted.job_id)
    assert paths is not None
    expected: list[bytes] = []

    def complete_scenes(current):
        for scene in current.scenes:
            value = f"{scene.sequence_number}:{scene.scene_id};".encode()
            expected.append(value)
            asset_id = f"{scene.scene_id}-video"
            path = paths.asset_version(
                scene.scene_id, asset_id, 1, ".mp4"
            )
            metadata = workers.store.save_asset(path, value)
            current.assets[asset_id] = AssetRecord(
                asset_id=asset_id,
                scene_id=scene.scene_id,
                kind="scene_video",
                current_version=1,
                versions=[
                    AssetVersion(
                        version=1,
                        sha256=metadata["sha256"],
                        bytes=metadata["bytes"],
                        mime_type="video/mp4",
                        content_url="unused",
                        storage_path=metadata["storage_path"],
                        created_at=utc_now_iso(),
                    )
                ],
            )
            scene.completed_video_asset_id = asset_id
            scene.status = SceneStatus.COMPLETED

    workflow.mutate_internal(accepted.job_id, complete_scenes)

    def concatenate(inputs: list[Path], target: Path) -> None:
        assert not paths.manifest.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"".join(path.read_bytes() for path in inputs))

    workers._concat = concatenate
    completed = workers.assemble_project(accepted.job_id)
    assert completed.status == "completed"
    assert paths.final_video().read_bytes() == b"".join(expected)
    assert paths.manifest.is_file()
