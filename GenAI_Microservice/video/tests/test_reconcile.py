from pathlib import Path

from orpheus_video.models import (
    CharacterBinding,
    JobState,
    JobStatus,
    OutputProfile,
    utc_now_iso,
)
from orpheus_video.reconcile import _persist_job_cost
from orpheus_video.storage import WorkflowStore


class RecordingObserver:
    def __init__(self) -> None:
        self.states = []

    def persist(self, state) -> None:
        self.states.append(state.model_copy(deep=True))


def test_cost_reconciliation_updates_volume_state_and_delta_mirror(
    tmp_path: Path,
) -> None:
    store = WorkflowStore(tmp_path)
    store.initialize()
    job_id = "8cbb9c83-32b3-4f83-85fb-8ec0242331e1"
    paths = store.paths("2026-07-26", job_id)
    store.create_directory(paths.root)
    now = utc_now_iso()
    state = JobState(
        job_id=job_id,
        project_id="project-1",
        project_revision=1,
        source_hash="a" * 64,
        status=JobStatus.COMPLETED,
        stage="completed",
        created_at=now,
        updated_at=now,
        output=OutputProfile(),
        prompt_version="test",
        model_versions={},
        character_bindings=[
            CharacterBinding(
                character_id="char-1",
                name="Rahul",
                character_job_id="job-1",
            )
        ],
        character_dependencies=[],
    )
    state.costs.openai_estimated_usd = 1.25
    state.costs.gemini_estimated_usd = 2.5
    store.write_state(paths, state.model_dump(mode="json"))
    store.register(paths)
    observer = RecordingObserver()

    updated = _persist_job_cost(
        store,
        observer,
        job_id=job_id,
        list_cost_usd=0.75,
    )

    assert updated.costs.databricks_job_list_cost_usd == 0.75
    assert updated.costs.total_observed_usd == 4.5
    assert updated.costs.cost_status == "reconciled_list_price"
    assert updated.state_version == 2
    assert len(observer.states) == 1
    durable = JobState.model_validate(store.read_state(job_id))
    assert durable.costs.total_observed_usd == 4.5
