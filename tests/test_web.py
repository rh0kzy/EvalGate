"""Scorecard UI contract: file presence, production build and API-only data wiring."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WEB = REPO_ROOT / "web"


def _source(relative: str) -> str:
    return (WEB / relative).read_text(encoding="utf-8")


# The two tests mandated by the task brief.
def test_scorecard_components_exist():
    assert "GateDecision" in Path("web/components/MetricDiffTable.tsx").read_text()
    assert "decision.passed" in Path("web/app/runs/[id]/page.tsx").read_text()


def test_web_build_succeeds():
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
    assert "delta < -threshold" in table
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
