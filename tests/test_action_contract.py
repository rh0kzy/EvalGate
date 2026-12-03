"""Contract tests for the composite action, workflow and baseline seed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from evalgate.core import EvalRun

ROOT = Path(__file__).resolve().parents[1]
ACTION = ROOT / "action" / "action.yml"
WORKFLOW = ROOT / ".github" / "workflows" / "eval-gate.yml"
DOCKERFILE = ROOT / "Dockerfile"
BASELINE = ROOT / "reports" / "baseline.json"


def _action() -> dict:
    return yaml.safe_load(ACTION.read_text(encoding="utf-8"))


def _workflow() -> dict:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # PyYAML's YAML 1.1 resolver reads the unquoted `on:` key as boolean True.
    if True in document:
        document["on"] = document.pop(True)
    return document


def _steps() -> list[dict]:
    return _workflow()["jobs"]["eval-gate"]["steps"]


def _gate_step(steps: list[dict]) -> dict:
    matches = [step for step in steps if step.get("uses") == "./action"]
    assert len(matches) == 1, "workflow must call the local composite action once"
    return matches[0]


def _resolve_step() -> dict:
    matches = [
        step for step in _steps()
        if str(step.get("name", "")).startswith("Resolve baseline")
    ]
    assert len(matches) == 1, "workflow must have one baseline resolution step"
    return matches[0]


def test_action_reads_thresholds_and_pins_python():
    action = yaml.safe_load(Path("action/action.yml").read_text())
    assert action["runs"]["using"] == "composite"
    assert "python3.12" in Path(".github/workflows/eval-gate.yml").read_text()
    assert "--thresholds" in Path(".github/workflows/eval-gate.yml").read_text()


def test_action_invokes_cli_with_required_inputs_and_http_judge():
    action = _action()
    assert set(action["inputs"]) >= {"cases", "baseline", "out", "thresholds"}
    assert action["inputs"]["thresholds"]["default"] == "config/thresholds.yaml"
    # The judge must not be caller-overridable: http is the only CI mode.
    assert "judge" not in action["inputs"]

    run_steps = [step for step in action["runs"]["steps"] if "run" in step]
    assert run_steps, "composite action must contain a run step"
    assert all(step.get("shell") == "bash" for step in run_steps)

    script = "\n".join(step["run"] for step in run_steps)
    assert "set -euo pipefail" in script
    assert "python -m cli.evalgate run" in script
    for flag in ("--cases", "--baseline", "--out", "--thresholds", "--judge"):
        assert flag in script
    assert "inputs.cases" in script
    assert "inputs.baseline" in script
    assert "inputs.out" in script
    assert "inputs.thresholds" in script
    assert "inputs.judge" not in script, "judge cannot be injected by a caller"
    assert "--judge http" in script
    assert "pip install" in script


def test_gate_step_resolves_to_checkout_root_action_file():
    """A local `uses:` must resolve to a directory containing action.yml."""
    local_steps = [
        step for step in _steps() if str(step.get("uses", "")).startswith("./")
    ]
    assert len(local_steps) == 1, "workflow must call one local action"
    target = (ROOT / local_steps[0]["uses"]).resolve()
    assert target.is_relative_to(ROOT), "local action path must stay in checkout"
    assert target == (ROOT / "action").resolve(), (
        f"local action {local_steps[0]['uses']!r} must resolve to action/"
    )
    assert (target / "action.yml").is_file(), (
        f"{target / 'action.yml'} must exist in the checkout"
    )


def test_workflow_triggers_on_pull_request_and_pins_python_312():
    workflow = _workflow()
    assert "pull_request" in workflow["on"]
    setup = [step for step in _steps() if str(step.get("uses", "")).startswith("actions/setup-python@")]
    assert setup, "workflow must set up Python explicitly"
    assert setup[0]["with"]["python-version"] == "3.12"
    assert "python3.12" in WORKFLOW.read_text(encoding="utf-8")


def test_workflow_wires_thresholds_judge_and_judge_secret():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "--thresholds config/thresholds.yaml" in text
    assert "--judge http" in text

    step = _gate_step(_steps())
    assert step["with"]["thresholds"] == "config/thresholds.yaml"
    assert "judge" not in step["with"], "CI must not expose a judge override"
    assert step["env"]["EVALGATE_JUDGE_API_KEY"] == "${{ secrets.EVALGATE_JUDGE_API_KEY }}"
    assert "continue-on-error" not in step, "CLI failure must fail the job"


def test_baseline_download_removes_seed_and_validates_artifact():
    """A stale seed must never survive a mismatched or corrupt download."""
    script = _resolve_step()["run"]
    download_at = script.index("gh run download")
    assert "cp reports/baseline.json /tmp/baseline-seed.json" in script[:download_at]
    assert "rm reports/baseline.json" in script[:download_at], (
        "relocate the seed before downloading so a mismatched artifact cannot pass test -s"
    )
    after_download = script[download_at:]
    assert "EvalRun.model_validate" in after_download, (
        "downloaded JSON must be validated explicitly"
    )
    assert "measured" in after_download, "downloaded baseline must be measured"
    assert "seed" in after_download, "downloaded baseline must not be a seed"
    assert "test -s reports/baseline.json" in after_download


def test_fork_pr_secret_limitation_is_documented():
    text = WORKFLOW.read_text(encoding="utf-8").lower()
    assert "fork" in text, "fork PRs cannot read the judge secret"
    assert "fail closed" in text, "expected fork-PR behaviour must be documented"


def test_workflow_uploads_report_artifact_and_resolves_baseline():
    uploads = [
        step for step in _steps() if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    ]
    assert any(step["with"].get("name") == "report.json" for step in uploads)
    assert any(step["with"].get("path") == "report.json" for step in uploads)

    text = WORKFLOW.read_text(encoding="utf-8")
    assert "reports/baseline.json" in text
    assert "seed" in text.lower(), "fallback must be identified as a seed"


def test_committed_baseline_is_a_clearly_marked_seed():
    payload = json.loads(BASELINE.read_text(encoding="utf-8"))
    run = EvalRun.model_validate(payload)
    assert run.case_version == "v1"
    assert payload["seed"] is True
    assert payload["measured"] is False
    assert "placeholder" in payload["note"].lower()
    assert set(run.metrics) == {
        "retrieval_recall_at_5",
        "faithfulness",
        "answer_relevancy",
    }
    assert all(value == 0.0 for value in run.metrics.values())


def test_dockerfile_installs_package_and_sets_cli_entrypoint():
    text = DOCKERFILE.read_text(encoding="utf-8")
    assert "python:3.12" in text
    assert "pip install" in text
    assert 'ENTRYPOINT ["python", "-m", "cli.evalgate"]' in text


@pytest.mark.parametrize("path", [ACTION, WORKFLOW])
def test_no_literal_judge_key_value_is_committed(path: Path):
    text = path.read_text(encoding="utf-8")
    assignments = [
        line for line in text.splitlines()
        if "EVALGATE_JUDGE_API_KEY:" in line and "${{" not in line
    ]
    assert assignments == []
