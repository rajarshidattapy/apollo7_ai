from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

from orpheus_video.storage import StateVersionConflict, WorkflowStore


def test_idempotency_reservation_is_exclusive(tmp_path) -> None:
    store = WorkflowStore(tmp_path)
    store.initialize()
    job_id = str(uuid.uuid4())
    created, record = store.reserve_idempotency(
        "approve:key",
        payload_hash="a" * 64,
        job_id=job_id,
    )
    assert created is True
    assert record["status"] == "reserved"

    duplicate, existing = store.reserve_idempotency(
        "approve:key",
        payload_hash="a" * 64,
        job_id=str(uuid.uuid4()),
    )
    assert duplicate is False
    assert existing["job_id"] == job_id


def test_state_versions_are_compare_and_swap_and_recover_stale_mirror(
    tmp_path,
) -> None:
    store = WorkflowStore(tmp_path)
    store.initialize()
    paths = store.paths("2026-07-26", str(uuid.uuid4()))
    store.create_directory(paths.root)
    store.register(paths)
    store.write_state(paths, {"state_version": 1, "value": "first"})
    with pytest.raises(StateVersionConflict):
        store.write_state(paths, {"state_version": 1, "value": "conflict"})

    store.write_json(
        paths.state_version(2),
        {"state_version": 2, "value": "committed-before-mirror"},
    )
    assert store.read_state(paths.job_id)["value"] == "committed-before-mirror"
    assert store.list_job_ids() == [paths.job_id]


def test_concurrent_project_revisions_are_unique_and_contiguous(
    tmp_path,
) -> None:
    store = WorkflowStore(tmp_path)
    store.initialize()

    def reserve(index: int):
        return store.reserve_revision(
            "project-1",
            f"source-{index}",
            f"00000000-0000-4000-8000-{index:012d}",
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(reserve, range(1, 9)))

    assert sorted(revision for revision, _ in results) == list(range(1, 9))
    assert all(existing_job_id is None for _, existing_job_id in results)
