from __future__ import annotations

import json
import os
import re
import threading
from collections.abc import Callable
from pathlib import Path

from .models import JobRecord, JobStatus, utc_now_iso

JOB_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")


class JobNotFoundError(KeyError):
    pass


class JobStore:
    def __init__(self, jobs_dir: Path):
        self.jobs_dir = jobs_dir
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def job_dir(self, job_id: str) -> Path:
        if not JOB_ID_PATTERN.fullmatch(job_id):
            raise JobNotFoundError(job_id)
        return self.jobs_dir / job_id

    def metadata_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "job.json"

    def create(self, record: JobRecord) -> JobRecord:
        with self._lock:
            directory = self.job_dir(record.job_id)
            directory.mkdir(parents=True, exist_ok=False)
            self._write(record)
            return record

    def get(self, job_id: str) -> JobRecord:
        with self._lock:
            path = self.metadata_path(job_id)
            if not path.is_file():
                raise JobNotFoundError(job_id)
            return JobRecord.model_validate_json(path.read_text(encoding="utf-8"))

    def update(
        self, job_id: str, mutator: Callable[[JobRecord], None]
    ) -> JobRecord:
        with self._lock:
            record = self.get(job_id)
            mutator(record)
            record.updated_at = utc_now_iso()
            self._write(record)
            return record

    def recoverable(self) -> list[JobRecord]:
        records: list[JobRecord] = []
        with self._lock:
            for path in sorted(self.jobs_dir.glob("*/job.json")):
                try:
                    record = JobRecord.model_validate_json(
                        path.read_text(encoding="utf-8")
                    )
                except Exception:
                    continue
                if record.status in {
                    JobStatus.QUEUED,
                    JobStatus.INITIALIZING,
                    JobStatus.RUNNING,
                }:
                    records.append(record)
        return records

    def _write(self, record: JobRecord) -> None:
        path = self.metadata_path(record.job_id)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(record.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        os.replace(temporary, path)
