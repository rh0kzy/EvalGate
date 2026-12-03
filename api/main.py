"""FastAPI service storing runs and serving fail-closed gate diffs."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, status
from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.db import get_session, init_db
from api.models import RunRecord
from evalgate.core import EvalRun
from evalgate.gate import compare_runs, decide_gate, load_thresholds
from evalgate.schemas import GateDecision, RunDiff

# Thresholds come from this repository file only; never from request input.
# An explicit override wins, then an upward search from this module and the
# process cwd (for editable checkouts), then the copy installed as package
# data (for a normal non-editable pip install outside the repository).
THRESHOLDS_ENV = "EVALGATE_THRESHOLDS_PATH"
CONFIG_RELATIVE = Path("config") / "thresholds.yaml"
PACKAGED_THRESHOLDS = Path(__file__).resolve().parent / "data" / "thresholds.yaml"
MAX_RUNS = 20


def resolve_thresholds_path(start: Path | None = None) -> Path:
    """Resolve the authoritative thresholds file independently of the cwd."""
    override = os.getenv(THRESHOLDS_ENV)
    if override:
        return Path(override).expanduser().resolve()

    starts = (
        [Path(start).resolve()]
        if start is not None
        else [Path(__file__).resolve(), Path.cwd().resolve()]
    )
    for base in starts:
        for directory in (base, *base.parents):
            candidate = directory / CONFIG_RELATIVE
            if candidate.is_file():
                return candidate
    return PACKAGED_THRESHOLDS


THRESHOLDS_PATH = resolve_thresholds_path()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="EvalGate", version="0.1.0", lifespan=lifespan)


class DiffResponse(BaseModel):
    diff: RunDiff
    decision: GateDecision


class RunSubmission(EvalRun):
    """An EvalRun plus the provenance needed to label the stored record.

    Plain EvalRun bodies remain accepted: missing provenance is derived from
    the declared modes. A run that claims to be measured while carrying a seed
    or unmeasured baseline is always relabelled synthetic.
    """

    judge_mode: str = "http"
    adapter_mode: str = "http"
    synthetic: bool | None = None
    measured: bool | None = None
    seed: bool = False
    baseline_measured: bool | None = None
    baseline_seed: bool = False

    @model_validator(mode="after")
    def derive_provenance(self) -> RunSubmission:
        if self.baseline_measured is None:
            self.baseline_measured = not (self.seed or self.baseline_seed)
        untrusted = (
            self.judge_mode != "http"
            or self.adapter_mode != "http"
            or self.seed
            or self.baseline_seed
            or not self.baseline_measured
        )
        self.synthetic = bool(self.synthetic) or untrusted
        if self.measured is None:
            self.measured = not self.synthetic
        else:
            self.measured = bool(self.measured) and not self.synthetic
        return self


def _as_run(record: RunRecord) -> RunSubmission:
    return RunSubmission.model_validate(record.payload)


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
    run: RunSubmission, session: Session = Depends(get_session)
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
def list_runs(session: Session = Depends(get_session)) -> list[RunSubmission]:
    """Newest runs first, capped at 20 for the scorecard landing page."""
    records = session.scalars(
        select(RunRecord)
        .order_by(RunRecord.created_at.desc(), RunRecord.id.desc())
        .limit(MAX_RUNS)
    ).all()
    return [_as_run(record) for record in records]


@app.get("/runs/{run_id}")
def get_run(run_id: str, session: Session = Depends(get_session)) -> RunSubmission:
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
    decision = decide_gate(diff, thresholds)
    baseline_is_measured = (
        base.measured is True
        and base.seed is False
        and base.baseline_measured is not False
        and base.baseline_seed is False
    )
    if not baseline_is_measured:
        decision = GateDecision(
            passed=False,
            reasons=[
                *decision.reasons,
                "baseline is not a measured run (seed or unprovenanced)",
            ],
        )
    return DiffResponse(diff=diff, decision=decision)
