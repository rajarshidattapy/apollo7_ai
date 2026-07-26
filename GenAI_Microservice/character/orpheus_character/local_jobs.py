from __future__ import annotations

import argparse
import asyncio
import itertools
import logging
import threading
import time
from collections.abc import Callable
from typing import Any

from .config import Settings
from .databricks_jobs import RunSnapshot
from .storage import JobPaths, read_json
from .worker import CharacterWorker

LOGGER = logging.getLogger("orpheus_character.local_jobs")


class LocalTelemetrySink:
    """The worker already persists local events and state in its request files."""

    def upsert_event(self, event: dict[str, Any]) -> None:
        return None

    def upsert_job(self, job: dict[str, Any]) -> None:
        return None


WorkerFactory = Callable[..., CharacterWorker]


class LocalJobClient:
    """Run the production worker in background threads for local API testing."""

    def __init__(
        self,
        settings: Settings,
        *,
        worker_factory: WorkerFactory = CharacterWorker,
    ):
        self.settings = settings
        self.worker_factory = worker_factory
        self._lock = threading.Lock()
        self._run_ids = itertools.count(max(1, int(time.time() * 1000)))
        self._runs: dict[int, RunSnapshot] = {}
        self._idempotency_tokens: dict[str, int] = {}

    def _set_run(
        self,
        run_id: int,
        life_cycle_state: str,
        result_state: str = "",
        state_message: str = "",
    ) -> None:
        with self._lock:
            self._runs[run_id] = RunSnapshot(
                run_id=run_id,
                life_cycle_state=life_cycle_state,
                result_state=result_state,
                state_message=state_message[:500],
            )

    def submit(
        self,
        job_id: int | None,
        parameters: dict[str, str],
        *,
        idempotency_token: str,
    ) -> int:
        del job_id
        with self._lock:
            existing = self._idempotency_tokens.get(idempotency_token)
            if existing is not None:
                return existing
            run_id = next(self._run_ids)
            self._idempotency_tokens[idempotency_token] = run_id
            self._runs[run_id] = RunSnapshot(run_id, "QUEUED", "", "")

        thread = threading.Thread(
            target=self._run,
            args=(run_id, dict(parameters)),
            name=f"character-local-{run_id}",
            daemon=True,
        )
        thread.start()
        return run_id

    def _run(self, run_id: int, parameters: dict[str, str]) -> None:
        args = argparse.Namespace(
            job_id=parameters["job_id"],
            run_id=run_id,
            created_date=parameters["created_date"],
            volume_root=parameters["volume_root"],
            jobs_table=parameters["jobs_table"],
            events_table=parameters["events_table"],
            model=parameters["model"],
            prompt_version=parameters["prompt_version"],
            secret_scope=self.settings.secret_scope,
            secret_key=self.settings.secret_key,
            # Local mode uses OPENAI_API_KEY directly — no Databricks App proxy.
            openai_proxy_url="",
            openai_proxy_app_name="",
            proxy_token_key="worker_proxy_token",
            attempts=self.settings.openai_attempts,
            concurrency=self.settings.openai_concurrency,
        )
        try:
            request_path = JobPaths(
                self.settings.volume_root,
                parameters["created_date"],
                parameters["job_id"],
            ).request
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                try:
                    request = read_json(request_path)
                except (FileNotFoundError, ValueError):
                    time.sleep(0.01)
                    continue
                if request.get("run_id") == run_id:
                    break
                time.sleep(0.01)
            else:
                raise RuntimeError("Local job submission state was not persisted")

            self._set_run(run_id, "RUNNING")
            worker = self.worker_factory(args, sink=LocalTelemetrySink())
            asyncio.run(worker.run())
        except Exception as error:
            LOGGER.exception("Local character run %s failed", run_id)
            self._set_run(
                run_id,
                "TERMINATED",
                "FAILED",
                f"{type(error).__name__}: {error}",
            )
        else:
            self._set_run(run_id, "TERMINATED", "SUCCESS")

    def get_run(self, run_id: int) -> RunSnapshot:
        with self._lock:
            snapshot = self._runs.get(run_id)
        if snapshot is None:
            raise KeyError(f"Unknown local run {run_id}")
        return snapshot
