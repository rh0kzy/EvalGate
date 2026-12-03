"""Run storage API contract: persistence, listing, diff and explicit errors."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from api.db import init_db
from api.main import app
from evalgate.core import EvalRun
from evalgate.gate import GATE_METRICS

REPO_ROOT = Path(__file__).resolve().parents[1]


def _run(run_id: str, *, recall: float = 0.9, sha: str = "aaa111") -> EvalRun:
    return EvalRun(
        id=run_id,
        git_sha=sha,
        case_version="v1",
        metrics={
            **{name: 0.9 for name in GATE_METRICS},
            "retrieval_recall_at_5": recall,
        },
        per_case=[
            {
                "case_id": "c1",
                "question": "q",
                "answer": "a",
                "retrieved_chunk_ids": ["chunk-1"],
                "faithfulness": 0.9,
            }
        ],
    )


@pytest.fixture
def client(monkeypatch):
    """Every test starts with a clean in-memory SQLite database."""
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    init_db(drop=True)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def eval_run():
    return _run("run-1")


@pytest.fixture
def baseline():
    return _run("baseline-1")


@pytest.fixture
def candidate():
    # -0.04 recall delta: within the 0.05 threshold in config/thresholds.yaml.
    return _run("candidate-1", recall=0.86, sha="bbb222")


# The three tests mandated by the task brief.
def test_post_and_get_run(client, eval_run):
    assert client.post("/runs", json=eval_run.model_dump()).status_code == 201
    assert client.get(f"/runs/{eval_run.id}").json()["id"] == eval_run.id


def test_diff_endpoint_returns_gate_decision(client, baseline, candidate):
    assert client.post("/runs", json=baseline.model_dump()).status_code == 201
    assert client.post("/runs", json=candidate.model_dump()).status_code == 201
    r = client.get(f"/runs/{candidate.id}/diff?baseline={baseline.id}")
    assert r.status_code == 200 and "decision" in r.json()


def test_get_unknown_run_returns_404(client):
    assert client.get("/runs/nope").status_code == 404


def test_health_returns_ok(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_get_run_round_trips_the_full_eval_run_payload(client, eval_run):
    assert client.post("/runs", json=eval_run.model_dump()).status_code == 201
    r = client.get(f"/runs/{eval_run.id}")
    assert r.status_code == 200
    assert EvalRun.model_validate(r.json()) == eval_run


def test_list_runs_returns_latest_twenty_newest_first(client):
    for index in range(25):
        body = _run(f"run-{index:02d}", sha=f"sha-{index:02d}").model_dump()
        assert client.post("/runs", json=body).status_code == 201

    r = client.get("/runs")
    assert r.status_code == 200
    runs = r.json()
    assert isinstance(runs, list)
    assert len(runs) == 20
    assert [run["id"] for run in runs[:3]] == ["run-24", "run-23", "run-22"]
    assert runs[0]["git_sha"] == "sha-24"
    assert "run-04" not in {run["id"] for run in runs}


def test_unknown_baseline_id_returns_404(client, candidate):
    assert client.post("/runs", json=candidate.model_dump()).status_code == 201
    r = client.get(f"/runs/{candidate.id}/diff?baseline=missing")
    assert r.status_code == 404
    assert "baseline" in r.json()["detail"].lower()


def test_missing_baseline_parameter_returns_422_not_500(client, candidate):
    assert client.post("/runs", json=candidate.model_dump()).status_code == 201
    r = client.get(f"/runs/{candidate.id}/diff")
    assert r.status_code == 422
    assert "baseline" in str(r.json()).lower()


def test_diff_unknown_candidate_returns_404(client, baseline):
    assert client.post("/runs", json=baseline.model_dump()).status_code == 201
    r = client.get(f"/runs/absent/diff?baseline={baseline.id}")
    assert r.status_code == 404


def test_diff_uses_repo_thresholds_for_the_gate_decision(client, baseline):
    assert client.post("/runs", json=baseline.model_dump()).status_code == 201
    regressed = _run("regressed-1", recall=0.84)  # -0.06 > allowed 0.05
    assert client.post("/runs", json=regressed.model_dump()).status_code == 201

    passing = client.get(f"/runs/{baseline.id}/diff?baseline={baseline.id}")
    assert passing.status_code == 200
    assert passing.json()["decision"]["passed"] is True

    blocked = client.get(f"/runs/{regressed.id}/diff?baseline={baseline.id}")
    assert blocked.status_code == 200
    payload = blocked.json()
    assert payload["diff"]["deltas"]["retrieval_recall_at_5"] == pytest.approx(-0.06)
    assert payload["decision"]["passed"] is False
    assert any(
        "retrieval_recall_at_5" in reason
        for reason in payload["decision"]["reasons"]
    )


def test_missing_thresholds_file_returns_clear_503(client, candidate, monkeypatch):
    from api import main

    assert client.post("/runs", json=candidate.model_dump()).status_code == 201
    monkeypatch.setattr(main, "THRESHOLDS_PATH", Path("/nonexistent/thresholds.yaml"))
    r = client.get(f"/runs/{candidate.id}/diff?baseline={candidate.id}")
    assert r.status_code == 503
    assert "threshold" in r.json()["detail"].lower()


def test_post_rejects_invalid_payload(client):
    r = client.post("/runs", json={"id": "broken"})
    assert r.status_code == 422


def test_post_duplicate_id_returns_409(client, eval_run):
    body = eval_run.model_dump()
    assert client.post("/runs", json=body).status_code == 201
    r = client.post("/runs", json=body)
    assert r.status_code == 409
    assert "id" in r.json()["detail"].lower()


def test_alembic_migration_creates_indexed_runs_table(tmp_path):
    url = f"sqlite:///{tmp_path / 'runs.db'}"
    env = {**os.environ, "DATABASE_URL": url}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "api/alembic.ini", "upgrade", "head"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr

    engine = create_engine(url)
    try:
        inspector = inspect(engine)
        assert "runs" in inspector.get_table_names()
        columns = {column["name"] for column in inspector.get_columns("runs")}
        assert {"id", "git_sha", "case_version", "created_at", "payload"} <= columns
        indexes = {index["name"] for index in inspector.get_indexes("runs")}
        assert {"ix_runs_id", "ix_runs_git_sha", "ix_runs_created_at"} <= indexes
    finally:
        engine.dispose()
