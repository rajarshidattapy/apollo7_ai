from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import pytest

from orpheus_character.storage import VolumeStore, atomic_write_bytes, read_json


def test_volume_layout_idempotency_and_deletion_tombstone(tmp_path: Path) -> None:
    store = VolumeStore(tmp_path)
    store.ensure_ready()
    job_id = str(uuid.uuid4())
    paths = store.paths("2026-07-25", job_id)
    atomic_write_bytes(paths.source, b"source")

    key_hash = hashlib.sha256(b"request-key").hexdigest()
    created, record = store.reserve_idempotency(key_hash, job_id, "abc")
    assert created is True
    assert record["job_id"] == job_id
    replay, _ = store.reserve_idempotency(key_hash, str(uuid.uuid4()), "abc")
    assert replay is False

    store.delete_job(
        paths,
        {
            "job_id": job_id,
            "deleted_at": "2026-07-25T12:00:00+00:00",
        },
    )
    assert not paths.root.exists()
    assert read_json(store.deleted_record(job_id))["job_id"] == job_id
    assert store.idempotency_path(key_hash).exists()


def test_files_api_requires_governed_volume_path(tmp_path: Path) -> None:
    store = VolumeStore(tmp_path)
    with pytest.raises(ValueError):
        store.files_api_url("https://workspace.example", tmp_path / "asset.png")

    url = store.files_api_url(
        "https://workspace.example/",
        Path("/Volumes/catalog/schema/volume/a file.png"),
    )
    assert url == (
        "https://workspace.example/api/2.0/fs/files"
        "/Volumes/catalog/schema/volume/a%20file.png"
    )
    assert store.files_api_url(
        "workspace.example",
        Path("/Volumes/catalog/schema/volume/asset.png"),
    ).startswith("https://workspace.example/")
