from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import verify_webhook_signature
from app.integrations.media_service.schemas import MediaWebhookPayload
from app.integrations.media_service.webhook_handler import media_webhook_handler

router = APIRouter(prefix="/v1/webhooks", tags=["webhooks"])


@router.post("/media")
async def media_webhook(
    request: Request,
    payload: MediaWebhookPayload,
    session: AsyncSession = Depends(get_db),
    x_webhook_signature: str | None = Header(default=None, alias="X-Webhook-Signature"),
) -> dict:
    body = await request.body()
    secret = settings.media_webhook_secret
    if secret:
        if not x_webhook_signature:
            raise AppError(
                code="INVALID_SIGNATURE",
                message="Missing X-Webhook-Signature header.",
                status_code=401,
            )
        if not verify_webhook_signature(body, x_webhook_signature, secret):
            raise AppError(
                code="INVALID_SIGNATURE",
                message="Invalid webhook signature.",
                status_code=401,
            )
    elif settings.is_production:
        raise AppError(
            code="AUTH_MISCONFIGURED",
            message="MEDIA_WEBHOOK_SECRET must be configured in production.",
            status_code=503,
        )

    job = await media_webhook_handler.handle(session, payload)
    return {"job_id": str(job.id), "status": job.status}
