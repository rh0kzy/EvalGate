"""SQLAlchemy model: one stored ``EvalRun`` plus its indexed lookup columns."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from api.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RunRecord(Base):
    """The full EvalRun stays JSON; only stable lookup columns are duplicated."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(255), primary_key=True, index=True)
    git_sha: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    case_version: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, index=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
