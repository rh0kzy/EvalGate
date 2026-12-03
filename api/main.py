"""FastAPI service storing runs and serving fail-closed gate diffs."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.db import get_session, init_db
from api.models import RunRecord
from evalgate.core import EvalRun
from evalgate.gate import compare_runs, decide_gate, load_thresholds
from evalgate.schemas import GateDecision, RunDiff

# Thresholds come from this repository file only; never from request input.
THRESHOLDS_PATH = Path(__file__).resolve().parents[1] / "config" / "thresholds.yaml"
MAX_RUNS = 20


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="EvalGate", version="0.1.0", lifespan=lifespan)


class DiffResponse(BaseModel):
    diff: RunDiff
    decision: GateDecision


def _as_run(record: RunRecord) -> EvalRun:
    return EvalRun.model_validate(record.payload)


def _find_run(session: Session, run_id: str, role: str = "run") -> RunRecord:
    record = session.get(RunRecord, run_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"unknown {role} id: {run_id}")
    return record


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/runs", status_code=status.HTTP_201_CREATED)
def create_run(
    run: EvalRun, session: Session = Depends(get_session)
) -> dict[str, str]:
    if session.get(RunRecord, run.id) is not None:
        raise HTTPException(status_code=409, detail=f"run id already exists: {run.id}")
    session.add(
        RunRecord(
            id=run.id,
            git_sha=run.git_sha,
            case_version=run.case_version,
            payload=run.model_dump(mode="json"),
        )
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409, detail=f"run id already exists: {run.id}"
        ) from exc
    return {"id": run.id}


@app.get("/runs")
def list_runs(session: Session = Depends(get_session)) -> list[EvalRun]:
    """Newest runs first, capped at 20 for the scorecard landing page."""
    records = session.scalars(
        select(RunRecord)
        .order_by(RunRecord.created_at.desc(), RunRecord.id.desc())
        .limit(MAX_RUNS)
    ).all()
    return [_as_run(record) for record in records]


@app.get("/runs/{run_id}")
def get_run(run_id: str, session: Session = Depends(get_session)) -> EvalRun:
    return _as_run(_find_run(session, run_id))


@app.get("/runs/{run_id}/diff")
def diff_run(
    run_id: str,
    baseline: str | None = Query(default=None, description="Baseline run id"),
    session: Session = Depends(get_session),
) -> DiffResponse:
    if not baseline:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="baseline query parameter is required",
        )
    candidate = _as_run(_find_run(session, run_id, "candidate"))
    base = _as_run(_find_run(session, baseline, "baseline"))
    try:
        thresholds = load_thresholds(THRESHOLDS_PATH)
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"thresholds unavailable: {exc}",
        ) from exc

    diff = compare_runs(base, candidate)
    return DiffResponse(diff=diff, decision=decide_gate(diff, thresholds))
