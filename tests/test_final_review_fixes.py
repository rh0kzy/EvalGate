"""Final review wave: trusted baseline, provenance, config resolution and clean checkout.

These tests are the RED contract for the four findings of the final review.
They deliberately exercise the real CLI, API, workflow and web sources.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from cli.evalgate import app
from evalgate.core import EvalRun
from evalgate.gate import GATE_METRICS, load_thresholds
from evalgate.report import write_report
from evalgate.schemas import load_cases

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "eval-gate.yml"
README = ROOT / "README.md"
GOLDEN = ROOT / "data" / "golden" / "v1.jsonl"
THRESHOLDS = ROOT / "config" / "thresholds.yaml"
BASELINE_SEED = ROOT / "reports" / "baseline.json"
WEB = ROOT / "web"


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def _workflow() -> dict:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    if True in document:  # PyYAML's YAML 1.1 resolver reads unquoted `on` as True
        document["on"] = document.pop(True)
    return document


def _run(run_id: str, score: float = 1.0) -> EvalRun:
    return EvalRun(
        id=run_id,
        git_sha="abc123",
        case_version="v1",
        metrics={name: score for name in GATE_METRICS},
        per_case=[],
    )


# ---------------------------------------------------------------------------
# Finding 1 — a trusted measured baseline producer must exist and gate.
# ---------------------------------------------------------------------------

def test_workflow_has_trusted_baseline_producer_and_no_seed_fallback():
    document = _workflow()
    triggers = document["on"]
    assert "pull_request" in triggers
    assert "workflow_dispatch" in triggers, "a trusted baseline needs a manual trigger"
    assert "main" in triggers["push"]["branches"], "main must produce the baseline artifact"

    jobs = document["jobs"]
    producer = next(
        (job for job in jobs.values() if "baseline" in str(job.get("name", "")).lower()),
        None,
    )
    assert producer is not None, "a baseline producer job must exist"
    assert "github.event_name != 'pull_request'" in str(producer.get("if", "")), (
        "only trusted main/dispatch events may produce the baseline"
    )
    steps = producer["steps"]
    scripts = "\n".join(
        str(step.get("run", "")) + "\n" + str(step.get("env", {}))
        for step in steps
    )
    assert "python -m cli.evalgate baseline" in scripts
    assert "EVALGATE_JUDGE_API_KEY" in scripts
    assert "--judge fake" not in scripts, "the producer must use the real judge only"
    assert "fake" not in scripts.lower().replace("fake fallback", ""), (
        "no fake fallback is allowed in the producer"
    )
    uploads = [
        step for step in steps
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    assert any(step["with"].get("name") == "baseline.json" for step in uploads), (
        "the producer must upload an artifact named baseline.json"
    )
    assert any(step["with"].get("if-no-files-found") == "error" for step in uploads)

    pr_job = jobs["eval-gate"]
    assert "github.event_name == 'pull_request'" in str(pr_job.get("if", ""))
    resolve = next(
        step for step in pr_job["steps"]
        if str(step.get("name", "")).startswith("Resolve")
    )
    script = resolve["run"]
    assert "cp reports/baseline.json" not in script
    assert "/tmp/baseline-seed.json" not in script
    assert "committed seed" not in script.lower()
    assert "exit 1" in script, "a missing or unmeasured baseline must fail closed"
    for field in ("measured", "synthetic", "seed", "judge_mode", "adapter_mode"):
        assert field in script, f"downloaded artifact must be checked for {field}"


def test_producer_refuses_to_run_without_the_judge_secret(tmp_path, monkeypatch):
    monkeypatch.delenv("EVALGATE_JUDGE_API_KEY", raising=False)
    out = tmp_path / "baseline.json"
    result = CliRunner().invoke(
        app,
        [
            "baseline", "--cases", str(GOLDEN), "--out", str(out),
            "--thresholds", str(THRESHOLDS), "--base-url", "http://rag.invalid",
        ],
    )
    assert result.exit_code == 2
    assert not out.exists(), "no baseline report without a real judge secret"
    assert "key" in (result.stderr + result.output).lower()


def test_producer_artifact_and_regressed_candidate_against_it_exits_1(tmp_path, monkeypatch):
    """The effective CI baseline comes from the producer, not the zero seed."""
    monkeypatch.setenv("EVALGATE_JUDGE_MODEL", "test-model")
    monkeypatch.setenv("EVALGATE_JUDGE_API_KEY", "test-key")
    cases = load_cases(GOLDEN)
    expected = {case.question: case.expected_chunk_ids for case in cases.cases}
    answers = {case.question: case.expected_answer for case in cases.cases}
    state = {"degraded": False}

    def fake_post(url, *, json, headers, timeout):  # noqa: A002 -- httpx kwarg
        if url.endswith("/retrieve"):
            chunks = [] if state["degraded"] else [
                {"id": chunk_id, "text": "evidence", "score": 1.0}
                for chunk_id in expected[json["question"]]
            ]
            return _FakeResponse(chunks)
        if url.endswith("/generate"):
            answer = "unsupported answer" if state["degraded"] else answers[json["question"]]
            return _FakeResponse({"answer": answer})
        return _FakeResponse({"score": 1.0})

    monkeypatch.setattr("evalgate.adapters.httpx.post", fake_post)
    baseline = tmp_path / "baseline.json"
    result = CliRunner().invoke(
        app,
        [
            "baseline", "--cases", str(GOLDEN), "--out", str(baseline),
            "--thresholds", str(THRESHOLDS), "--base-url", "http://rag.invalid",
        ],
    )
    assert result.exit_code == 0, result.stderr
    report = json.loads(baseline.read_text(encoding="utf-8"))
    assert report["measured"] is True
    assert report["synthetic"] is False
    assert report["seed"] is False
    assert report["judge_mode"] == "http" and report["adapter_mode"] == "http"
    assert report["baseline_measured"] is True and report["baseline_seed"] is False
    assert report["run"]["case_version"] == "v1"

    # A regressed candidate against that exact artifact must be blocked.
    state["degraded"] = True
    out = tmp_path / "regressed.json"
    candidate = CliRunner().invoke(
        app,
        [
            "run", "--cases", str(GOLDEN), "--baseline", str(baseline),
            "--out", str(out), "--thresholds", str(THRESHOLDS),
            "--adapter", "http", "--base-url", "http://rag.invalid",
            "--judge", "fake",
        ],
    )
    assert candidate.exit_code == 1, candidate.stderr
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["decision"]["passed"] is False
    assert payload["baseline_measured"] is True and payload["baseline_seed"] is False
    assert any(GATE_METRICS[0] in reason for reason in payload["decision"]["reasons"])


# ---------------------------------------------------------------------------
# Finding 2 — API threshold resolution from an installed layout / other cwd.
# ---------------------------------------------------------------------------

def test_api_resolves_thresholds_from_installed_layout_outside_the_repo(tmp_path):
    """Non-editable installs have no repo config next to api/main.py."""
    site = tmp_path / "site-packages"
    shutil.copytree(ROOT / "api", site / "api")
    shutil.copytree(ROOT / "evalgate", site / "evalgate")
    # What the wheel installs as package data (see pyproject.toml).
    package_data = site / "api" / "data"
    package_data.mkdir(parents=True, exist_ok=True)
    shutil.copy2(THRESHOLDS, package_data / "thresholds.yaml")
    assert not (site / "config").exists(), "this layout has no repo config"

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    script = """
import json
from api.main import THRESHOLDS_PATH
from evalgate.gate import load_thresholds
print(json.dumps({"path": str(THRESHOLDS_PATH),
                  "values": load_thresholds(THRESHOLDS_PATH).model_dump()}))
"""
    env = {**os.environ, "PYTHONPATH": str(site), "DATABASE_URL": "sqlite:///:memory:"}
    env.pop("EVALGATE_THRESHOLDS_PATH", None)
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=elsewhere, env=env,
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["path"] == str(package_data / "thresholds.yaml")
    expected = load_thresholds(THRESHOLDS).model_dump()
    assert payload["values"] == expected

    # An explicit override still wins from the same unrelated cwd.
    override = tmp_path / "custom.yaml"
    override.write_text(
        "retrieval_recall_at_5: 0.01\nfaithfulness: 0.02\nanswer_relevancy: 0.03\n",
        encoding="utf-8",
    )
    env["EVALGATE_THRESHOLDS_PATH"] = str(override)
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=elsewhere, env=env,
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["path"] == str(override)
    assert payload["values"]["retrieval_recall_at_5"] == 0.01


# ---------------------------------------------------------------------------
# Finding 3 — baseline provenance in reports, storage and the scorecard.
# ---------------------------------------------------------------------------

def test_report_records_baseline_provenance_and_never_claims_a_measured_seed_pass(tmp_path):
    run = _run("report-1")
    diff = load_thresholds(THRESHOLDS)  # placeholder only; constructor args below
    from evalgate.gate import compare_runs, decide_gate

    comparison = compare_runs(run, run)
    decision = decide_gate(comparison, diff)
    measured = tmp_path / "measured.json"
    write_report(
        measured, run, comparison, decision,
        judge_mode="http", adapter_mode="http",
        baseline_measured=True, baseline_seed=False,
    )
    payload = json.loads(measured.read_text(encoding="utf-8"))
    assert payload["baseline_measured"] is True
    assert payload["baseline_seed"] is False
    assert payload["synthetic"] is False and payload["measured"] is True

    seed = tmp_path / "seed.json"
    write_report(
        seed, run, comparison, decision,
        judge_mode="http", adapter_mode="http",
        baseline_measured=False, baseline_seed=True,
    )
    payload = json.loads(seed.read_text(encoding="utf-8"))
    assert payload["baseline_measured"] is False
    assert payload["baseline_seed"] is True
    assert payload["synthetic"] is True and payload["measured"] is False


def test_measured_candidate_with_seed_baseline_is_blocked(tmp_path, monkeypatch):
    cases = load_cases(GOLDEN)
    expected = {case.question: case.expected_chunk_ids for case in cases.cases}
    answers = {case.question: case.expected_answer for case in cases.cases}

    def fake_post(url, *, json, headers, timeout):  # noqa: A002 -- httpx kwarg
        if url.endswith("/retrieve"):
            return _FakeResponse([
                {"id": chunk_id, "text": "evidence", "score": 1.0}
                for chunk_id in expected[json["question"]]
            ])
        if url.endswith("/generate"):
            return _FakeResponse({"answer": answers[json["question"]]})
        return _FakeResponse({"score": 1.0})

    monkeypatch.setattr("evalgate.adapters.httpx.post", fake_post)
    monkeypatch.setenv("EVALGATE_JUDGE_MODEL", "test-model")
    monkeypatch.setenv("EVALGATE_JUDGE_API_KEY", "test-key")
    out = tmp_path / "seed-pass.json"
    result = CliRunner().invoke(
        app,
        [
            "run", "--cases", str(GOLDEN), "--baseline", str(BASELINE_SEED),
            "--out", str(out), "--thresholds", str(THRESHOLDS),
            "--adapter", "http", "--base-url", "http://rag.invalid",
            "--judge", "http",
        ],
    )
    assert result.exit_code != 0
    assert "seed" in (result.stderr + result.output).lower()
    if out.exists():
        payload = json.loads(out.read_text(encoding="utf-8"))
        assert payload["baseline_seed"] is True
        assert payload["synthetic"] is True and payload["measured"] is False
        assert payload["decision"]["passed"] is False


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    from api.db import init_db
    from api.main import app as api_app

    init_db(drop=True)
    with TestClient(api_app) as test_client:
        yield test_client


def test_api_persists_report_provenance_with_each_run(client):
    body = {
        **_run("provenance-1").model_dump(mode="json"),
        "judge_mode": "fake",
        "adapter_mode": "demo",
        "synthetic": True,
        "measured": False,
    }
    assert client.post("/runs", json=body).status_code == 201
    stored = client.get("/runs/provenance-1").json()
    for key in ("judge_mode", "adapter_mode", "synthetic", "measured"):
        assert stored[key] == body[key], key
    listing = client.get("/runs").json()
    assert listing[0]["synthetic"] is True


def test_api_diff_refuses_a_measured_pass_against_a_seed_baseline(client):
    baseline = {
        **_run("seed-base").model_dump(mode="json"),
        "seed": True, "measured": False, "synthetic": True,
    }
    candidate = {
        **_run("measured-candidate").model_dump(mode="json"),
        "judge_mode": "http", "adapter_mode": "http",
        "synthetic": False, "measured": True,
    }
    assert client.post("/runs", json=baseline).status_code == 201
    assert client.post("/runs", json=candidate).status_code == 201
    response = client.get("/runs/measured-candidate/diff?baseline=seed-base")
    assert response.status_code == 200
    decision = response.json()["decision"]
    assert decision["passed"] is False
    assert "seed" in " ".join(decision["reasons"]).lower()


def test_scorecard_and_diff_table_label_synthetic_runs():
    card = (WEB / "components" / "ScoreCard.tsx").read_text(encoding="utf-8")
    table = (WEB / "components" / "MetricDiffTable.tsx").read_text(encoding="utf-8")
    api_ts = (WEB / "lib" / "api.ts").read_text(encoding="utf-8")
    home = (WEB / "app" / "page.tsx").read_text(encoding="utf-8")
    detail = (WEB / "app" / "runs" / "[id]" / "page.tsx").read_text(encoding="utf-8")
    assert "SYNTHETIC" in card and "synthetic" in card
    assert "SYNTHETIC" in table and "synthetic" in table
    assert "synthetic" in api_ts and "measured" in api_ts
    assert "synthetic:" in home and "synthetic=" in detail


# ---------------------------------------------------------------------------
# Finding 4 — a clean checkout can run the Python suite.
# ---------------------------------------------------------------------------

def test_readme_installs_web_dependencies_before_pytest():
    text = README.read_text(encoding="utf-8")
    npm_at = text.index("npm install")
    pytest_at = text.index(".venv/bin/pytest")
    assert npm_at < pytest_at, "npm install must precede pytest in the setup block"
    assert "EVALGATE_RUN_NETWORK_TESTS" in text, "live-link checks must be documented as opt-in"


def test_network_and_ui_compile_tests_are_opt_in_without_dependencies():
    publication = (ROOT / "tests" / "test_publication.py").read_text(encoding="utf-8")
    web_tests = (ROOT / "tests" / "test_web.py").read_text(encoding="utf-8")
    assert "EVALGATE_RUN_NETWORK_TESTS" in publication
    assert "pytest.skip" in publication
    assert "node_modules" in web_tests
    assert "pytest.skip" in web_tests
    assert "node_modules/.bin/tsc" not in web_tests.split("def test_", 1)[0] or (
        "if not TSC.is_file()" in web_tests
    )
