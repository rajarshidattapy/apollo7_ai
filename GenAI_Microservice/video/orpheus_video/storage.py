from __future__ import annotations

import hashlib
import io
import json
import os
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import utc_now_iso


class StateVersionConflict(RuntimeError):
    pass


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def atomic_write_bytes(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(value)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, value: Any) -> None:
    atomic_write_bytes(path, canonical_json(value))


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} does not contain a JSON object")
    return value


@dataclass(frozen=True)
class JobPaths:
    volume_root: Path
    created_date: str
    job_id: str

    @property
    def root(self) -> Path:
        return (
            self.volume_root
            / "video_jobs"
            / f"created_date={self.created_date}"
            / f"job_id={self.job_id}"
        )

    @property
    def request(self) -> Path:
        return self.root / "request.json"

    @property
    def source(self) -> Path:
        return self.root / "source.json"

    @property
    def state(self) -> Path:
        return self.root / "state.json"

    def state_version(self, version: int) -> Path:
        return self.root / "state" / f"v{version:020d}.json"

    @property
    def normalized_plan(self) -> Path:
        return self.root / "normalized-plan.json"

    @property
    def manifest(self) -> Path:
        return self.root / "manifest.json"

    def asset_version(
        self,
        scene_id: str,
        asset_id: str,
        version: int,
        suffix: str,
    ) -> Path:
        return (
            self.root
            / "scenes"
            / scene_id
            / "assets"
            / asset_id
            / f"v{version}"
            / f"asset{suffix}"
        )

    def video_attempt(self, scene_id: str, attempt: int) -> Path:
        return (
            self.root
            / "scenes"
            / scene_id
            / "video-attempts"
            / f"attempt-{attempt}"
        )

    def final_video(self) -> Path:
        return self.root / "final" / "project.mp4"


class WorkflowStore:
    """Durable Unity Catalog Volume layout with a local filesystem stand-in."""

    def __init__(self, volume_root: Path):
        self.volume_root = volume_root

    @property
    def jobs_index(self) -> Path:
        return self.volume_root / "_video_jobs"

    @property
    def idempotency_index(self) -> Path:
        return self.volume_root / "_video_idempotency"

    @property
    def project_index(self) -> Path:
        return self.volume_root / "_video_projects"

    def initialize(self) -> None:
        for path in (
            self.jobs_index,
            self.idempotency_index,
            self.project_index,
            self.volume_root / "video_jobs",
        ):
            path.mkdir(parents=True, exist_ok=True)

    def create_directory(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def exists(self, path: Path) -> bool:
        return path.is_file()

    def write_bytes(self, path: Path, value: bytes) -> None:
        atomic_write_bytes(path, value)

    def read_bytes(self, path: Path) -> bytes:
        return path.read_bytes()

    def write_json(self, path: Path, value: Any) -> None:
        self.write_bytes(path, canonical_json(value))

    def read_json(self, path: Path) -> dict[str, Any]:
        value = json.loads(self.read_bytes(path).decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"{path} does not contain a JSON object")
        return value

    def paths(self, created_date: str, job_id: str) -> JobPaths:
        uuid.UUID(job_id)
        return JobPaths(self.volume_root, created_date, job_id)

    def register(self, paths: JobPaths) -> None:
        self.write_json(
            self.jobs_index / f"{paths.job_id}.json",
            {
                "job_id": paths.job_id,
                "created_date": paths.created_date,
                "registered_at": utc_now_iso(),
            },
        )

    def locate(self, job_id: str) -> JobPaths | None:
        uuid.UUID(job_id)
        locator = self.jobs_index / f"{job_id}.json"
        if not self.exists(locator):
            return None
        record = self.read_json(locator)
        return self.paths(str(record["created_date"]), job_id)

    def list_job_ids(self) -> list[str]:
        values: list[str] = []
        for path in self.jobs_index.glob("*.json"):
            try:
                values.append(str(uuid.UUID(path.stem)))
            except ValueError:
                continue
        return values

    def read_state(self, job_id: str) -> dict[str, Any]:
        paths = self.locate(job_id)
        if paths is None or not self.exists(paths.state):
            raise FileNotFoundError(job_id)
        state = self.read_json(paths.state)
        while True:
            next_version = int(state["state_version"]) + 1
            next_path = paths.state_version(next_version)
            if not self.exists(next_path):
                return state
            state = self.read_json(next_path)

    def write_state(self, paths: JobPaths, state: dict[str, Any]) -> None:
        version_path = paths.state_version(int(state["state_version"]))
        version_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(
                version_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError as error:
            raise StateVersionConflict(
                f"State version {state['state_version']} already exists"
            ) from error
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(canonical_json(state))
            handle.flush()
            os.fsync(handle.fileno())
        self.write_json(paths.state, state)

    def idempotency_path(self, key: str) -> Path:
        return self.idempotency_index / f"{sha256_bytes(key.encode())}.json"

    def find_idempotency(self, key: str) -> dict[str, Any] | None:
        path = self.idempotency_path(key)
        return self.read_json(path) if self.exists(path) else None

    def save_idempotency(
        self,
        key: str,
        *,
        payload_hash: str,
        job_id: str,
    ) -> None:
        self.write_json(
            self.idempotency_path(key),
            {
                "payload_hash": payload_hash,
                "job_id": job_id,
                "created_at": utc_now_iso(),
                "status": "completed",
            },
        )

    def reserve_idempotency(
        self,
        key: str,
        *,
        payload_hash: str,
        job_id: str,
    ) -> tuple[bool, dict[str, Any]]:
        path = self.idempotency_path(key)
        value = {
            "payload_hash": payload_hash,
            "job_id": job_id,
            "created_at": utc_now_iso(),
            "status": "reserved",
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = canonical_json(value)
        try:
            descriptor = os.open(
                path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
            )
        except FileExistsError:
            for _ in range(50):
                try:
                    return False, self.read_json(path)
                except (FileNotFoundError, json.JSONDecodeError):
                    time.sleep(0.02)
            raise RuntimeError(
                "Idempotency reservation is incomplete"
            ) from None
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        return True, value

    def release_idempotency(self, key: str, job_id: str) -> None:
        path = self.idempotency_path(key)
        if not path.exists():
            return
        current = self.read_json(path)
        if current.get("job_id") == job_id:
            path.unlink()

    def project_record(self, project_id: str) -> Path:
        digest = sha256_bytes(project_id.encode())
        return self.project_index / f"{digest}.json"

    def project_lock(self, project_id: str) -> Path:
        return self.project_record(project_id).with_suffix(".lock")

    def _acquire_project_lock(self, project_id: str, job_id: str) -> None:
        path = self.project_lock(project_id)
        value = canonical_json(
            {
                "project_id": project_id,
                "job_id": job_id,
                "created_at": utc_now_iso(),
            }
        )
        for _ in range(300):
            try:
                descriptor = os.open(
                    path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
                )
            except FileExistsError:
                try:
                    record = self.read_json(path)
                    created_at = datetime.fromisoformat(record["created_at"])
                    if (datetime.now(UTC) - created_at).total_seconds() > 30:
                        path.unlink(missing_ok=True)
                        continue
                except (FileNotFoundError, KeyError, ValueError):
                    pass
                time.sleep(0.02)
                continue
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(value)
                handle.flush()
                os.fsync(handle.fileno())
            return
        raise RuntimeError(f"Timed out reserving project revision: {project_id}")

    def _release_project_lock(self, project_id: str, job_id: str) -> None:
        path = self.project_lock(project_id)
        if not path.exists():
            return
        current = self.read_json(path)
        if current.get("job_id") == job_id:
            path.unlink()

    def reserve_revision(
        self,
        project_id: str,
        source_hash: str,
        job_id: str,
    ) -> tuple[int, str | None]:
        self._acquire_project_lock(project_id, job_id)
        try:
            path = self.project_record(project_id)
            record = (
                self.read_json(path)
                if self.exists(path)
                else {"project_id": project_id, "revisions": []}
            )
            revisions = list(record.get("revisions") or [])
            for revision in revisions:
                if revision.get("source_hash") == source_hash:
                    return int(revision["revision"]), str(revision["job_id"])
            number = (
                max(
                    (int(item["revision"]) for item in revisions),
                    default=0,
                )
                + 1
            )
            revisions.append(
                {
                    "revision": number,
                    "source_hash": source_hash,
                    "job_id": job_id,
                    "created_at": utc_now_iso(),
                }
            )
            record["revisions"] = revisions
            self.write_json(path, record)
            return number, None
        finally:
            self._release_project_lock(project_id, job_id)

    def save_asset(self, path: Path, value: bytes) -> dict[str, Any]:
        self.write_bytes(path, value)
        return {
            "sha256": sha256_bytes(value),
            "bytes": len(value),
            "storage_path": path.as_posix(),
        }

    def resolve_asset(self, job_id: str, storage_path: str) -> Path:
        paths = self.locate(job_id)
        if paths is None:
            raise FileNotFoundError(job_id)
        candidate = Path(storage_path).resolve()
        job_root = paths.root.resolve()
        if candidate != job_root and job_root not in candidate.parents:
            raise ValueError("Asset path is outside the job root")
        if not candidate.is_file():
            raise FileNotFoundError(storage_path)
        return candidate

    def load_asset(self, job_id: str, storage_path: str) -> bytes:
        path = self.resolve_asset(job_id, storage_path)
        return self.read_bytes(path)


class DatabricksWorkflowStore(WorkflowStore):
    """Files API implementation used by the Databricks App control plane."""

    def __init__(self, volume_root: Path, workspace: Any | None = None):
        super().__init__(volume_root)
        if workspace is None:
            from databricks.sdk import WorkspaceClient

            workspace = WorkspaceClient()
        self.workspace = workspace
        self.files = workspace.files

    @staticmethod
    def _not_found(error: Exception) -> bool:
        from databricks.sdk.errors import NotFound, ResourceDoesNotExist

        return isinstance(error, (NotFound, ResourceDoesNotExist))

    @staticmethod
    def _already_exists(error: Exception) -> bool:
        from databricks.sdk.errors import AlreadyExists, ResourceAlreadyExists

        return isinstance(error, (AlreadyExists, ResourceAlreadyExists))

    def initialize(self) -> None:
        for path in (
            self.jobs_index,
            self.idempotency_index,
            self.project_index,
            self.volume_root / "video_jobs",
        ):
            self.files.create_directory(path.as_posix())

    def create_directory(self, path: Path) -> None:
        self.files.create_directory(path.as_posix())

    def exists(self, path: Path) -> bool:
        try:
            self.files.get_metadata(path.as_posix())
            return True
        except Exception as error:
            if self._not_found(error):
                return False
            raise

    def write_bytes(self, path: Path, value: bytes) -> None:
        self.files.create_directory(path.parent.as_posix())
        self.files.upload(
            path.as_posix(),
            io.BytesIO(value),
            overwrite=True,
            use_parallel=False,
        )

    def read_bytes(self, path: Path) -> bytes:
        response = self.files.download(path.as_posix())
        if response.contents is None:
            raise OSError(f"Files API returned no content for {path}")
        try:
            return response.contents.read()
        finally:
            response.contents.close()

    def list_job_ids(self) -> list[str]:
        values: list[str] = []
        for entry in self.files.list_directory_contents(
            self.jobs_index.as_posix()
        ):
            name = str(entry.name or "")
            if not name.endswith(".json"):
                continue
            try:
                values.append(str(uuid.UUID(name.removesuffix(".json"))))
            except ValueError:
                continue
        return values

    def reserve_idempotency(
        self,
        key: str,
        *,
        payload_hash: str,
        job_id: str,
    ) -> tuple[bool, dict[str, Any]]:
        path = self.idempotency_path(key)
        value = {
            "payload_hash": payload_hash,
            "job_id": job_id,
            "created_at": utc_now_iso(),
            "status": "reserved",
        }
        self.files.create_directory(path.parent.as_posix())
        try:
            self.files.upload(
                path.as_posix(),
                io.BytesIO(canonical_json(value)),
                overwrite=False,
                use_parallel=False,
            )
        except Exception as error:
            if self._already_exists(error):
                for _ in range(50):
                    try:
                        return False, self.read_json(path)
                    except Exception as read_error:
                        if not self._not_found(read_error):
                            raise
                        time.sleep(0.02)
                raise RuntimeError(
                    "Idempotency reservation is incomplete"
                ) from error
            raise
        return True, value

    def release_idempotency(self, key: str, job_id: str) -> None:
        path = self.idempotency_path(key)
        try:
            current = self.read_json(path)
        except Exception as error:
            if self._not_found(error):
                return
            raise
        if current.get("job_id") == job_id:
            self.files.delete(path.as_posix())

    def _acquire_project_lock(self, project_id: str, job_id: str) -> None:
        path = self.project_lock(project_id)
        value = {
            "project_id": project_id,
            "job_id": job_id,
            "created_at": utc_now_iso(),
        }
        self.files.create_directory(path.parent.as_posix())
        for _ in range(300):
            try:
                self.files.upload(
                    path.as_posix(),
                    io.BytesIO(canonical_json(value)),
                    overwrite=False,
                    use_parallel=False,
                )
                return
            except Exception as error:
                if not self._already_exists(error):
                    raise
                try:
                    record = self.read_json(path)
                    created_at = datetime.fromisoformat(record["created_at"])
                    if (datetime.now(UTC) - created_at).total_seconds() > 30:
                        self.files.delete(path.as_posix())
                        continue
                except Exception as read_error:
                    if not self._not_found(read_error):
                        raise
                time.sleep(0.02)
        raise RuntimeError(f"Timed out reserving project revision: {project_id}")

    def _release_project_lock(self, project_id: str, job_id: str) -> None:
        path = self.project_lock(project_id)
        try:
            current = self.read_json(path)
        except Exception as error:
            if self._not_found(error):
                return
            raise
        if current.get("job_id") == job_id:
            self.files.delete(path.as_posix())

    def resolve_asset(self, job_id: str, storage_path: str) -> Path:
        paths = self.locate(job_id)
        if paths is None:
            raise FileNotFoundError(job_id)
        candidate = Path(storage_path)
        job_prefix = paths.root.as_posix().rstrip("/") + "/"
        if not candidate.as_posix().startswith(job_prefix):
            raise ValueError("Asset path is outside the job root")
        if not self.exists(candidate):
            raise FileNotFoundError(storage_path)
        return candidate

    def load_asset(self, job_id: str, storage_path: str) -> bytes:
        return self.read_bytes(self.resolve_asset(job_id, storage_path))

    def write_state(self, paths: JobPaths, state: dict[str, Any]) -> None:
        version_path = paths.state_version(int(state["state_version"]))
        self.files.create_directory(version_path.parent.as_posix())
        try:
            self.files.upload(
                version_path.as_posix(),
                io.BytesIO(canonical_json(state)),
                overwrite=False,
                use_parallel=False,
            )
        except Exception as error:
            if self._already_exists(error):
                raise StateVersionConflict(
                    f"State version {state['state_version']} already exists"
                ) from error
            raise
        self.write_json(paths.state, state)
