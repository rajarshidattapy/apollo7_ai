from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.security import AuthContext, require_auth

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class MeResponse(BaseModel):
    user_id: str
    session_id: str | None = None
    org_id: str | None = None
    org_role: str | None = None
    org_permissions: list[str] = []
    claims: dict[str, Any] = {}


@router.get("/me", response_model=MeResponse)
async def me(auth: AuthContext = Depends(require_auth)) -> MeResponse:
    """Return the verified Clerk identity for the current Bearer token."""
    return MeResponse(
        user_id=auth.user_id,
        session_id=auth.session_id,
        org_id=auth.org_id,
        org_role=auth.org_role,
        org_permissions=auth.org_permissions,
        claims={
            k: v
            for k, v in auth.claims.items()
            if k in {"sub", "sid", "azp", "iss", "iat", "exp", "nbf", "org_id", "org_role"}
        },
    )
