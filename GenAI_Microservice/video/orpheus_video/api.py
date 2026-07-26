from __future__ import annotations

import asyncio
import base64
import hmac
import logging
import os
import tempfile
import uuid
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Any

from fastapi import (
    FastAPI,
    File,
    Form,
    Header,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .adapters import (
    CharacterServiceClient,
    DatabricksAppAuthenticator,
    StaticCharacterGateway,
)
from .config import Settings
from .jobs import DatabricksJobRunner, RecordingJobRunner
from .media import MediaValidationError, sanitize_reference_image, validate_audio
from .models import (
    ApproveSceneRequest,
    CreateVideoJobRequest,
    ErrorBody,
    ErrorEnvelope,
    JobAccepted,
    JobStatusResponse,
    MutationAccepted,
    RetryVideoRequest,
)
from .providers import (
    GeminiVeoProvider,
    OpenAIProvider,
    OpenAISoraProvider,
    ProviderServiceError,
)
from .storage import DatabricksWorkflowStore, WorkflowStore
from .telemetry import DatabricksSqlStateObserver
from .workflow import VideoWorkflowService, WorkflowError

LOGGER = logging.getLogger(__name__)


class NormalizeProxyRequest(BaseModel):
    prompt: str


class CriticProxyRequest(BaseModel):
    bundle: dict[str, Any]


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


def create_app(
    *,
    settings: Settings | None = None,
    workflow: VideoWorkflowService | None = None,
) -> FastAPI:
    runtime = settings or Settings.from_env()
    if workflow is None:
        store = (
            DatabricksWorkflowStore(runtime.volume_root)
            if (
                not runtime.local_execution
                and runtime.volume_root.as_posix().startswith("/Volumes/")
            )
            else WorkflowStore(runtime.volume_root)
        )
        if runtime.local_execution and not runtime.character_service_url:
            characters = StaticCharacterGateway()
        else:
            authenticator = (
                DatabricksAppAuthenticator(runtime.character_service_app_name)
                if runtime.character_service_app_name
                else None
            )
            characters = CharacterServiceClient(
                runtime.character_service_url,
                authenticator=authenticator,
            )
        if runtime.local_execution:
            jobs = RecordingJobRunner()
            state_observer = None
        else:
            runtime.require_app_runtime()
            jobs = DatabricksJobRunner(
                {
                    "preprocess": int(runtime.preprocessing_job_id or 0),
                    "scene_video": int(runtime.scene_video_job_id or 0),
                    "assemble": int(runtime.assembly_job_id or 0),
                }
            )
            state_observer = (
                DatabricksSqlStateObserver(
                    warehouse_id=runtime.warehouse_id,
                    jobs_table=runtime.jobs_table,
                )
                if runtime.warehouse_id and runtime.jobs_table
                else None
            )
        workflow = VideoWorkflowService(
            store=store,
            characters=characters,
            jobs=jobs,
            prompt_version=runtime.prompt_version,
            model_versions={
                "planner": runtime.openai_model,
                "image": runtime.openai_image_model,
                "transcription": runtime.transcription_model,
                "video": runtime.video_model,
            },
            video_durations=runtime.video_durations,
            state_observer=state_observer,
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if not runtime.local_execution:
            runtime.require_app_runtime()
        dispatcher = None
        if not runtime.local_execution:

            async def dispatch_pending() -> None:
                while True:
                    try:
                        await asyncio.to_thread(
                            workflow.recover_all_pending_submissions
                        )
                    except Exception:
                        LOGGER.exception(
                            "Pending Lakeflow submission dispatch failed"
                        )
                    await asyncio.sleep(15)

            dispatcher = asyncio.create_task(dispatch_pending())
        try:
            yield
        finally:
            if dispatcher is not None:
                dispatcher.cancel()
                with suppress(asyncio.CancelledError):
                    await dispatcher

    application = FastAPI(
        title="Orpheus Scene and Video Generation Service",
        version="0.1.0",
        description=(
            "Versioned scene-image approval and critic-gated video generation."
        ),
        responses={
            400: {"model": ErrorEnvelope, "description": "Bad Request"},
            401: {"model": ErrorEnvelope, "description": "Unauthenticated"},
            403: {"model": ErrorEnvelope, "description": "Forbidden"},
            404: {"model": ErrorEnvelope, "description": "Not Found"},
            409: {"model": ErrorEnvelope, "description": "Conflict"},
            416: {
                "model": ErrorEnvelope,
                "description": "Range Not Satisfiable",
            },
            422: {
                "model": ErrorEnvelope,
                "description": "Request Validation Failed",
            },
            500: {
                "model": ErrorEnvelope,
                "description": "Internal Service Error",
            },
            503: {
                "model": ErrorEnvelope,
                "description": "Temporarily Unavailable",
            },
        },
        lifespan=lifespan,
    )
    application.state.workflow = workflow
    application.state.settings = runtime
    application.state.provider = None
    application.state.video_provider = None

    def require_worker(worker_token: str | None) -> None:
        expected = os.getenv("WORKER_PROXY_TOKEN", "").strip()
        if (
            not expected
            or not worker_token
            or not hmac.compare_digest(expected, worker_token)
        ):
            raise WorkflowError(
                "provider_proxy_access_denied",
                "Provider proxy access denied.",
                status_code=403,
            )

    def openai_provider() -> OpenAIProvider:
        if application.state.provider is None:
            key = os.getenv("OPENAI_API_KEY", "").strip()
            if not key:
                raise WorkflowError(
                    "openai_secret_unavailable",
                    "OpenAI secret is unavailable.",
                    status_code=503,
                    retryable=True,
                )
            application.state.provider = OpenAIProvider(
                api_key=key,
                planner_model=runtime.openai_model,
                image_model=runtime.openai_image_model,
                transcription_model=runtime.transcription_model,
            )
        return application.state.provider

    def video_provider() -> GeminiVeoProvider | OpenAISoraProvider:
        if application.state.video_provider is None:
            if runtime.video_generation_provider == "sora":
                key = os.getenv("OPENAI_API_KEY", "").strip()
                if not key:
                    raise WorkflowError(
                        "openai_secret_unavailable",
                        "OpenAI secret is unavailable.",
                        status_code=503,
                        retryable=True,
                    )
                application.state.video_provider = OpenAISoraProvider(
                    api_key=key,
                    model=runtime.openai_video_model,
                    size=runtime.openai_video_size,
                    poll_seconds=runtime.video_poll_seconds,
                    timeout_seconds=runtime.video_timeout_seconds,
                    use_input_reference=(
                        runtime.openai_video_use_input_reference
                    ),
                )
            elif runtime.video_generation_provider == "gemini":
                key = os.getenv("GEMINI_API_KEY", "").strip()
                if not key:
                    raise WorkflowError(
                        "gemini_secret_unavailable",
                        "Gemini secret is unavailable.",
                        status_code=503,
                        retryable=True,
                    )
                application.state.video_provider = GeminiVeoProvider(
                    api_key=key,
                    model=runtime.gemini_video_model,
                    poll_seconds=runtime.video_poll_seconds,
                )
            else:
                raise WorkflowError(
                    "video_provider_invalid",
                    "VIDEO_GENERATION_PROVIDER must be sora or gemini.",
                    status_code=503,
                )
        return application.state.video_provider

    @application.middleware("http")
    async def request_identity(request: Request, call_next):
        request.state.request_id = request.headers.get(
            "X-Request-Id", str(uuid.uuid4())
        )
        response = await call_next(request)
        response.headers["X-Request-Id"] = request.state.request_id
        return response

    @application.exception_handler(WorkflowError)
    async def workflow_error(request: Request, error: WorkflowError):
        return _error_response(
            request,
            code=error.code,
            message=error.message,
            status_code=error.status_code,
            retryable=error.retryable,
            details=error.details,
        )

    @application.exception_handler(RequestValidationError)
    async def request_validation_error(
        request: Request, error: RequestValidationError
    ):
        return _error_response(
            request,
            code="request_validation_failed",
            message="The API request is invalid.",
            status_code=422,
            details={"issues": error.errors()},
        )

    @application.exception_handler(Exception)
    async def unhandled_error(request: Request, error: Exception):
        LOGGER.exception("Unhandled video service error", exc_info=error)
        return _error_response(
            request,
            code="internal_service_error",
            message="The video service encountered an internal error.",
            status_code=500,
            retryable=False,
        )

    @application.get("/health", operation_id="health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "orpheus-video",
            "environment": runtime.app_env,
            "execution_backend": (
                "local" if runtime.local_execution else "lakeflow"
            ),
            "models": {
                "planner": runtime.openai_model,
                "image": runtime.openai_image_model,
                "video": runtime.video_model,
                "video_provider": runtime.video_generation_provider,
                "transcription": runtime.transcription_model,
            },
        }

    @application.post(
        "/api/internal/providers/openai/normalize",
        include_in_schema=False,
    )
    async def proxy_normalize(
        body: NormalizeProxyRequest,
        worker_token: Annotated[
            str | None, Header(alias="X-Orpheus-Worker-Token")
        ] = None,
    ) -> dict[str, Any]:
        require_worker(worker_token)
        result = await asyncio.to_thread(openai_provider().normalize, body.prompt)
        return {
            "result": result.value,
            "request_id": result.request_id,
            "usage": result.usage,
            "model": result.model,
        }

    @application.post(
        "/api/internal/providers/openai/critic",
        include_in_schema=False,
    )
    async def proxy_critic(
        body: CriticProxyRequest,
        worker_token: Annotated[
            str | None, Header(alias="X-Orpheus-Worker-Token")
        ] = None,
    ) -> dict[str, Any]:
        require_worker(worker_token)
        result = await asyncio.to_thread(
            openai_provider().critique, body.bundle
        )
        return {
            "result": result.value,
            "request_id": result.request_id,
            "usage": result.usage,
            "model": result.model,
        }

    @application.post(
        "/api/internal/providers/openai/image",
        include_in_schema=False,
    )
    async def proxy_image(
        prompt: Annotated[str, Form()],
        reference: Annotated[list[UploadFile] | None, File()] = None,
        worker_token: Annotated[
            str | None, Header(alias="X-Orpheus-Worker-Token")
        ] = None,
    ) -> dict[str, Any]:
        require_worker(worker_token)
        references: list[bytes] = []
        for upload in reference or []:
            raw = await upload.read(runtime.max_reference_bytes + 1)
            try:
                sanitized, _ = sanitize_reference_image(
                    raw, max_bytes=runtime.max_reference_bytes
                )
            except MediaValidationError as error:
                raise WorkflowError(
                    "provider_proxy_image_invalid",
                    str(error),
                    status_code=422,
                ) from error
            references.append(sanitized)
        if len(references) > 12:
            raise WorkflowError(
                "provider_proxy_too_many_references",
                "At most 12 image references are allowed.",
                status_code=422,
            )
        result = await asyncio.to_thread(
            openai_provider().generate,
            prompt=prompt,
            references=references,
        )
        return {
            "b64_json": base64.b64encode(result.value).decode(),
            "request_id": result.request_id,
            "usage": result.usage,
            "model": result.model,
            "revised_prompt": result.revised_prompt,
        }

    @application.post(
        "/api/internal/providers/openai/transcribe",
        include_in_schema=False,
    )
    async def proxy_transcribe(
        audio: Annotated[UploadFile, File()],
        worker_token: Annotated[
            str | None, Header(alias="X-Orpheus-Worker-Token")
        ] = None,
    ) -> dict[str, str]:
        require_worker(worker_token)
        raw = await audio.read(runtime.max_audio_bytes + 1)
        if not raw or len(raw) > runtime.max_audio_bytes:
            raise WorkflowError(
                "provider_proxy_audio_invalid",
                "Transcription audio is empty or too large.",
                status_code=422,
            )
        with tempfile.NamedTemporaryFile(suffix=".wav") as handle:
            handle.write(raw)
            handle.flush()
            text = await asyncio.to_thread(
                openai_provider().transcribe, handle.name
            )
        return {"text": text}

    @application.post(
        "/api/internal/providers/video",
        include_in_schema=False,
    )
    async def proxy_video(
        prompt: Annotated[str, Form()],
        negative_prompt: Annotated[str, Form()],
        duration_seconds: Annotated[int, Form()],
        seed: Annotated[int, Form()],
        start_image: Annotated[UploadFile, File()],
        end_image: Annotated[UploadFile | None, File()] = None,
        character_reference: Annotated[list[UploadFile] | None, File()] = None,
        worker_token: Annotated[
            str | None, Header(alias="X-Orpheus-Worker-Token")
        ] = None,
    ) -> Response:
        require_worker(worker_token)
        if duration_seconds not in {4, 6, 8, 12, 16, 20}:
            raise WorkflowError(
                "provider_proxy_duration_invalid",
                "Video duration must be 4, 6, 8, 12, 16, or 20 seconds.",
                status_code=422,
            )
        try:
            start, _ = sanitize_reference_image(
                await start_image.read(runtime.max_reference_bytes + 1),
                max_bytes=runtime.max_reference_bytes,
            )
            end = None
            if end_image is not None:
                end, _ = sanitize_reference_image(
                    await end_image.read(runtime.max_reference_bytes + 1),
                    max_bytes=runtime.max_reference_bytes,
                )
            character_images = []
            for upload in character_reference or []:
                sanitized, _ = sanitize_reference_image(
                    await upload.read(runtime.max_reference_bytes + 1),
                    max_bytes=runtime.max_reference_bytes,
                )
                character_images.append(sanitized)
        except MediaValidationError as error:
            raise WorkflowError(
                "provider_proxy_image_invalid", str(error), status_code=422
            ) from error
        try:
            value = await asyncio.to_thread(
                video_provider().generate,
                prompt=prompt,
                negative_prompt=negative_prompt,
                start_image=start,
                end_image=end,
                character_images=character_images[:3],
                duration_seconds=duration_seconds,
                seed=seed,
            )
        except ProviderServiceError as error:
            raise WorkflowError(
                error.code,
                str(error),
                status_code=error.status_code,
                retryable=error.retryable,
            ) from error
        return Response(
            value.value,
            media_type="video/mp4",
            headers={
                "X-Provider-Model": value.model,
                **(
                    {"X-Provider-Request-Id": value.request_id}
                    if value.request_id
                    else {}
                ),
            },
        )

    @application.post(
        "/v1/video-jobs",
        response_model=JobAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def create_video_job(
        body: CreateVideoJobRequest,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
    ) -> JobAccepted:
        expected_profile = (
            "sora_2_pro"
            if runtime.video_generation_provider == "sora"
            else "veo_3_1"
        )
        requested_profile = str(
            body.project.get("video_provider_profile") or expected_profile
        )
        if requested_profile != expected_profile:
            raise WorkflowError(
                "video_provider_profile_mismatch",
                (
                    f"Project requires {requested_profile}, but the video "
                    f"service is configured for {expected_profile}."
                ),
                status_code=409,
            )
        return await asyncio.to_thread(
            workflow.create, body, idempotency_key=idempotency_key
        )

    @application.get(
        "/v1/video-jobs/{job_id}",
        response_model=JobStatusResponse,
        responses={304: {"description": "Not Modified"}},
    )
    async def get_video_job(
        job_id: str,
        request: Request,
    ) -> Response:
        value = JobStatusResponse.model_validate(
            await asyncio.to_thread(workflow.status, job_id)
        )
        etag = f'"{value.state_version}-{value.source_hash[:12]}"'
        if request.headers.get("If-None-Match") == etag:
            return Response(
                status_code=304,
                headers={"ETag": etag, "Retry-After": "3"},
            )
        return JSONResponse(
            value.model_dump(mode="json"),
            headers={"ETag": etag, "Retry-After": "3"},
        )

    @application.post(
        "/v1/video-jobs/{job_id}/resume",
        response_model=MutationAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def resume_video_job(
        job_id: str,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
    ) -> MutationAccepted:
        return await asyncio.to_thread(
            workflow.resume, job_id, idempotency_key=idempotency_key
        )

    @application.post(
        "/v1/video-jobs/{job_id}/scenes/{scene_id}/assets/"
        "{asset_id}/revisions",
        response_model=MutationAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def revise_scene_asset(
        job_id: str,
        scene_id: str,
        asset_id: str,
        instruction: Annotated[str, Form()],
        expected_scene_version: Annotated[int, Form()],
        expected_asset_version: Annotated[int, Form()],
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
        reference_image: Annotated[UploadFile | None, File()] = None,
    ) -> MutationAccepted:
        reference = None
        suffix = ".png"
        if reference_image is not None:
            raw = await reference_image.read(runtime.max_reference_bytes + 1)
            try:
                reference, suffix = sanitize_reference_image(
                    raw, max_bytes=runtime.max_reference_bytes
                )
            except MediaValidationError as error:
                raise WorkflowError(
                    "reference_image_invalid",
                    str(error),
                    status_code=422,
                ) from error
        return await asyncio.to_thread(
            workflow.queue_image_revision,
            job_id,
            scene_id,
            asset_id,
            instruction=instruction,
            expected_scene_version=expected_scene_version,
            expected_asset_version=expected_asset_version,
            reference=reference,
            reference_suffix=suffix,
            idempotency_key=idempotency_key,
        )

    @application.post(
        "/v1/video-jobs/{job_id}/scenes/{scene_id}/audio",
        response_model=MutationAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def attach_scene_audio(
        job_id: str,
        scene_id: str,
        audio: Annotated[UploadFile, File()],
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
    ) -> MutationAccepted:
        raw = await audio.read(runtime.max_audio_bytes + 1)
        duration = await asyncio.to_thread(
            workflow.scene_duration, job_id, scene_id
        )
        try:
            suffix, mime_type, _ = await asyncio.to_thread(
                validate_audio,
                raw,
                filename=audio.filename or "audio.bin",
                max_bytes=runtime.max_audio_bytes,
                expected_duration=duration,
            )
        except MediaValidationError as error:
            raise WorkflowError(
                "scene_audio_invalid", str(error), status_code=422
            ) from error
        return await asyncio.to_thread(
            workflow.attach_audio,
            job_id,
            scene_id,
            value=raw,
            suffix=suffix,
            mime_type=mime_type,
            idempotency_key=idempotency_key,
        )

    @application.post(
        "/v1/video-jobs/{job_id}/scenes/{scene_id}/approve",
        response_model=MutationAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def approve_scene(
        job_id: str,
        scene_id: str,
        body: ApproveSceneRequest,
        actor_id: Annotated[
            str,
            Header(
                alias="X-Orpheus-Actor-Id",
                min_length=1,
                max_length=200,
            ),
        ],
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
    ) -> MutationAccepted:
        return await asyncio.to_thread(
            workflow.approve,
            job_id,
            scene_id,
            body,
            actor_id=actor_id,
            idempotency_key=idempotency_key,
        )

    @application.post(
        "/v1/video-jobs/{job_id}/scenes/{scene_id}/video/retry",
        response_model=MutationAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def retry_scene_video(
        job_id: str,
        scene_id: str,
        body: RetryVideoRequest,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
    ) -> MutationAccepted:
        return await asyncio.to_thread(
            workflow.retry_video,
            job_id,
            scene_id,
            instruction=body.instruction,
            idempotency_key=idempotency_key,
        )

    @application.post(
        "/v1/video-jobs/{job_id}/cancel",
        response_model=MutationAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def cancel_video_job(
        job_id: str,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")] = "",
    ) -> MutationAccepted:
        return await asyncio.to_thread(
            workflow.cancel, job_id, idempotency_key=idempotency_key
        )

    @application.get("/v1/video-jobs/{job_id}/assets/{asset_id}")
    async def get_asset(
        job_id: str,
        asset_id: str,
        request: Request,
        version: Annotated[int | None, Query(ge=1)] = None,
    ) -> Response:
        value, mime_type, filename = await asyncio.to_thread(
            workflow.asset_content, job_id, asset_id, version
        )
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "private, max-age=3600",
        }
        range_header = request.headers.get("Range", "")
        if range_header.startswith("bytes="):
            try:
                spec = range_header.removeprefix("bytes=")
                if "," in spec:
                    raise ValueError
                start_text, end_text = spec.split("-", 1)
                if not start_text:
                    suffix_length = int(end_text)
                    if suffix_length <= 0:
                        raise ValueError
                    start = max(len(value) - suffix_length, 0)
                    end = len(value) - 1
                else:
                    start = int(start_text)
                    end = int(end_text) if end_text else len(value) - 1
                if start < 0 or end < start or start >= len(value):
                    raise ValueError
                end = min(end, len(value) - 1)
            except ValueError:
                return Response(
                    status_code=416,
                    headers={"Content-Range": f"bytes */{len(value)}"},
                )
            headers["Content-Range"] = (
                f"bytes {start}-{end}/{len(value)}"
            )
            return Response(
                value[start : end + 1],
                status_code=206,
                media_type=mime_type,
                headers=headers,
            )
        return Response(
            value,
            media_type=mime_type,
            headers=headers,
        )

    @application.get("/")
    async def root(request: Request) -> dict[str, str]:
        return {
            "service": "Orpheus Scene and Video Generation Service",
            "docs": str(request.url_for("swagger_ui_html")),
            "health": str(request.url_for("health")),
        }

    return application


app = create_app()
