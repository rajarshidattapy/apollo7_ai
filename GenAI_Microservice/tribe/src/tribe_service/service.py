from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from typing import Protocol

from .config import Settings
from .media import MediaError
from .models import (
    JobError,
    JobProgress,
    JobRecord,
    JobStatus,
    ReadinessResponse,
    utc_now_iso,
)
from .scoring import Calibration, EngagementScorer, RawAnalysis
from .store import JobStore

LOGGER = logging.getLogger(__name__)


class CriticEngine(Protocol):
    gpu_name: str | None

    def initialize(self) -> None: ...

    def analyze(
        self,
        *,
        path: Path,
        original_filename: str,
        source_sha256: str,
        source_bytes: int,
        progress: Callable[[int, int, str], None],
    ) -> RawAnalysis: ...


class CriticService:
    def __init__(
        self,
        *,
        settings: Settings,
        store: JobStore,
        engine: CriticEngine,
    ):
        self.settings = settings
        self.store = store
        self.engine = engine
        self.scorer = EngagementScorer(
            Calibration.load(
                settings.calibration_path,
                default_pass_threshold=settings.pass_threshold,
            )
        )
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.initialization_task: asyncio.Task[None] | None = None
        self.worker_task: asyncio.Task[None] | None = None
        self.initialization_error: str | None = None
        self._queued: set[str] = set()

    async def start(self) -> None:
        self.initialization_task = asyncio.create_task(self._initialize())
        self.worker_task = asyncio.create_task(self._worker())
        for record in self.store.recoverable():
            self.store.update(record.job_id, self._reset_recovered)
            await self.enqueue(record.job_id)

    async def close(self) -> None:
        for task in (self.worker_task, self.initialization_task):
            if task is not None:
                task.cancel()
        for task in (self.worker_task, self.initialization_task):
            if task is not None:
                with suppress(asyncio.CancelledError):
                    await task

    async def enqueue(self, job_id: str) -> None:
        if job_id in self._queued:
            return
        self._queued.add(job_id)
        await self.queue.put(job_id)

    def readiness(self) -> ReadinessResponse:
        if self.initialization_error:
            return ReadinessResponse(
                status="failed",
                model=self.settings.model_name,
                device=self.settings.device,
                detail=self.initialization_error,
            )
        if self.initialization_task is None or not self.initialization_task.done():
            return ReadinessResponse(
                status="initializing",
                model=self.settings.model_name,
                device=self.settings.device,
                detail="TRIBE/V-JEPA weights are loading.",
            )
        return ReadinessResponse(
            status="ready",
            model=self.settings.model_name,
            device=self.settings.device,
            detail=(
                f"GPU: {self.engine.gpu_name}"
                if self.engine.gpu_name
                else "Runtime initialized."
            ),
        )

    async def _initialize(self) -> None:
        try:
            await asyncio.to_thread(self.engine.initialize)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.initialization_error = f"{type(exc).__name__}: {exc}"
            LOGGER.exception("TRIBE initialization failed")

    async def _worker(self) -> None:
        while True:
            job_id = await self.queue.get()
            self._queued.discard(job_id)
            try:
                await self._run_job(job_id)
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Unhandled critic job failure for %s", job_id)
            finally:
                self.queue.task_done()

    async def _run_job(self, job_id: str) -> None:
        record = self.store.update(job_id, self._mark_initializing)
        try:
            if self.initialization_task is None:
                raise RuntimeError("Model initialization was not started")
            await self.initialization_task
            if self.initialization_error:
                raise RuntimeError(self.initialization_error)
            record = self.store.update(job_id, self._mark_running)

            def progress(completed: int, total: int, stage: str) -> None:
                def apply(current: JobRecord) -> None:
                    current.progress = JobProgress(
                        stage=stage,
                        completed_windows=completed,
                        total_windows=total,
                        percent=round(5 + (completed / max(total, 1)) * 90, 2),
                    )

                self.store.update(job_id, apply)

            analysis = await asyncio.to_thread(
                self.engine.analyze,
                path=Path(record.input_path),
                original_filename=record.original_filename,
                source_sha256=record.source_sha256,
                source_bytes=record.source_bytes,
                progress=progress,
            )
            result = self.scorer.score(
                job_id=job_id,
                model_name=self.settings.model_name,
                metadata=record.metadata,
                analysis=analysis,
            )

            def succeeded(current: JobRecord) -> None:
                current.status = JobStatus.SUCCEEDED
                current.completed_at = utc_now_iso()
                current.result = result
                current.error = None
                current.progress = JobProgress(
                    stage="completed",
                    completed_windows=len(analysis.windows),
                    total_windows=len(analysis.windows),
                    percent=100,
                )

            self.store.update(job_id, succeeded)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            code = exc.code if isinstance(exc, MediaError) else "inference_failed"
            retryable = not isinstance(exc, MediaError)
            message = str(exc)
            LOGGER.exception("Critic inference failed for %s", job_id)

            def failed(current: JobRecord) -> None:
                current.status = JobStatus.FAILED
                current.completed_at = utc_now_iso()
                current.error = JobError(
                    code=code,
                    message=message,
                    retryable=retryable,
                )
                current.progress.stage = "failed"

            self.store.update(job_id, failed)

    @staticmethod
    def _reset_recovered(record: JobRecord) -> None:
        record.status = JobStatus.QUEUED
        record.started_at = None
        record.completed_at = None
        record.error = None
        record.progress = JobProgress(stage="recovered")

    @staticmethod
    def _mark_initializing(record: JobRecord) -> None:
        record.status = JobStatus.INITIALIZING
        record.progress.stage = "waiting_for_model"

    @staticmethod
    def _mark_running(record: JobRecord) -> None:
        record.status = JobStatus.RUNNING
        record.started_at = utc_now_iso()
        record.progress.stage = "validating_video"
        record.progress.percent = 2
