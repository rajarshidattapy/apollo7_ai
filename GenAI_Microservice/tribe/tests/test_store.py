from __future__ import annotations

from pathlib import Path

from tribe_service.models import (
    CriticJobMetadata,
    JobProgress,
    JobRecord,
    JobStatus,
    utc_now_iso,
)
from tribe_service.store import JobStore


def record(job_id: str, path: Path) -> JobRecord:
    now = utc_now_iso()
    return JobRecord(
        job_id=job_id,
        status=JobStatus.RUNNING,
        created_at=now,
        updated_at=now,
        input_path=str(path),
        original_filename="video.mp4",
        content_type="video/mp4",
        source_sha256="a" * 64,
        source_bytes=5,
        metadata=CriticJobMetadata(),
        progress=JobProgress(stage="running"),
    )


def test_store_round_trip_and_recovery(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs")
    created = record("a" * 32, tmp_path / "video.mp4")
    store.create(created)

    assert store.get(created.job_id) == created
    assert [item.job_id for item in store.recoverable()] == [created.job_id]

    updated = store.update(
        created.job_id,
        lambda item: setattr(item, "status", JobStatus.SUCCEEDED),
    )
    assert updated.status == JobStatus.SUCCEEDED
    assert store.recoverable() == []
