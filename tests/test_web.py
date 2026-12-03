"""Scorecard UI contract, production build and cross-language gate agreement."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
WEB = REPO_ROOT / "web"
CONFIG = REPO_ROOT / "config" / "thresholds.yaml"
TS_LIB_MODULES = ("verdict.ts", "baseline.ts", "thresholds.ts")
TSC = WEB / "node_modules" / ".bin" / "tsc"


def _require_web_deps() -> None:
    """UI compile checks need `npm install`; skip clearly when it was not run."""
    if not TSC.is_file() or not (WEB / "node_modules").is_dir():
        pytest.skip(
            "web/node_modules is absent; run `cd web && npm install` before pytest "
            "to enable the TypeScript compile and UI build checks"
        )


def _source(relative: str) -> str:
    return (WEB / relative).read_text(encoding="utf-8")


def _compile_lib(tmp_path: Path) -> Path:
    """Compile the pure TS helpers to CommonJS so Node can execute them."""
    _require_web_deps()
    out_dir = tmp_path / "compiled"
    command = [
        str(TSC),
        "--noEmit",
        "false",
        "--module",
        "commonjs",
        "--moduleResolution",
        "node",
        "--target",
        "ES2019",
        "--esModuleInterop",
        "--skipLibCheck",
        "--outDir",
        str(out_dir),
        *(str(WEB / "lib" / name) for name in TS_LIB_MODULES),
    ]
    result = subprocess.run(command, cwd=WEB, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr or result.stdout
    return out_dir


def _run_node(script: str, *, cwd: Path, arg: object | None = None,
              env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    command = ["node", "-e", script]
    if arg is not None:
        command.append(json.dumps(arg))
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, env=env)


# The two tests mandated by the task brief.
def test_scorecard_components_exist():
    assert "GateDecision" in Path("web/components/MetricDiffTable.tsx").read_text()
    assert "decision.passed" in Path("web/app/runs/[id]/page.tsx").read_text()


def test_web_build_succeeds():
    _require_web_deps()
    assert subprocess.run(["npm", "run", "build"], cwd="web", capture_output=True).returncode == 0


def test_api_client_uses_configured_url_and_api_contract():
    api = _source("lib/api.ts")
    assert "NEXT_PUBLIC_API_URL" in api
    assert "http://localhost:8000" in api
    assert "/runs" in api
    assert "/diff?baseline=" in api
    for type_name in ("EvalRun", "RunDiff", "GateDecision", "DiffResponse"):
        assert f"interface {type_name}" in api


def test_run_listing_shows_id_sha_and_pass_fail_badge():
    page = _source("app/page.tsx")
    card = _source("components/ScoreCard.tsx")
    assert "ScoreCard" in page
    assert "git_sha" in card
    assert "PASS" in card
    assert "FAIL" in card
    assert "?baseline=" in page


def test_diff_table_columns_and_failure_banner():
    table = _source("components/MetricDiffTable.tsx")
    for column in ("metric", "baseline", "candidate", "delta", "threshold", "verdict"):
        assert column in table
    verdict = _source("lib/verdict.ts")
    assert "delta < -threshold" in verdict
    assert "1e-12" in verdict
    assert "decision.reasons" in table
    assert "reasons" in table
    page = _source("app/runs/[id]/page.tsx")
    assert "decision.passed" in page
    assert "BLOCKED" in page


def test_thresholds_come_from_repo_config_not_invented_numbers():
    sources = [
        _source("lib/api.ts"),
        _source("app/page.tsx"),
        _source("app/runs/[id]/page.tsx"),
        _source("components/ScoreCard.tsx"),
        _source("components/MetricDiffTable.tsx"),
    ]
    assert any("thresholds.yaml" in source for source in sources)
    for source in sources:
        for invented in ("0.05", "0.03"):
            assert invented not in source


def test_boundary_tolerance_agrees_with_backend_decision(tmp_path: Path):
    """Float noise at -threshold must not make a green PASS page show a red row."""
    from evalgate.core import EvalRun
    from evalgate.gate import GATE_METRICS, compare_runs, decide_gate, load_thresholds

    thresholds = load_thresholds(CONFIG)
    metric = "retrieval_recall_at_5"
    threshold = getattr(thresholds, metric)
    base_metrics = {name: 1.0 for name in GATE_METRICS}

    def run(run_id: str, score: float) -> EvalRun:
        return EvalRun(
            id=run_id,
            git_sha=run_id,
            case_version="v1",
            metrics={**base_metrics, metric: score},
            per_case=[],
        )

    baseline = run("baseline", 1.0)
    boundary_diff = compare_runs(baseline, run("boundary", 1.0 - threshold))
    boundary_delta = boundary_diff.deltas[metric]
    assert boundary_delta < -threshold  # binary-float noise, not a regression
    boundary_decision = decide_gate(boundary_diff, thresholds)
    assert boundary_decision.passed is True

    real_diff = compare_runs(baseline, run("regressed", 1.0 - threshold - 0.01))
    real_decision = decide_gate(real_diff, thresholds)
    assert real_decision.passed is False
    assert any(metric in reason for reason in real_decision.reasons)

    out_dir = _compile_lib(tmp_path)
    script = """
const { classifyMetric, withinAllowedDrop } = require(%s);
const input = JSON.parse(process.argv[1]);
const verdict = classifyMetric({
  metric: input.metric,
  delta: input.delta,
  threshold: input.threshold,
  reasons: input.reasons,
  decisionPassed: input.decisionPassed,
  baselineValue: 1.0,
  candidateValue: 1.0 + input.delta,
});
console.log(JSON.stringify({
  verdict,
  allowed: withinAllowedDrop(input.delta, input.threshold),
}));
""" % json.dumps(str(out_dir / "verdict.js"))

    boundary_result = _run_node(script, cwd=out_dir, arg={
        "metric": metric,
        "delta": boundary_delta,
        "threshold": threshold,
        "reasons": boundary_decision.reasons,
        "decisionPassed": boundary_decision.passed,
    })
    assert boundary_result.returncode == 0, boundary_result.stderr
    assert json.loads(boundary_result.stdout) == {"verdict": "PASS", "allowed": True}

    real_result = _run_node(script, cwd=out_dir, arg={
        "metric": metric,
        "delta": real_diff.deltas[metric],
        "threshold": threshold,
        "reasons": real_decision.reasons,
        "decisionPassed": real_decision.passed,
    })
    assert real_result.returncode == 0, real_result.stderr
    assert json.loads(real_result.stdout)["verdict"] == "REGRESSION"


def test_no_baseline_notice_for_missing_and_self_baseline(tmp_path: Path):
    """No run outside the listing or compared with itself may produce a verdict."""
    out_dir = _compile_lib(tmp_path)
    script = """
const { chooseBaselineId } = require(%s);
const input = JSON.parse(process.argv[1]);
console.log(JSON.stringify(chooseBaselineId(input.runs, input.id, input.supplied)));
""" % json.dumps(str(out_dir / "baseline.js"))
    runs = [{"id": "new"}, {"id": "middle"}, {"id": "oldest"}]
    cases = [
        (runs, "oldest", None),        # last listed run: no older baseline
        (runs, "outside", None),       # beyond the 20-item cap: findIndex -1
        (runs, "new", "new"),          # explicitly self-referential baseline
        (runs, "new", None),           # normal case: preceding run
        (runs, "outside", "explicit"),  # explicit baseline is honoured
    ]
    expected = [None, None, None, "middle", "explicit"]
    for case, want in zip(cases, expected):
        result = _run_node(script, cwd=out_dir, arg={
            "runs": case[0], "id": case[1], "supplied": case[2],
        })
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout) == want, case

    page = _source("app/runs/[id]/page.tsx")
    assert "chooseBaselineId" in page
    assert "No baseline available" in page
    assert "runs[index + 1]?.id || id" not in page
    assert "NO BASELINE" in _source("app/page.tsx")


def test_threshold_loading_from_different_cwd(tmp_path: Path):
    """The UI must read repo config regardless of where Next was launched."""
    from evalgate.gate import GATE_METRICS, load_thresholds

    out_dir = _compile_lib(tmp_path)
    script = """
const { loadThresholds } = require(%s);
loadThresholds()
  .then((values) => console.log(JSON.stringify(values)))
  .catch((error) => { console.error(error.message); process.exit(1); });
""" % json.dumps(str(out_dir / "thresholds.js"))
    thresholds = load_thresholds(CONFIG)
    expected = {name: getattr(thresholds, name) for name in GATE_METRICS}

    env = os.environ.copy()
    env.pop("EVALGATE_THRESHOLDS_PATH", None)
    # cwd is the repository root, not web/: the old process.cwd()/.. broke here.
    from_root = _run_node(script, cwd=REPO_ROOT, env=env)
    assert from_root.returncode == 0, from_root.stderr
    assert json.loads(from_root.stdout) == expected

    # An explicit override also works from an unrelated working directory.
    env["EVALGATE_THRESHOLDS_PATH"] = str(CONFIG)
    from_elsewhere = _run_node(script, cwd=tmp_path, env=env)
    assert from_elsewhere.returncode == 0, from_elsewhere.stderr
    assert json.loads(from_elsewhere.stdout) == expected
