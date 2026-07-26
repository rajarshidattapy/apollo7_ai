"""Authentication and request integrity helpers.

Production auth verifies Clerk session JWTs via `clerk-backend-api`:
- RS256 signature (networkless with CLERK_JWT_KEY, else cached JWKS)
- Expiration / nbf with clock skew
- authorized_parties (`azp`) CSRF defense
- session_token only (no machine/API tokens on user routes)
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from clerk_backend_api import AuthenticateRequestOptions, authenticate_request
from clerk_backend_api.security.types import RequestState
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.core.errors import AppError

http_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Verified Clerk session identity for the current request."""

    user_id: str
    session_id: str | None
    org_id: str | None
    org_role: str | None
    org_permissions: list[str]
    claims: dict[str, Any]
    token: str | None


def get_request_id(request: Request) -> str:
    return getattr(request.state, "request_id", str(uuid4()))


def _unauthorized(message: str, *, reason: str | None = None) -> AppError:
    return AppError(
        code="UNAUTHORIZED",
        message=message,
        status_code=401,
        details={"reason": reason} if reason else {},
    )


def _require_clerk_config() -> None:
    if not settings.clerk_secret_key:
        raise AppError(
            code="AUTH_MISCONFIGURED",
            message="Clerk authentication is not configured on the server.",
            status_code=503,
        )


def authenticate_clerk_request(request: Request) -> RequestState:
    """Verify the Clerk session token on this request."""
    _require_clerk_config()

    options = AuthenticateRequestOptions(
        secret_key=settings.clerk_secret_key,
        jwt_key=settings.clerk_jwt_key,
        authorized_parties=settings.clerk_authorized_party_list or None,
        audience=settings.clerk_audience_list,
        clock_skew_in_ms=settings.clerk_clock_skew_ms,
        accepts_token=["session_token"],
    )
    return authenticate_request(request, options)


def require_auth(
    request: Request,
    _creds: HTTPAuthorizationCredentials | None = Depends(http_bearer),
) -> AuthContext:
    """FastAPI dependency: require a valid Clerk session Bearer token."""
    state = authenticate_clerk_request(request)

    if not state.is_signed_in or not state.payload:
        reason = getattr(state.reason, "name", None) or (
            str(state.reason) if state.reason else None
        )
        raise _unauthorized(
            "Authentication required. Send Authorization: Bearer <Clerk session token>.",
            reason=reason,
        )

    user_id = state.payload.get("sub")
    if not isinstance(user_id, str) or not user_id.startswith("user_"):
        raise _unauthorized("Session token is missing a valid Clerk user subject.")

    org = state.payload.get("o") if isinstance(state.payload.get("o"), dict) else {}
    org_permissions = state.payload.get("org_permissions")
    if not isinstance(org_permissions, list):
        org_permissions = []

    ctx = AuthContext(
        user_id=user_id,
        session_id=state.payload.get("sid"),
        org_id=state.payload.get("org_id") or org.get("id"),
        org_role=state.payload.get("org_role") or org.get("rol"),
        org_permissions=[str(p) for p in org_permissions],
        claims=dict(state.payload),
        token=state.token,
    )
    request.state.auth = ctx
    return ctx


async def get_current_user_id(
    auth: AuthContext = Depends(require_auth),
) -> str:
    """Return the Clerk user id (`user_…`) for ownership checks."""
    return auth.user_id


def require_org_permission(permission: str):
    """Dependency factory: require an org permission claim from the session token."""

    def _checker(auth: AuthContext = Depends(require_auth)) -> AuthContext:
        if permission not in auth.org_permissions:
            raise AppError(
                code="FORBIDDEN",
                message=f"Missing required permission: {permission}",
                status_code=403,
                details={"permission": permission},
            )
        return auth

    return _checker


def verify_webhook_signature(payload: bytes, signature: str, secret: str) -> bool:
    """Constant-time HMAC-SHA256 check for media webhooks."""
    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    provided = signature.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, provided)
