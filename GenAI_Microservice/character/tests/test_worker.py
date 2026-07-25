from __future__ import annotations

import argparse
import io
import uuid
from pathlib import Path

import pytest
from PIL import Image

from orpheus_character.models import utc_now_iso
from orpheus_character.openai_images import GenerationFailed
from orpheus_character.storage import (
    JobPaths,
    atomic_write_json,
    read_json,
    sha256_bytes,
)
from orpheus_character.worker import CharacterWorker, _run_async


def png_bytes(color: str = "blue") -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (128, 192), color).save(output, format="PNG")
    return output.getvalue()


class FakeSink:
    def __init__(self):
        self.events = []
        self.jobs = []

    def upsert_event(self, event):
        self.events.append(event)

    def upsert_job(self, job):
        self.jobs.append(job)


class FakeGenerator:
    async def edit(self, *, job_id, run_id, operation, angle, record, **kwargs):
        if angle == "right":
            await record(
                {
                    "event_id": str(uuid.uuid4()),
                    "job_id": job_id,
                    "run_id": run_id,
                    "operation": operation,
                    "angle": angle,
                    "attempt": 1,
                    "status": "failed",
                    "started_at": utc_now_iso(),
                    "finished_at": utc_now_iso(),
                    "latency_ms": 1,
                    "provider": "openai",
                    "request_id": "req_fail",
                    "model": "test",
                    "quality": "medium",
                    "size": "1024x1536",
                    "usage": None,
                    "pricing": None,
                    "cost_usd": None,
                    "cost_status": "unknown",
                    "bytes": 0,
                    "error": {"code": "test", "message": "failed"},
                }
            )
            raise GenerationFailed(operation, {"code": "test", "message": "failed"})
        await record(
            {
                "event_id": str(uuid.uuid4()),
                "job_id": job_id,
                "run_id": run_id,
                "operation": operation,
                "angle": angle,
                "attempt": 1,
                "status": "succeeded",
                "started_at": utc_now_iso(),
                "finished_at": utc_now_iso(),
                "latency_ms": 1,
                "provider": "openai",
                "request_id": "req_ok",
                "model": "test",
                "quality": "medium",
                "size": "1024x1536",
                "usage": None,
                "pricing": None,
                "cost_usd": 0.01,
                "cost_status": "estimated_from_usage",
                "bytes": 100,
                "error": None,
            }
        )
        return png_bytes()


class FailingNormalizationGenerator:
    async def edit(self, *, operation, **kwargs):
        raise GenerationFailed(
            operation,
            {"code": "moderation_blocked", "message": "generation refused"},
        )


def worker_args(tmp_path: Path, job_id: str, created_date: str) -> argparse.Namespace:
    return argparse.Namespace(
        job_id=job_id,
        run_id=123,
        created_date=created_date,
        volume_root=str(tmp_path),
        jobs_table="catalog.schema.jobs",
        events_table="catalog.schema.events",
        model="test",
        prompt_version="test-v1",
        secret_scope="scope",
        secret_key="key",
        attempts=3,
        concurrency=3,
    )


@pytest.mark.asyncio
async def test_async_entrypoint_runs_inside_an_existing_event_loop() -> None:
    async def value() -> int:
        return 42

    assert _run_async(value) == 42


@pytest.mark.asyncio
async def test_worker_completes_with_placeholder_when_one_angle_fails(
    tmp_path: Path,
) -> None:
    job_id = str(uuid.uuid4())
    created_date = "2026-07-25"
    paths = JobPaths(tmp_path, created_date, job_id)
    source = png_bytes()
    paths.source.parent.mkdir(parents=True)
    paths.source.write_bytes(source)
    atomic_write_json(
        paths.request,
        {
            "job_id": job_id,
            "created_at": utc_now_iso(),
            "source_sha256": sha256_bytes(source),
            "idempotency_key_hash": None,
        },
    )
    args = worker_args(tmp_path, job_id, created_date)
    sink = FakeSink()
    result = await CharacterWorker(args, sink=sink, generator=FakeGenerator()).run()
    assert result["status"] == "completed_with_warnings"
    assert result["missing_angles"] == ["right"]
    assert paths.normalized.exists()
    assert paths.grid.exists()
    assert paths.manifest.exists()
    assert read_json(paths.manifest)["costs"]["unknown_cost_events"] == 1
    assert len(read_json(paths.request)["events"]) == 9
    assert sink.jobs[-1]["status"] == "completed_with_warnings"


@pytest.mark.asyncio
async def test_normalization_failure_fails_job_without_final_outputs(
    tmp_path: Path,
) -> None:
    job_id = str(uuid.uuid4())
    created_date = "2026-07-25"
    paths = JobPaths(tmp_path, created_date, job_id)
    source = png_bytes()
    paths.source.parent.mkdir(parents=True)
    paths.source.write_bytes(source)
    atomic_write_json(
        paths.request,
        {
            "job_id": job_id,
            "created_at": utc_now_iso(),
            "source_sha256": sha256_bytes(source),
            "idempotency_key_hash": None,
        },
    )
    sink = FakeSink()
    worker = CharacterWorker(
        worker_args(tmp_path, job_id, created_date),
        sink=sink,
        generator=FailingNormalizationGenerator(),
    )
    with pytest.raises(GenerationFailed):
        await worker.run()

    manifest = read_json(paths.manifest)
    assert manifest["status"] == "failed"
    assert manifest["error"]["code"] == "moderation_blocked"
    assert set(manifest["assets"]) == {"source"}
    assert not paths.normalized.exists()
    assert not paths.grid.exists()
