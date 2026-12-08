"""Databricks Lakebase (managed Postgres) connection helpers."""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import quote_plus

from app.config import settings


@lru_cache(maxsize=1)
def _workspace_client():
    from databricks.sdk import WorkspaceClient

    if not settings.databricks_host:
        raise RuntimeError("DATABRICKS_HOST is required for Lakebase OAuth auth")

    kwargs: dict = {"host": settings.databricks_host}
    if settings.databricks_client_id and settings.databricks_client_secret:
        kwargs["client_id"] = settings.databricks_client_id
        kwargs["client_secret"] = settings.databricks_client_secret

    return WorkspaceClient(**kwargs)


def generate_lakebase_password() -> str:
    """Mint a short-lived Postgres password for Lakebase OAuth roles."""
    if not settings.lakebase_endpoint:
        raise RuntimeError(
            "LAKEBASE_ENDPOINT is required for OAuth auth "
            "(format: projects/<id>/branches/<id>/endpoints/<id>)"
        )
    client = _workspace_client()
    credential = client.postgres.generate_database_credential(
        endpoint=settings.lakebase_endpoint
    )
    return credential.token


def build_database_url() -> str:
    """Resolve the async SQLAlchemy URL for Postgres / Lakebase."""
    if settings.database_url:
        return settings.database_url

    if settings.pg_host and settings.pg_user:
        user = quote_plus(settings.pg_user)
        password = quote_plus(settings.pg_password) if settings.pg_password else ""
        auth = f"{user}:{password}" if password else user
        host = settings.pg_host
        port = settings.pg_port
        database = settings.pg_database
        return f"postgresql+asyncpg://{auth}@{host}:{port}/{database}"

    # Local fallback only when nothing is configured yet.
    return "postgresql+asyncpg://postgres:postgres@localhost:5432/orpheus"


def database_connect_args() -> dict:
    """Connect args for asyncpg. Lakebase requires SSL."""
    if settings.database_ssl is True:
        return {"ssl": True}
    if settings.database_ssl is False:
        return {}
    if settings.use_lakebase_oauth:
        return {"ssl": True}
    url = build_database_url()
    if "databricks.com" in url or "lakebase" in url.lower():
        return {"ssl": True}
    return {}
