import hashlib
import hmac
from uuid import UUID, uuid4

from fastapi import Header, Request

from app.core.errors import AppError


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid4()))


async def get_current_user_id(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> UUID:
    """Hackathon MVP: accept X-User-Id header. Replace with real auth later."""
    if not x_user_id:
        raise AppError(
            code="UNAUTHORIZED",
            message="Missing X-User-Id header.",
            status_code=401,
        )
    try:
        return UUID(x_user_id)
    except ValueError as exc:
        raise AppError(
            code="UNAUTHORIZED",
            message="Invalid X-User-Id header.",
            status_code=401,
        ) from exc


def verify_webhook_signature(payload: bytes, signature: str, secret: str) -> bool:
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
