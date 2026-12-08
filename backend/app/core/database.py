from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings
from app.core.lakebase import (
    build_database_url,
    database_connect_args,
    generate_lakebase_password,
)


class Base(DeclarativeBase):
    pass


def create_db_engine():
    engine = create_async_engine(
        build_database_url(),
        # Set SQL_ECHO=true in .env if you want every query printed
        echo=settings.sql_echo,
        pool_pre_ping=True,
        connect_args=database_connect_args(),
    )

    if settings.use_lakebase_oauth:

        @event.listens_for(engine.sync_engine, "do_connect")
        def _inject_lakebase_token(dialect, conn_rec, cargs, cparams):
            # Tokens last ~60 minutes; refresh on every new pooled connection.
            cparams["password"] = generate_lakebase_password()

    return engine


engine = create_db_engine()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Verify DB connectivity on startup. Schema is managed by Alembic."""
    from sqlalchemy import text

    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
