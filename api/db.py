"""Database engine and session configuration driven by ``DATABASE_URL``."""

from __future__ import annotations

import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool

DEFAULT_DATABASE_URL = "sqlite:///:memory:"


class Base(DeclarativeBase):
    """Declarative base shared by the ORM models and Alembic metadata."""


# Engines are cached by URL: one in-memory database per URL, so a request never
# silently switches to a different (empty) database.
_engines: dict[str, Engine] = {}
_factories: dict[str, sessionmaker[Session]] = {}


def database_url() -> str:
    """Read the URL at call time so tests and deployments can select a database."""
    return os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL


def _new_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        options: dict[str, object] = {"connect_args": {"check_same_thread": False}}
        # A single shared connection keeps in-memory SQLite alive across requests.
        if url in {"sqlite:///:memory:", "sqlite://"}:
            options["poolclass"] = StaticPool
        return create_engine(url, **options)
    return create_engine(url, pool_pre_ping=True)


def get_engine() -> Engine:
    url = database_url()
    if url not in _engines:
        _engines[url] = _new_engine(url)
    return _engines[url]


def get_session_factory() -> sessionmaker[Session]:
    url = database_url()
    if url not in _factories:
        _factories[url] = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _factories[url]


def init_db(*, drop: bool = False) -> None:
    """Create the schema (optionally from scratch).

    Alembic owns schema changes in deployments; ``create_all`` is idempotent and
    makes a fresh SQLite/Postgres database usable without a migration run.
    """
    from api.models import RunRecord  # noqa: F401 -- register the table with Base

    engine = get_engine()
    if drop:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always released."""
    with get_session_factory()() as session:
        yield session
