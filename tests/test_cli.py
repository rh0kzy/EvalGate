"""CLI contract: JSON report, judge mode and fail-closed exit codes."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cli.evalgate import app
from evalgate.core import EvalRun
from evalgate.gate import GATE_METRICS, compare_runs, decide_gate, load_thresholds
from evalgate.report import write_report

REPO_ROOT = Path(__file__).resolve().parents[1]
GOLDEN = REPO_ROOT / "data" / "golden" / "v1.jsonl"
THRESHOLDS = REPO_ROOT / "config" / "thresholds.yaml"


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


@pytest.fixture
def baseline(tmp_path):
    run = EvalRun(
        id="baseline-1",
        git_sha="aaa111",
        case_version="v1",
        metrics={name: 1.0 for name in GATE_METRICS},
        per_case=[],
    )
    path = tmp_path / "baseline.json"
    path.write_text(run.model_dump_json(), encoding="utf-8")
    return path


@pytest.fixture
def regressed_baseline(tmp_path, baseline):
    run = EvalRun.model_validate_json(baseline.read_text(encoding="utf-8"))
    regressed = run.model_copy(
        update={
            # Stub + fake judge produce 1.0; start above it so the delta is
            # -0.06, beyond the 0.05 recall threshold.
            "metrics": {**run.metrics, "retrieval_recall_at_5": 1.06},
        }
    )
    path = tmp_path / "regressed-baseline.json"
    path.write_text(regressed.model_dump_json(), encoding="utf-8")
    return path


def _invoke(tmp_path, baseline, *extra, cases=GOLDEN, thresholds=THRESHOLDS):
    return CliRunner().invoke(
        app,
        [
            "run",
            "--cases", str(cases),
            "--baseline", str(baseline),
            "--out", str(tmp_path / "r.json"),
            "--thresholds", str(thresholds),
            *extra,
        ],
    )


# The three tests mandated by the task brief (the baseline is a fixture here).
def test_cli_passes_with_stub_adapter(tmp_path, baseline):
    result = CliRunner().invoke(app, ["run", "--cases", str(GOLDEN), "--baseline", str(baseline), "--out", str(tmp_path / "r.json"), "--adapter", "stub"])
    assert result.exit_code == 0
    assert json.loads((tmp_path / "r.json").read_text())["decision"]["passed"] is True


def test_cli_exits_1_on_regression(tmp_path, regressed_baseline):
    result = CliRunner().invoke(app, ["run", "--cases", str(GOLDEN), "--baseline", str(regressed_baseline), "--out", str(tmp_path / "r.json"), "--adapter", "stub"])
    assert result.exit_code == 1


def test_cli_exits_2_on_missing_cases(tmp_path, baseline):
    result = CliRunner().invoke(app, ["run", "--cases", str(tmp_path / "none.jsonl"), "--baseline", str(baseline), "--out", str(tmp_path / "r.json"), "--adapter", "stub"])
    assert result.exit_code == 2


def test_python_m_entry_point_runs_the_gate(tmp_path, baseline):
    out = tmp_path / "module-report.json"
    process = subprocess.run(
        [
            sys.executable, "-m", "cli.evalgate", "run",
            "--cases", str(GOLDEN),
            "--baseline", str(baseline),
            "--out", str(out),
            "--thresholds", str(THRESHOLDS),
            "--adapter", "stub",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert process.returncode == 0, process.stderr
    assert json.loads(out.read_text(encoding="utf-8"))["decision"]["passed"] is True


def test_report_records_local_clock_judge_mode_and_all_three_parts(tmp_path, baseline):
    result = _invoke(tmp_path, baseline, "--adapter", "stub")
    assert result.exit_code == 0
    report = json.loads((tmp_path / "r.json").read_text())
    assert {"generated_at", "judge_mode", "run", "diff", "decision"} <= report.keys()
    assert report["judge_mode"] == "fake"
    assert report["run"]["id"]
    assert report["diff"]["baseline_id"] == "baseline-1"
    assert report["decision"] == {"passed": True, "reasons": []}
    before = datetime.now().astimezone()
    stamp = datetime.fromisoformat(report["generated_at"])
    assert abs((datetime.now().astimezone() - stamp).total_seconds()) < 5
    assert stamp.utcoffset() == before.utcoffset()


def test_fake_mode_warns_it_is_not_a_real_measurement(tmp_path, baseline):
    result = _invoke(tmp_path, baseline, "--adapter", "stub")
    text = (result.stderr + result.output).lower()
    assert "warning" in text and "fake" in text and "not" in text


def test_explicit_http_judge_is_recorded_when_configured(tmp_path, baseline, monkeypatch):
    monkeypatch.setenv("EVALGATE_JUDGE_MODEL", "test-model")
    monkeypatch.setenv("EVALGATE_JUDGE_API_KEY", "test-key")
    monkeypatch.setattr(
        "evalgate.judge.httpx.post",
        lambda *args, **kwargs: _FakeResponse({"score": 1.0}),
    )
    result = _invoke(tmp_path, baseline, "--adapter", "stub", "--judge", "http")
    assert result.exit_code == 0
    assert json.loads((tmp_path / "r.json").read_text())["judge_mode"] == "http"


def test_default_judge_and_adapter_are_http(tmp_path, baseline, monkeypatch):
    monkeypatch.delenv("EVALGATE_JUDGE_MODEL", raising=False)
    monkeypatch.delenv("EVALGATE_JUDGE_API_KEY", raising=False)
    result = _invoke(tmp_path, baseline)
    assert result.exit_code == 2
    assert "judge" in result.stderr.lower()


def test_cli_exits_2_on_judge_unavailable(tmp_path, baseline, monkeypatch):
    monkeypatch.delenv("EVALGATE_JUDGE_MODEL", raising=False)
    monkeypatch.delenv("EVALGATE_JUDGE_API_KEY", raising=False)
    result = _invoke(tmp_path, baseline, "--adapter", "stub", "--judge", "http")
    assert result.exit_code == 2
    assert "judge" in result.stderr.lower()
    assert not (tmp_path / "r.json").exists()


def test_cli_exits_2_on_missing_baseline(tmp_path):
    result = _invoke(tmp_path, tmp_path / "none.json", "--adapter", "stub")
    assert result.exit_code == 2
    assert "baseline" in result.stderr.lower()


def test_cli_exits_2_on_malformed_baseline(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    result = _invoke(tmp_path, bad, "--adapter", "stub")
    assert result.exit_code == 2
    assert "error" in result.stderr.lower()


def test_cli_exits_2_on_missing_thresholds(tmp_path, baseline):
    result = _invoke(
        tmp_path,
        baseline,
        "--adapter", "stub",
        thresholds=tmp_path / "none.yaml",
    )
    assert result.exit_code == 2
    assert "threshold" in result.stderr.lower()


def test_explicit_thresholds_path_changes_the_decision(tmp_path, baseline):
    run = EvalRun.model_validate_json(baseline.read_text(encoding="utf-8"))
    high = run.model_copy(
        update={"metrics": {**run.metrics, "retrieval_recall_at_5": 1.01}}
    )
    high_path = tmp_path / "high-baseline.json"
    high_path.write_text(high.model_dump_json(), encoding="utf-8")
    strict = tmp_path / "strict.yaml"
    strict.write_text(
        "retrieval_recall_at_5: 0.0\nfaithfulness: 0.03\nanswer_relevancy: 0.03\n",
        encoding="utf-8",
    )
    assert _invoke(tmp_path, high_path, "--adapter", "stub").exit_code == 0
    result = _invoke(
        tmp_path, high_path, "--adapter", "stub", thresholds=strict
    )
    assert result.exit_code == 1
    report = json.loads((tmp_path / "r.json").read_text())
    assert any(
        "retrieval_recall_at_5" in reason for reason in report["decision"]["reasons"]
    )


def test_regression_reasons_reach_stderr_and_report(tmp_path, regressed_baseline):
    result = _invoke(tmp_path, regressed_baseline, "--adapter", "stub")
    assert result.exit_code == 1
    report = json.loads((tmp_path / "r.json").read_text())
    assert report["decision"]["passed"] is False
    assert any(
        "retrieval_recall_at_5" in reason for reason in report["decision"]["reasons"]
    )
    assert "retrieval_recall_at_5" in result.stderr + result.output


def test_report_marks_fake_judge_and_stub_adapter_as_synthetic(tmp_path, baseline):
    result = _invoke(tmp_path, baseline, "--adapter", "stub")
    assert result.exit_code == 0
    report = json.loads((tmp_path / "r.json").read_text())
    assert report["judge_mode"] == "fake"
    assert report["adapter_mode"] == "stub"
    assert report["synthetic"] is True


def test_write_report_explicit_modes_control_the_synthetic_flag(tmp_path):
    run = EvalRun(
        id="modes-1",
        git_sha="unknown",
        case_version="v1",
        metrics={name: 1.0 for name in GATE_METRICS},
        per_case=[],
    )
    diff = compare_runs(run, run)
    decision = decide_gate(diff, load_thresholds(THRESHOLDS))
    demo = tmp_path / "demo.json"
    write_report(
        demo, run, diff, decision, judge_mode="fake", adapter_mode="demo"
    )
    payload = json.loads(demo.read_text())
    assert payload["judge_mode"] == "fake"
    assert payload["adapter_mode"] == "demo"
    assert payload["synthetic"] is True

    measured = tmp_path / "measured.json"
    write_report(measured, run, diff, decision, judge_mode="http", adapter_mode="http")
    payload = json.loads(measured.read_text())
    assert payload["adapter_mode"] == "http"
    assert payload["synthetic"] is False


def test_cli_records_demo_adapter_mode_on_the_report(tmp_path, monkeypatch):
    zero = EvalRun(
        id="zero-baseline",
        git_sha="unknown",
        case_version="v1",
        metrics={name: 0.0 for name in GATE_METRICS},
        per_case=[],
    )
    baseline = tmp_path / "zero.json"
    baseline.write_text(zero.model_dump_json(), encoding="utf-8")

    def fake_post(url, *, json, headers, timeout):  # noqa: A002 -- mirrors httpx kwarg
        if url.endswith("/retrieve"):
            return _FakeResponse([{"id": "x", "text": "evidence", "score": 1.0}])
        return _FakeResponse({"answer": "evidence"})

    monkeypatch.setattr("evalgate.adapters.httpx.post", fake_post)
    result = _invoke(
        tmp_path,
        baseline,
        "--adapter", "http",
        "--base-url", "http://demo.invalid",
        "--adapter-mode", "demo",
        "--judge", "fake",
    )
    assert result.exit_code == 0, result.stderr
    report = json.loads((tmp_path / "r.json").read_text())
    assert report["judge_mode"] == "fake"
    assert report["adapter_mode"] == "demo"
    assert report["synthetic"] is True


def test_write_report_serializes_run_diff_decision_and_default_judge(tmp_path):
    run = EvalRun(
        id="direct-1",
        git_sha="unknown",
        case_version="v1",
        metrics={name: 1.0 for name in GATE_METRICS},
        per_case=[],
    )
    diff = compare_runs(run, run)
    decision = decide_gate(diff, load_thresholds(THRESHOLDS))
    path = tmp_path / "nested" / "report.json"
    write_report(path, run, diff, decision)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["judge_mode"] == "http"
    assert payload["run"]["id"] == "direct-1"
    assert payload["diff"]["deltas"] == {name: 0.0 for name in GATE_METRICS}
    assert payload["decision"]["passed"] is True
    assert "generated_at" in payload
