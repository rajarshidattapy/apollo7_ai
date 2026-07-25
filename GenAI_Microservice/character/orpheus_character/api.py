from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import logging
import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import (
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from opentelemetry import trace

from . import __version__
from .config import Settings
from .databricks_jobs import DatabricksJobClient, RunSnapshot
from .imaging import InvalidImage, sanitize_upload
from .models import (
    AssetLink,
    CostsResponse,
    CostSummary,
    DeleteResponse,
    JobAccepted,
    JobStatusResponse,
    utc_now_iso,
)
from .storage import (
    DatabricksVolumeStore,
    JobPaths,
    VolumeStore,
    sha256_bytes,
    validate_job_id,
)

LOGGER = logging.getLogger("orpheus_character.api")
TRACER = trace.get_tracer("orpheus_character.api", __version__)


def _pending_costs() -> dict[str, Any]:
    return {
        "openai_estimated_usd": 0.0,
        "openai_cost_status": "pending",
        "unknown_cost_events": 0,
        "databricks_job_list_cost_usd": None,
        "databricks_cost_status": "pending_billing",
        "total_observed_usd": 0.0,
        "currency": "USD",
    }


def _safe_error(message: str, code: str) -> dict[str, Any]:
    return {"code": code, "message": message[:500]}


def create_app(
    *,
    settings: Settings | None = None,
    store: VolumeStore | None = None,
    jobs: DatabricksJobClient | None = None,
) -> FastAPI:
    runtime_settings = settings or Settings.from_env()
    if store is not None:
        volume_store = store
    elif (
        runtime_settings.app_env == "production"
        and runtime_settings.volume_uri.startswith("/Volumes/")
    ):
        volume_store = DatabricksVolumeStore(runtime_settings.volume_root)
    else:
        volume_store = VolumeStore(runtime_settings.volume_root)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        await asyncio.to_thread(volume_store.ensure_ready)
        yield

    application = FastAPI(
        title="OrpheusAI Character Normalization Service",
        description="Databricks-native asynchronous character normalization and eight-angle grid API.",
        version=__version__,
        lifespan=lifespan,
    )
    application.state.settings = runtime_settings
    application.state.store = volume_store
    application.state.jobs = jobs

    def local_execution_enabled() -> bool:
        return (
            runtime_settings.app_env == "local"
            and runtime_settings.generation_job_id is None
        )

    def require_submission_ready() -> None:
        if not local_execution_enabled():
            runtime_settings.require_app_runtime()

    def job_client() -> DatabricksJobClient:
        if application.state.jobs is None:
            if local_execution_enabled():
                from .local_jobs import LocalJobClient

                application.state.jobs = LocalJobClient(runtime_settings)
            else:
                runtime_settings.require_app_runtime()
                application.state.jobs = DatabricksJobClient()
        return application.state.jobs

    def generation_parameters(request_data: dict[str, Any]) -> dict[str, str]:
        return {
            "job_id": str(request_data["job_id"]),
            "created_date": str(request_data["created_date"]),
            "volume_root": runtime_settings.volume_uri,
            "jobs_table": runtime_settings.jobs_table,
            "events_table": runtime_settings.events_table,
            "model": str(request_data.get("model") or runtime_settings.model),
            "prompt_version": str(
                request_data.get("prompt_version") or runtime_settings.prompt_version
            ),
        }

    async def submit_persisted_job(
        paths: JobPaths,
        request_data: dict[str, Any],
    ) -> int:
        require_submission_ready()
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                run_id = await asyncio.to_thread(
                    job_client().submit,
                    runtime_settings.generation_job_id or 0,
                    generation_parameters(request_data),
                    idempotency_token=str(request_data["job_id"]),
                )
                request_data.update(
                    {
                        "run_id": run_id,
                        "status": "queued",
                        "stage": "queued",
                        "updated_at": utc_now_iso(),
                    }
                )
                request_data.pop("error", None)
                await asyncio.to_thread(
                    volume_store.write_json,
                    paths.request,
                    request_data,
                )
                return run_id
            except Exception as error:  # noqa: BLE001 - SDK/network boundary
                last_error = error
                if attempt < 2:
                    await asyncio.sleep(0.25 * (2**attempt))
        assert last_error is not None
        raise last_error

    async def resolve_existing(
        *,
        key_hash: str,
        source_sha256: str,
    ) -> JobAccepted:
        record: dict[str, Any] | None = None
        for _ in range(20):
            try:
                record = await asyncio.to_thread(
                    volume_store.read_json,
                    volume_store.idempotency_path(key_hash),
                )
                break
            except (FileNotFoundError, json.JSONDecodeError):
                await asyncio.sleep(0.05)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "idempotent_request_initializing",
                    "message": "The original request is still being initialized. Retry shortly.",
                },
            )
        if record.get("source_sha256") != source_sha256:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "idempotency_payload_mismatch",
                    "message": "This Idempotency-Key was already used with a different image.",
                },
            )
        existing_job_id = validate_job_id(str(record["job_id"]))
        if await asyncio.to_thread(
            volume_store.exists,
            volume_store.deleted_record(existing_job_id),
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "idempotent_job_deleted",
                    "job_id": existing_job_id,
                    "message": "The job associated with this Idempotency-Key was deleted.",
                },
            )

        paths: JobPaths | None = None
        for _ in range(10):
            paths = await asyncio.to_thread(volume_store.locate, existing_job_id)
            if paths is not None and await asyncio.to_thread(
                volume_store.exists,
                paths.request,
            ):
                request_data = await asyncio.to_thread(
                    volume_store.read_json,
                    paths.request,
                )
                run_id = request_data.get("run_id")
                if run_id is None and request_data.get("stage") in {
                    "submitting",
                    "submission_unknown",
                }:
                    try:
                        run_id = await submit_persisted_job(paths, request_data)
                    except Exception as error:
                        raise HTTPException(
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail={
                                "code": "job_submission_uncertain",
                                "job_id": existing_job_id,
                                "message": "The idempotent job submission is not yet available.",
                            },
                        ) from error
                if run_id is not None:
                    return JobAccepted(
                        job_id=existing_job_id,
                        run_id=int(run_id),
                        status_url=f"/v1/character-jobs/{existing_job_id}",
                        costs_url=f"/v1/character-jobs/{existing_job_id}/costs",
                        idempotent_replay=True,
                    )
            await asyncio.sleep(0.1)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "idempotent_request_initializing",
                "job_id": existing_job_id,
                "message": "The original request is still being initialized. Retry shortly.",
            },
        )

    @application.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "healthy",
            "service": "character-normalization",
            "version": __version__,
            "environment": runtime_settings.app_env,
            "generation_job_configured": (
                runtime_settings.generation_job_id is not None
                or local_execution_enabled()
            ),
            "execution_backend": (
                "local" if local_execution_enabled() else "lakeflow"
            ),
            "asset_storage_backend": (
                "local" if local_execution_enabled() else "unity_catalog"
            ),
            "volume_path_configured": (
                runtime_settings.volume_uri.startswith("/Volumes/")
                or local_execution_enabled()
            ),
            "warehouse_configured": bool(runtime_settings.warehouse_id),
        }

    @application.post("/api/internal/openai-images/edit", include_in_schema=False)
    async def proxy_openai_image_edit(
        image: Annotated[list[UploadFile], File()],
        model: Annotated[str, Form()],
        prompt: Annotated[str, Form()],
        size: Annotated[str, Form()],
        quality: Annotated[str, Form()],
        background: Annotated[str, Form()],
        output_format: Annotated[str, Form()],
        worker_token: Annotated[
            str | None,
            Header(alias="X-Orpheus-Worker-Token"),
        ] = None,
    ) -> JSONResponse:
        expected_token = os.getenv("WORKER_PROXY_TOKEN", "").strip()
        if not expected_token or not worker_token or not hmac.compare_digest(
            expected_token,
            worker_token,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "proxy_access_denied",
                    "message": "OpenAI proxy access denied.",
                },
            )
        if (
            model != runtime_settings.model
            or size != "1024x1536"
            or quality != "medium"
            or background != "opaque"
            or output_format != "png"
            or not (1 <= len(image) <= 2)
            or not (1 <= len(prompt) <= 20_000)
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "code": "proxy_request_invalid",
                    "message": "The image proxy request is outside the allowed generation profile.",
                },
            )

        references: list[tuple[str, bytes, str]] = []
        for index, upload in enumerate(image):
            content = await upload.read(runtime_settings.max_upload_bytes + 1)
            if not content or len(content) > runtime_settings.max_upload_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail={
                        "code": "proxy_image_too_large",
                        "message": "An image reference exceeds the allowed size.",
                    },
                )
            references.append(
                (
                    upload.filename or f"reference-{index}.png",
                    content,
                    upload.content_type or "image/png",
                )
            )

        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=os.environ["OPENAI_API_KEY"].strip(),
            timeout=180.0,
            max_retries=0,
        )
        try:
            response = await client.images.edit(
                model=model,
                image=[
                    (name, io.BytesIO(content), content_type)
                    for name, content, content_type in references
                ],
                prompt=prompt,
                size=size,
                quality=quality,
                background=background,
                output_format=output_format,
            )
        except Exception as error:  # noqa: BLE001 - provider boundary
            provider_status = getattr(error, "status_code", None)
            provider_body = getattr(error, "body", None)
            provider_body = (
                provider_body if isinstance(provider_body, dict) else {}
            )
            status_code = (
                int(provider_status)
                if isinstance(provider_status, int)
                else status.HTTP_502_BAD_GATEWAY
            )
            return JSONResponse(
                status_code=status_code,
                content={
                    "detail": {
                        "type": type(error).__name__,
                        "code": (
                            provider_body.get("code")
                            or getattr(error, "code", None)
                        ),
                        "provider_error_type": provider_body.get("type"),
                        "provider_param": provider_body.get("param"),
                        "status_code": provider_status,
                        "message": "The upstream image generation request failed.",
                    }
                },
            )
        finally:
            await client.close()

        usage = getattr(response, "usage", None)
        usage_json = (
            usage.model_dump(exclude_none=True)
            if hasattr(usage, "model_dump")
            else usage
        )
        return JSONResponse(
            content={
                "data": [
                    {"b64_json": item.b64_json}
                    for item in response.data
                    if item.b64_json
                ],
                "usage": usage_json,
                "request_id": getattr(response, "_request_id", None),
            }
        )

    @application.post(
        "/v1/character-jobs",
        response_model=JobAccepted,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def create_character_job(
        image: UploadFile,
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JobAccepted:
        with TRACER.start_as_current_span("character_job.create") as span:
            raw = await image.read(runtime_settings.max_upload_bytes + 1)
            try:
                sanitized = await asyncio.to_thread(
                    sanitize_upload,
                    raw,
                    max_bytes=runtime_settings.max_upload_bytes,
                    max_edge=runtime_settings.max_image_edge,
                )
            except InvalidImage as error:
                raise HTTPException(
                    status_code=422,
                    detail={"code": "invalid_image", "message": str(error)},
                ) from error

            source_sha256 = sha256_bytes(sanitized)
            job_id = str(uuid.uuid4())
            created_at = utc_now_iso()
            created_date = created_at[:10]
            key_hash: str | None = None
            reserved = False

            if idempotency_key is not None:
                if not idempotency_key.strip() or len(idempotency_key) > 200:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={
                            "code": "invalid_idempotency_key",
                            "message": "Idempotency-Key must contain 1 to 200 characters.",
                        },
                    )
                key_hash = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
                reserved, _ = await asyncio.to_thread(
                    volume_store.reserve_idempotency,
                    key_hash,
                    job_id,
                    source_sha256,
                )
                if not reserved:
                    return await resolve_existing(
                        key_hash=key_hash,
                        source_sha256=source_sha256,
                    )

            paths = volume_store.paths(created_date, job_id)
            request_data = {
                "schema_version": 1,
                "job_id": job_id,
                "run_id": None,
                "status": "queued",
                "stage": "submitting",
                "created_at": created_at,
                "updated_at": created_at,
                "created_date": created_date,
                "source_sha256": source_sha256,
                "idempotency_key_hash": key_hash,
                "model": runtime_settings.model,
                "prompt_version": runtime_settings.prompt_version,
            }

            try:
                await asyncio.to_thread(
                    volume_store.write_bytes,
                    paths.source,
                    sanitized,
                )
                request_data["source"] = await asyncio.to_thread(
                    volume_store.asset_metadata,
                    paths.source,
                    sanitized,
                )
                await asyncio.to_thread(
                    volume_store.write_json,
                    paths.request,
                    request_data,
                )
                await asyncio.to_thread(volume_store.register_job, paths)
            except Exception as error:
                LOGGER.exception("Failed to persist character job %s", job_id)
                await asyncio.to_thread(volume_store.discard_job, paths)
                if key_hash and reserved:
                    await asyncio.to_thread(
                        volume_store.release_idempotency,
                        key_hash,
                        job_id,
                    )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "asset_storage_failed",
                        "message": "The character source could not be stored.",
                    },
                ) from error

            require_submission_ready()
            try:
                run_id = await submit_persisted_job(paths, request_data)
            except Exception as error:
                LOGGER.exception("Lakeflow submission is uncertain for job %s", job_id)
                request_data.update(
                    {
                        "status": "queued",
                        "stage": "submission_unknown",
                        "updated_at": utc_now_iso(),
                        "error": _safe_error(
                            "The Lakeflow submission is being recovered.",
                            "job_submission_uncertain",
                        ),
                    }
                )
                try:
                    await asyncio.to_thread(
                        volume_store.write_json,
                        paths.request,
                        request_data,
                    )
                except Exception:
                    LOGGER.exception(
                        "Could not persist uncertain submission state for job %s",
                        job_id,
                    )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "job_submission_uncertain",
                        "job_id": job_id,
                        "status_url": f"/v1/character-jobs/{job_id}",
                        "message": "Submission could not be confirmed; retry with the same Idempotency-Key or poll status_url.",
                    },
                ) from error

            span.set_attribute("character.job_id", job_id)
            span.set_attribute("databricks.run_id", run_id)
            span.set_attribute("character.source_bytes", len(sanitized))
            return JobAccepted(
                job_id=job_id,
                run_id=run_id,
                status_url=f"/v1/character-jobs/{job_id}",
                costs_url=f"/v1/character-jobs/{job_id}/costs",
            )

    async def load_status(
        job_id: str,
    ) -> tuple[JobStatusResponse, dict[str, Any] | None]:
        try:
            validate_job_id(job_id)
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
            ) from error

        deleted = volume_store.deleted_record(job_id)
        if await asyncio.to_thread(volume_store.exists, deleted):
            tombstone = await asyncio.to_thread(volume_store.read_json, deleted)
            return (
                JobStatusResponse(
                    job_id=job_id,
                    run_id=tombstone.get("run_id"),
                    status="deleted",
                    stage="deleted",
                    created_at=tombstone.get("created_at", tombstone["deleted_at"]),
                    updated_at=tombstone.get("updated_at", tombstone["deleted_at"]),
                    costs=CostSummary(**tombstone.get("costs", _pending_costs())),
                ),
                tombstone,
            )

        paths = await asyncio.to_thread(volume_store.locate, job_id)
        if paths is None or not await asyncio.to_thread(
            volume_store.exists,
            paths.request,
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
            )

        request_data = await asyncio.to_thread(volume_store.read_json, paths.request)
        if request_data.get("run_id") is None and request_data.get("stage") in {
            "submitting",
            "submission_unknown",
        }:
            try:
                await submit_persisted_job(paths, request_data)
            except Exception as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "job_submission_uncertain",
                        "job_id": job_id,
                        "message": "The Lakeflow submission is not yet available.",
                    },
                ) from error
        manifest = (
            await asyncio.to_thread(volume_store.read_json, paths.manifest)
            if await asyncio.to_thread(volume_store.exists, paths.manifest)
            else None
        )
        run_id = request_data.get("run_id")
        if run_id is None:
            run_snapshot = RunSnapshot(0, "PENDING", "", "")
        elif local_execution_enabled() and manifest is not None:
            local_result = (
                "SUCCESS"
                if manifest.get("status")
                in {"completed", "completed_with_warnings"}
                else "FAILED"
            )
            run_snapshot = RunSnapshot(
                int(run_id),
                "TERMINATED",
                local_result,
                "",
            )
        else:
            try:
                run_snapshot = await asyncio.to_thread(
                    job_client().get_run, int(run_id)
                )
            except Exception as error:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "job_status_unavailable",
                        "message": "The Lakeflow job status is temporarily unavailable.",
                    },
                ) from error

        effective = manifest or request_data
        run_status = run_snapshot.api_status
        api_status = run_status
        if run_status == "completed":
            if manifest is None:
                api_status = "failed"
                effective = {
                    **effective,
                    "stage": "result_incomplete",
                    "error": _safe_error(
                        "The job completed without a result manifest.",
                        "result_manifest_missing",
                    ),
                }
            else:
                api_status = str(manifest.get("status") or "failed")
        elif run_status in {"failed", "cancelled"}:
            if not effective.get("error") and run_status == "failed":
                effective = {
                    **effective,
                    "error": _safe_error(
                        run_snapshot.state_message or "The Lakeflow job failed.",
                        "lakeflow_job_failed",
                    ),
                }
        else:
            # A manifest can exist for a short interval before the Lakeflow
            # task reaches SUCCESS. Execution state remains authoritative.
            effective = request_data

        assets: dict[str, AssetLink] | None = None
        if api_status in {"completed", "completed_with_warnings"} and manifest:
            assets = {}
            for name, metadata in manifest.get("assets", {}).items():
                volume_uri = metadata["volume_uri"]
                files_api_url = (
                    f"/v1/character-jobs/{job_id}/assets/{name}"
                    if local_execution_enabled()
                    else volume_store.files_api_url(
                        runtime_settings.databricks_host,
                        Path(volume_uri),
                    )
                )
                assets[name] = AssetLink(
                    **metadata,
                    files_api_url=files_api_url,
                    service_api_url=(
                        f"/v1/character-jobs/{job_id}/assets/{name}"
                    ),
                )

        response = JobStatusResponse(
            job_id=job_id,
            run_id=int(run_id) if run_id is not None else None,
            status=api_status,
            stage=str(effective.get("stage") or api_status),
            created_at=str(effective["created_at"]),
            updated_at=str(effective.get("updated_at") or effective["created_at"]),
            completed_at=effective.get("completed_at"),
            missing_angles=list(effective.get("missing_angles") or []),
            error=effective.get("error"),
            costs=CostSummary(**effective.get("costs", _pending_costs())),
            assets=assets,
        )
        return response, effective

    @application.get(
        "/v1/character-jobs/{job_id}",
        response_model=JobStatusResponse,
    )
    async def get_character_job(job_id: str) -> JobStatusResponse:
        with TRACER.start_as_current_span("character_job.status") as span:
            response, _ = await load_status(job_id)
            span.set_attribute("character.job_id", job_id)
            span.set_attribute("character.status", response.status)
            return response

    @application.get(
        "/v1/character-jobs/{job_id}/costs",
        response_model=CostsResponse,
    )
    async def get_character_costs(job_id: str) -> CostsResponse:
        response, record = await load_status(job_id)
        events = record.get("events", []) if record else []
        return CostsResponse(
            job_id=job_id,
            run_id=response.run_id,
            status=response.status,
            events=events,
            summary=response.costs,
        )

    @application.get("/v1/character-jobs/{job_id}/assets/{asset_name}")
    async def get_local_asset(job_id: str, asset_name: str) -> Response:
        response, _ = await load_status(job_id)
        if response.status not in {"completed", "completed_with_warnings"}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Assets are not available yet",
            )
        paths = await asyncio.to_thread(volume_store.locate, job_id)
        if paths is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Job not found",
            )
        local_assets = {
            "source": paths.source,
            "normalized": paths.normalized,
            "angle_grid": paths.grid,
        }
        path = local_assets.get(asset_name)
        if path is None or not await asyncio.to_thread(
            volume_store.is_file, path
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Asset not found",
            )
        value = await asyncio.to_thread(volume_store.read_bytes, path)
        return Response(
            value,
            media_type="image/png",
            headers={
                "Content-Disposition": f'inline; filename="{path.name}"',
                "Cache-Control": "private, max-age=3600, immutable",
            },
        )

    @application.delete(
        "/v1/character-jobs/{job_id}",
        response_model=DeleteResponse,
    )
    async def delete_character_job(job_id: str) -> DeleteResponse:
        response, record = await load_status(job_id)
        if response.status == "deleted":
            deleted = await asyncio.to_thread(
                volume_store.read_json,
                volume_store.deleted_record(job_id),
            )
            return DeleteResponse(job_id=job_id, deleted_at=deleted["deleted_at"])
        if response.status not in {
            "completed",
            "completed_with_warnings",
            "failed",
            "cancelled",
        }:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "job_not_terminal",
                    "message": "Only terminal jobs can be deleted.",
                },
            )
        paths = await asyncio.to_thread(volume_store.locate, job_id)
        if paths is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Job not found"
            )
        deleted_at = utc_now_iso()
        tombstone = {
            "schema_version": 1,
            "job_id": job_id,
            "run_id": response.run_id,
            "status": "deleted",
            "created_at": response.created_at,
            "deleted_at": deleted_at,
            "costs": response.costs.model_dump(),
            "events": record.get("events", []) if record else [],
        }
        await asyncio.to_thread(volume_store.delete_job, paths, tombstone)
        return DeleteResponse(job_id=job_id, deleted_at=deleted_at)

    @application.get("/")
    async def root(request: Request) -> dict[str, str]:
        return {
            "service": "OrpheusAI Character Normalization Service",
            "docs": str(request.url_for("swagger_ui_html")),
            "health": str(request.url_for("health")),
        }

    return application


app = create_app()
