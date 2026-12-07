from collections.abc import AsyncGenerator
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared SQLAlchemy declarative base."""


def normalize_async_database_url(database_url: str) -> str:
    """Normalize Neon/Supabase/Render Postgres URLs for SQLAlchemy asyncpg."""
    url = database_url.strip()
    if url.startswith("psql "):
        url = url[5:].strip()
    if len(url) >= 2 and (
        (url[0] == "'" and url[-1] == "'")
        or (url[0] == '"' and url[-1] == '"')
    ):
        url = url[1:-1].strip()

    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+asyncpg" not in url:
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    if url.startswith("postgresql+asyncpg://"):
        parsed = urlparse(url)
        query = parse_qs(parsed.query, keep_blank_values=True)
        changed = False
        if "sslmode" in query:
            ssl_vals = query.pop("sslmode")
            if "ssl" not in query and ssl_vals:
                query["ssl"] = ssl_vals
            changed = True
        # asyncpg does not accept channel_binding in URL query params on all versions
        if "channel_binding" in query:
            query.pop("channel_binding")
            changed = True
        if changed:
            new_query = urlencode(query, doseq=True)
            url = urlunparse(parsed._replace(query=new_query))
    return url


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create async SQLAlchemy engine and session factory."""
    normalized_url = normalize_async_database_url(database_url)
    connect_args = {}
    if normalized_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_async_engine(
        normalized_url,
        echo=False,
        future=True,
        connect_args=connect_args,
    )
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, session_factory


async def get_db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session."""
    async with session_factory() as session:
        yield session
