from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import quote


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_bytes(value)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    encoded = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False).encode(
        "utf-8"
    )
    atomic_write_bytes(path, encoded)


def read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TypeError(f"Expected JSON object in {path}")
    return data


def validate_job_id(job_id: str) -> str:
    parsed = uuid.UUID(job_id)
    if str(parsed) != job_id.lower():
        raise ValueError("job_id must be a canonical UUID")
    return str(parsed)


@dataclass(frozen=True)
class JobPaths:
    volume_root: Path
    created_date: str
    job_id: str

    def __post_init__(self) -> None:
        validate_job_id(self.job_id)
        date.fromisoformat(self.created_date)

    @property
    def root(self) -> Path:
        return (
            self.volume_root
            / "characters"
            / f"created_date={self.created_date}"
            / f"job_id={self.job_id}"
        )

    @property
    def source(self) -> Path:
        return self.root / "source" / "source.png"

    @property
    def normalized(self) -> Path:
        return self.root / "outputs" / "normalized.png"

    @property
    def grid(self) -> Path:
        return self.root / "outputs" / "angle-grid.png"

    @property
    def request(self) -> Path:
        return self.root / "_request.json"

    @property
    def manifest(self) -> Path:
        return self.root / "manifest.json"


class VolumeStore:
    def __init__(self, volume_root: Path):
        self.volume_root = volume_root

    def ensure_ready(self) -> None:
        self.volume_root.mkdir(parents=True, exist_ok=True)
        (self.volume_root / "_idempotency").mkdir(exist_ok=True)
        (self.volume_root / "_deleted").mkdir(exist_ok=True)

    def write_bytes(self, path: Path, value: bytes) -> None:
        atomic_write_bytes(path, value)

    def write_json(self, path: Path, value: dict[str, Any]) -> None:
        atomic_write_json(path, value)

    def read_json(self, path: Path) -> dict[str, Any]:
        return read_json(path)

    def read_bytes(self, path: Path) -> bytes:
        return path.read_bytes()

    def exists(self, path: Path) -> bool:
        return path.exists()

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def asset_metadata(self, path: Path, value: bytes | None = None) -> dict[str, Any]:
        if value is not None:
            return {
                "volume_uri": path.as_posix(),
                "mime_type": "image/png",
                "bytes": len(value),
                "sha256": sha256_bytes(value),
            }
        return asset_metadata(path)

    def paths(self, created_date: str, job_id: str) -> JobPaths:
        return JobPaths(self.volume_root, created_date, validate_job_id(job_id))

    def register_job(self, paths: JobPaths) -> None:
        # Local mode can discover jobs from the date-partitioned directory tree.
        return None

    def locate(self, job_id: str) -> JobPaths | None:
        validate_job_id(job_id)
        matches = list(
            (self.volume_root / "characters").glob(f"created_date=*/job_id={job_id}")
        )
        if not matches:
            return None
        if len(matches) > 1:
            raise RuntimeError(f"Multiple storage records found for job {job_id}")
        created_date = matches[0].parent.name.removeprefix("created_date=")
        return self.paths(created_date, job_id)

    def deleted_record(self, job_id: str) -> Path:
        return self.volume_root / "_deleted" / f"{validate_job_id(job_id)}.json"

    def idempotency_path(self, key_hash: str) -> Path:
        if len(key_hash) != 64 or any(
            char not in "0123456789abcdef" for char in key_hash
        ):
            raise ValueError("Invalid idempotency key hash")
        return self.volume_root / "_idempotency" / f"{key_hash}.json"

    def reserve_idempotency(
        self,
        key_hash: str,
        job_id: str,
        source_sha256: str,
    ) -> tuple[bool, dict[str, Any]]:
        path = self.idempotency_path(key_hash)
        value = {
            "job_id": validate_job_id(job_id),
            "source_sha256": source_sha256,
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            # The creator may still be flushing its exclusive reservation.
            # The API's replay path waits for the complete record.
            return False, {}
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        return True, value

    def release_idempotency(self, key_hash: str, job_id: str) -> None:
        path = self.idempotency_path(key_hash)
        if not path.exists():
            return
        current = read_json(path)
        if current.get("job_id") == job_id:
            path.unlink()

    def delete_job(self, paths: JobPaths, tombstone: dict[str, Any]) -> None:
        self._assert_safe_job_root(paths)
        if paths.root.exists():
            shutil.rmtree(paths.root)
        atomic_write_json(self.deleted_record(paths.job_id), tombstone)

    def discard_job(self, paths: JobPaths) -> None:
        self._assert_safe_job_root(paths)
        if paths.root.exists():
            shutil.rmtree(paths.root)

    def _assert_safe_job_root(self, paths: JobPaths) -> None:
        expected_root = (self.volume_root / "characters").resolve()
        target = paths.root.resolve()
        if expected_root not in target.parents:
            raise RuntimeError(
                "Refusing to modify a path outside the character asset root"
            )

    def files_api_url(self, databricks_host: str, volume_path: Path) -> str:
        relative = volume_path.as_posix()
        if not relative.startswith("/Volumes/"):
            raise ValueError("Files API links require a /Volumes path")
        databricks_host = databricks_host.strip().rstrip("/")
        if "://" not in databricks_host:
            databricks_host = f"https://{databricks_host}"
        return (
            f"{databricks_host}/api/2.0/fs/files{quote(relative, safe='/')}"
        )


class DatabricksVolumeStore(VolumeStore):
    """Unity Catalog Volume access for Databricks Apps through the Files API."""

    def __init__(self, volume_root: Path, workspace_client: Any | None = None):
        super().__init__(volume_root)
        if workspace_client is None:
            from databricks.sdk import WorkspaceClient

            workspace_client = WorkspaceClient()
        self.workspace = workspace_client
        self.files = workspace_client.files

    def _locator_path(self, job_id: str) -> Path:
        return self.volume_root / "_jobs" / f"{validate_job_id(job_id)}.json"

    @staticmethod
    def _not_found(error: Exception) -> bool:
        from databricks.sdk.errors import NotFound, ResourceDoesNotExist

        return isinstance(error, (NotFound, ResourceDoesNotExist))

    @staticmethod
    def _already_exists(error: Exception) -> bool:
        from databricks.sdk.errors import AlreadyExists, ResourceAlreadyExists

        return isinstance(error, (AlreadyExists, ResourceAlreadyExists))

    def ensure_ready(self) -> None:
        for directory in ("_idempotency", "_deleted", "_jobs"):
            self.files.create_directory((self.volume_root / directory).as_posix())

    def write_bytes(self, path: Path, value: bytes) -> None:
        self.files.create_directory(path.parent.as_posix())
        self.files.upload(
            path.as_posix(),
            io.BytesIO(value),
            overwrite=True,
            use_parallel=False,
        )

    def write_json(self, path: Path, value: dict[str, Any]) -> None:
        encoded = json.dumps(
            value,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
        self.write_bytes(path, encoded)

    def _read_bytes(self, path: Path) -> bytes:
        response = self.files.download(path.as_posix())
        if response.contents is None:
            raise OSError(f"Databricks Files API returned no content for {path}")
        try:
            return response.contents.read()
        finally:
            response.contents.close()

    def read_json(self, path: Path) -> dict[str, Any]:
        data = json.loads(self._read_bytes(path).decode("utf-8"))
        if not isinstance(data, dict):
            raise TypeError(f"Expected JSON object in {path}")
        return data

    def read_bytes(self, path: Path) -> bytes:
        return self._read_bytes(path)

    def exists(self, path: Path) -> bool:
        try:
            self.files.get_metadata(path.as_posix())
            return True
        except Exception as error:
            if self._not_found(error):
                return False
            raise

    def is_file(self, path: Path) -> bool:
        return self.exists(path)

    def asset_metadata(self, path: Path, value: bytes | None = None) -> dict[str, Any]:
        content = value if value is not None else self._read_bytes(path)
        return {
            "volume_uri": path.as_posix(),
            "mime_type": "image/png",
            "bytes": len(content),
            "sha256": sha256_bytes(content),
        }

    def register_job(self, paths: JobPaths) -> None:
        self.write_json(
            self._locator_path(paths.job_id),
            {
                "job_id": paths.job_id,
                "created_date": paths.created_date,
            },
        )

    def locate(self, job_id: str) -> JobPaths | None:
        locator = self._locator_path(job_id)
        try:
            record = self.read_json(locator)
        except Exception as error:
            if self._not_found(error):
                return None
            raise
        return self.paths(str(record["created_date"]), job_id)

    def reserve_idempotency(
        self,
        key_hash: str,
        job_id: str,
        source_sha256: str,
    ) -> tuple[bool, dict[str, Any]]:
        path = self.idempotency_path(key_hash)
        value = {
            "job_id": validate_job_id(job_id),
            "source_sha256": source_sha256,
        }
        encoded = json.dumps(value, sort_keys=True).encode("utf-8")
        try:
            self.files.upload(
                path.as_posix(),
                io.BytesIO(encoded),
                overwrite=False,
                use_parallel=False,
            )
        except Exception as error:
            if self._already_exists(error):
                return False, {}
            raise
        return True, value

    def release_idempotency(self, key_hash: str, job_id: str) -> None:
        path = self.idempotency_path(key_hash)
        try:
            current = self.read_json(path)
        except Exception as error:
            if self._not_found(error):
                return
            raise
        if current.get("job_id") == job_id:
            self.files.delete(path.as_posix())

    def delete_job(self, paths: JobPaths, tombstone: dict[str, Any]) -> None:
        self._assert_safe_job_root(paths)
        try:
            self.files.delete_directory(paths.root.as_posix())
        except Exception as error:
            if not self._not_found(error):
                raise
        self.write_json(self.deleted_record(paths.job_id), tombstone)

    def discard_job(self, paths: JobPaths) -> None:
        self._assert_safe_job_root(paths)
        try:
            self.files.delete_directory(paths.root.as_posix())
        except Exception as error:
            if not self._not_found(error):
                raise

    def _assert_safe_job_root(self, paths: JobPaths) -> None:
        expected_prefix = (self.volume_root / "characters").as_posix().rstrip("/") + "/"
        if not paths.root.as_posix().startswith(expected_prefix):
            raise RuntimeError(
                "Refusing to modify a path outside the character asset root"
            )


def asset_metadata(path: Path) -> dict[str, Any]:
    return {
        "volume_uri": path.as_posix(),
        "mime_type": "image/png",
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }
