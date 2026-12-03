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


def _gate_step(steps: list[dict]) -> dict:
    matches = [step for step in steps if step.get("uses") == "./"]
    assert len(matches) == 1, "workflow must call the local composite action once"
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
    assert action["inputs"]["judge"]["default"] == "http"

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
    assert "inputs.judge" in script
    assert "pip install" in script


def test_workflow_triggers_on_pull_request_and_pins_python_312():
    workflow = _workflow()
    assert "pull_request" in workflow["on"]
    steps = workflow["jobs"]["eval-gate"]["steps"]
    setup = [step for step in steps if str(step.get("uses", "")).startswith("actions/setup-python@")]
    assert setup, "workflow must set up Python explicitly"
    assert setup[0]["with"]["python-version"] == "3.12"
    assert "python3.12" in WORKFLOW.read_text(encoding="utf-8")


def test_workflow_wires_thresholds_judge_and_judge_secret():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "--thresholds config/thresholds.yaml" in text
    assert "--judge http" in text

    step = _gate_step(_workflow()["jobs"]["eval-gate"]["steps"])
    assert step["with"]["thresholds"] == "config/thresholds.yaml"
    assert step["with"]["judge"] == "http"
    assert step["env"]["EVALGATE_JUDGE_API_KEY"] == "${{ secrets.EVALGATE_JUDGE_API_KEY }}"
    assert "continue-on-error" not in step, "CLI failure must fail the job"


def test_workflow_uploads_report_artifact_and_resolves_baseline():
    steps = _workflow()["jobs"]["eval-gate"]["steps"]
    uploads = [
        step for step in steps if str(step.get("uses", "")).startswith("actions/upload-artifact@")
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
