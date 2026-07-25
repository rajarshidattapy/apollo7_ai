from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlparse

import httpx
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    Request,
    UploadFile,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .config import Settings
from .models import (
    CriticJobMetadata,
    ErrorBody,
    ErrorEnvelope,
    JobAccepted,
    JobProgress,
    JobRecord,
    JobResponse,
    JobStatus,
    ReadinessResponse,
    UrlJobRequest,
    utc_now_iso,
)
from .runtime import TribeRuntime
from .service import CriticEngine, CriticService
from .store import JobNotFoundError, JobStore

LOGGER = logging.getLogger(__name__)
ALLOWED_VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")


class ApiError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int,
        retryable: bool = False,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        self.details = details or {}


def create_app(
    *,
    settings: Settings | None = None,
    engine: CriticEngine | None = None,
) -> FastAPI:
    runtime = settings or Settings.from_env()
    runtime.data_dir.mkdir(parents=True, exist_ok=True)
    runtime.cache_dir.mkdir(parents=True, exist_ok=True)
    store = JobStore(runtime.jobs_dir)
    service = CriticService(
        settings=runtime,
        store=store,
        engine=engine or TribeRuntime(runtime),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await service.start()
        try:
            yield
        finally:
            await service.close()

    application = FastAPI(
        title="Orpheus TRIBE Neural Critic",
        version="0.1.0",
        description=(
            "Asynchronous TRIBE v2 predicted-fMRI engagement analysis for "
            "generator revision loops."
        ),
        lifespan=lifespan,
    )
    application.state.settings = runtime
    application.state.store = store
    application.state.service = service

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next: Any):
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    @application.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
        return _error_response(
            request,
            code=exc.code,
            message=str(exc),
            status_code=exc.status_code,
            retryable=exc.retryable,
            details=exc.details,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return _error_response(
            request,
            code="request_validation_failed",
            message="The request did not match the API schema.",
            status_code=422,
            details={"errors": exc.errors()},
        )

    @application.exception_handler(JobNotFoundError)
    async def not_found_handler(
        request: Request, _: JobNotFoundError
    ) -> JSONResponse:
        return _error_response(
            request,
            code="job_not_found",
            message="The requested critic job does not exist.",
            status_code=404,
        )

    async def require_api_key(
        x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    ) -> None:
        if not x_api_key or not hmac.compare_digest(x_api_key, runtime.api_key):
            raise ApiError(
                "invalid_api_key",
                "A valid X-API-Key header is required.",
                status_code=401,
            )

    @application.get("/health/live")
    async def live() -> dict[str, str]:
        return {"status": "alive"}

    @application.get(
        "/health/ready",
        response_model=ReadinessResponse,
        responses={503: {"model": ReadinessResponse}},
    )
    async def ready() -> JSONResponse:
        readiness = service.readiness()
        return JSONResponse(
            status_code=200 if readiness.status == "ready" else 503,
            content=readiness.model_dump(mode="json"),
        )

    @application.post(
        "/v1/critic/jobs",
        response_model=JobAccepted,
        status_code=status.HTTP_202_ACCEPTED,
        dependencies=[Depends(require_api_key)],
    )
    async def create_upload_job(
        video: Annotated[UploadFile, File(description="Video up to 60 seconds")],
        metadata_json: Annotated[str, Form()] = "{}",
    ) -> JobAccepted:
        metadata = _parse_metadata(metadata_json)
        filename = _safe_video_filename(video.filename or "video.mp4")
        staged_path, size, digest = await _stage_upload(
            video, runtime=runtime
        )
        return await _create_job(
            service=service,
            store=store,
            runtime=runtime,
            staged_path=staged_path,
            filename=filename,
            content_type=video.content_type,
            size=size,
            digest=digest,
            metadata=metadata,
        )

    @application.post(
        "/v1/critic/jobs/from-url",
        response_model=JobAccepted,
        status_code=status.HTTP_202_ACCEPTED,
        dependencies=[Depends(require_api_key)],
    )
    async def create_url_job(payload: UrlJobRequest) -> JobAccepted:
        filename = _safe_video_filename(
            Path(urlparse(payload.video_url).path).name or "video.mp4"
        )
        staged_path, size, digest, content_type = await _stage_url(
            payload.video_url, runtime=runtime
        )
        return await _create_job(
            service=service,
            store=store,
            runtime=runtime,
            staged_path=staged_path,
            filename=filename,
            content_type=content_type,
            size=size,
            digest=digest,
            metadata=payload.metadata,
        )

    @application.get(
        "/v1/critic/jobs/{job_id}",
        response_model=JobResponse,
        dependencies=[Depends(require_api_key)],
        name="get_job",
    )
    async def get_job(job_id: str) -> JobRecord:
        return store.get(job_id)

    @application.get(
        "/v1/critic/jobs/{job_id}/result",
        dependencies=[Depends(require_api_key)],
        name="get_result",
    )
    async def get_result(job_id: str) -> JSONResponse:
        record = store.get(job_id)
        if record.status == JobStatus.FAILED:
            raise ApiError(
                record.error.code if record.error else "job_failed",
                record.error.message if record.error else "Critic job failed.",
                status_code=422,
                retryable=record.error.retryable if record.error else False,
            )
        if record.status != JobStatus.SUCCEEDED or record.result is None:
            return JSONResponse(
                status_code=202,
                content={
                    "job_id": record.job_id,
                    "status": record.status,
                    "progress": record.progress.model_dump(mode="json"),
                },
            )
        return JSONResponse(
            status_code=200,
            content=record.result.model_dump(mode="json"),
        )

    return application


async def _create_job(
    *,
    service: CriticService,
    store: JobStore,
    runtime: Settings,
    staged_path: Path,
    filename: str,
    content_type: str | None,
    size: int,
    digest: str,
    metadata: CriticJobMetadata,
) -> JobAccepted:
    job_id = uuid.uuid4().hex
    destination = store.job_dir(job_id) / "input" / filename
    now = utc_now_iso()
    record = JobRecord(
        job_id=job_id,
        status=JobStatus.QUEUED,
        created_at=now,
        updated_at=now,
        input_path=str(destination),
        original_filename=filename,
        content_type=content_type,
        source_sha256=digest,
        source_bytes=size,
        metadata=metadata,
        progress=JobProgress(stage="queued"),
    )
    try:
        store.create(record)
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(staged_path, destination)
    except Exception:
        staged_path.unlink(missing_ok=True)
        raise
    await service.enqueue(job_id)
    return JobAccepted(
        job_id=job_id,
        status=JobStatus.QUEUED,
        status_url=f"/v1/critic/jobs/{job_id}",
        result_url=f"/v1/critic/jobs/{job_id}/result",
    )


async def _stage_upload(
    upload: UploadFile, *, runtime: Settings
) -> tuple[Path, int, str]:
    staging = runtime.data_dir / "staging"
    staging.mkdir(parents=True, exist_ok=True)
    path = staging / f"{uuid.uuid4().hex}.upload"
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("wb") as output:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > runtime.max_upload_bytes:
                    raise ApiError(
                        "upload_too_large",
                        (
                            f"Video exceeds the {runtime.max_upload_bytes} byte "
                            "upload limit."
                        ),
                        status_code=413,
                    )
                digest.update(chunk)
                output.write(chunk)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()
    if not size:
        path.unlink(missing_ok=True)
        raise ApiError("empty_upload", "Uploaded video is empty.", status_code=400)
    return path, size, digest.hexdigest()


async def _stage_url(
    url: str, *, runtime: Settings
) -> tuple[Path, int, str, str | None]:
    staging = runtime.data_dir / "staging"
    staging.mkdir(parents=True, exist_ok=True)
    path = staging / f"{uuid.uuid4().hex}.download"
    digest = hashlib.sha256()
    size = 0
    content_type: str | None = None
    try:
        timeout = httpx.Timeout(connect=15, read=120, write=30, pool=15)
        async with (
            httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client,
            client.stream("GET", url) as response,
        ):
            response.raise_for_status()
            content_type = response.headers.get("content-type")
            declared = int(response.headers.get("content-length") or 0)
            if declared > runtime.max_upload_bytes:
                raise ApiError(
                    "download_too_large",
                    "Remote video exceeds the configured upload limit.",
                    status_code=413,
                )
            with path.open("wb") as output:
                async for chunk in response.aiter_bytes(1024 * 1024):
                    size += len(chunk)
                    if size > runtime.max_upload_bytes:
                        raise ApiError(
                            "download_too_large",
                            "Remote video exceeds the configured upload limit.",
                            status_code=413,
                        )
                    digest.update(chunk)
                    output.write(chunk)
    except ApiError:
        path.unlink(missing_ok=True)
        raise
    except httpx.HTTPError as exc:
        path.unlink(missing_ok=True)
        raise ApiError(
            "video_download_failed",
            f"Could not download the remote video: {exc}",
            status_code=422,
            retryable=True,
        ) from exc
    if not size:
        path.unlink(missing_ok=True)
        raise ApiError("empty_download", "Remote video is empty.", status_code=422)
    return path, size, digest.hexdigest(), content_type


def _parse_metadata(value: str) -> CriticJobMetadata:
    try:
        payload = json.loads(value)
        return CriticJobMetadata.model_validate(payload)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise ApiError(
            "invalid_metadata",
            "metadata_json must be a valid CriticJobMetadata JSON object.",
            status_code=422,
            details={"error": str(exc)},
        ) from exc


def _safe_video_filename(value: str) -> str:
    name = SAFE_FILENAME.sub("-", Path(value).name).strip(".-") or "video.mp4"
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED_VIDEO_SUFFIXES:
        name = f"{name}.mp4"
    return name[:200]


def _error_response(
    request: Request,
    *,
    code: str,
    message: str,
    status_code: int,
    retryable: bool = False,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", str(uuid.uuid4()))
    envelope = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            retryable=retryable,
            request_id=request_id,
            details=details or {},
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(mode="json"),
        headers={"X-Request-Id": request_id},
    )
