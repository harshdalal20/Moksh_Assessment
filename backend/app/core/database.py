"""Database connection helpers for Supabase (PostgreSQL) and SQLAlchemy 2.0."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Declarative base for all SQLAlchemy 2.0 ORM models."""


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def normalize_database_url(database_url: str) -> str:
    """Normalize PostgreSQL/Supabase connection strings for SQLAlchemy + psycopg v3."""
    url = database_url.strip()
    if not url:
        raise ValueError("DATABASE_URL must not be empty.")

    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]

    parsed = urlparse(url)
    if parsed.scheme.startswith("postgresql") and parsed.hostname:
        is_supabase = "supabase.com" in parsed.hostname or "supabase.co" in parsed.hostname
        query_params = dict(parse_qsl(parsed.query, keep_blank_values=True))
        if is_supabase and "sslmode" not in query_params:
            query_params["sslmode"] = "require"
            parsed = parsed._replace(query=urlencode(query_params))
            url = urlunparse(parsed)

    return url


def get_engine_kwargs(database_url: str) -> dict[str, Any]:
    """Return SQLAlchemy engine keyword arguments tuned for Supabase pooler or SQLite."""
    normalized = normalize_database_url(database_url)
    if normalized.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}

    kwargs: dict[str, Any] = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "pool_timeout": 5,
    }
    if normalized.startswith("postgresql"):
        # Bound each connection attempt so an unavailable database does not
        # outlast the browser's request timeout.
        kwargs["connect_args"] = {"connect_timeout": 5}
    if "pooler.supabase.com" in normalized:
        # Disable server-side prepared statements for PgBouncer/Supabase pooler compatibility.
        kwargs["connect_args"]["prepare_threshold"] = None
    return kwargs


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy 2.0 engine from a raw or normalized database URL."""
    normalized = normalize_database_url(database_url)
    return create_engine(normalized, **get_engine_kwargs(normalized))


@lru_cache(maxsize=8)
def _get_cached_engine(normalized_url: str) -> Engine:
    """Return a cached SQLAlchemy engine for a normalized database URL."""
    return create_engine(normalized_url, **get_engine_kwargs(normalized_url))


def get_engine(database_url: str | None = None) -> Engine:
    """Return a pooled SQLAlchemy engine for the given or configured DATABASE_URL."""
    raw_url = database_url if database_url is not None else get_settings().database_url
    normalized = normalize_database_url(raw_url)
    return _get_cached_engine(normalized)


def get_db(settings: Settings = Depends(get_settings)) -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy Session."""
    engine = get_engine(settings.database_url)
    db = SessionLocal(bind=engine)
    try:
        yield db
    finally:
        db.close()
