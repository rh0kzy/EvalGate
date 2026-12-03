"""Run comparison and fail-closed regression gate decision."""

from __future__ import annotations

import math
from pathlib import Path

import yaml
from pydantic import ValidationError

from evalgate.core import EvalRun
from evalgate.schemas import GateDecision, RunDiff, Thresholds

DEFAULT_THRESHOLDS_PATH = Path("config/thresholds.yaml")
GATE_METRICS: tuple[str, ...] = (
    "retrieval_recall_at_5",
    "faithfulness",
    "answer_relevancy",
)


def load_thresholds(path: Path = DEFAULT_THRESHOLDS_PATH) -> Thresholds:
    """Load the three allowed-drop values from YAML; reject anything incomplete.

    A missing file, non-mapping document, missing metric or invalid value is an
    explicit error: no default threshold may silently let a regression pass.
    """
    file = Path(path)
    if not file.is_file():
        raise FileNotFoundError(f"thresholds file not found: {file}")
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"invalid YAML in thresholds file {file}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"thresholds must be a mapping of metric names to drops: {file}")
    missing = [name for name in GATE_METRICS if name not in data]
    if missing:
        raise ValueError(f"missing thresholds: {', '.join(missing)}")
    try:
        return Thresholds.model_validate({name: data[name] for name in GATE_METRICS})
    except ValidationError as exc:
        raise ValueError(f"invalid thresholds in {file}: {exc}") from exc


def _metric_value(
    run: EvalRun | None, name: str, role: str, reasons: list[str]
) -> float | None:
    """Return one finite metric score, recording why it cannot be used."""
    if run is None:
        return None
    value = run.metrics.get(name)
    if value is None:
        reasons.append(f"missing metric '{name}' in {role} run")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        reasons.append(f"invalid metric '{name}' in {role} run: {value!r}")
        return None
    number = float(value)
    if not math.isfinite(number):
        reasons.append(f"invalid metric '{name}' in {role} run: {value!r}")
        return None
    return number


def compare_runs(baseline: EvalRun | None, candidate: EvalRun | None) -> RunDiff:
    """Compute signed deltas (candidate - baseline) for the three gate metrics.

    Missing runs or unusable scores become explicit reasons instead of
    exceptions or zero-valued deltas, so ``decide_gate`` always fails closed.
    Extra metrics are ignored: only the three gate metrics are compared.
    """
    reasons: list[str] = []
    if baseline is None:
        reasons.append("missing baseline run")
    if candidate is None:
        reasons.append("missing candidate run")

    deltas: dict[str, float] = {}
    for name in GATE_METRICS:
        base = _metric_value(baseline, name, "baseline", reasons)
        cand = _metric_value(candidate, name, "candidate", reasons)
        if base is not None and cand is not None:
            deltas[name] = cand - base

    return RunDiff(
        baseline_id=baseline.id if baseline is not None else "missing",
        candidate_id=candidate.id if candidate is not None else "missing",
        deltas=deltas,
        reasons=reasons,
    )


def decide_gate(diff: RunDiff | None, thresholds: Thresholds | None) -> GateDecision:
    """Block unless every gate metric is present and within its allowed drop.

    Reasons are cumulative: a regression beyond the threshold, a missing run,
    a missing/invalid score or a missing threshold each add their own reason.
    A delta exactly equal to ``-threshold`` passes.
    """
    reasons: list[str] = []
    if diff is None:
        reasons.append("missing diff")
    else:
        reasons.extend(diff.reasons)
    if thresholds is None:
        reasons.append("missing thresholds")

    if diff is not None and thresholds is not None:
        for name in GATE_METRICS:
            threshold = getattr(thresholds, name)
            if (
                isinstance(threshold, bool)
                or not isinstance(threshold, (int, float))
                or not math.isfinite(threshold)
                or threshold < 0
            ):
                reasons.append(f"invalid threshold for metric '{name}': {threshold!r}")
                continue
            delta = diff.deltas.get(name)
            if delta is None:
                if not any(name in reason for reason in reasons):
                    reasons.append(f"missing metric '{name}' in comparison")
                continue
            if (
                isinstance(delta, bool)
                or not isinstance(delta, (int, float))
                or not math.isfinite(delta)
            ):
                reasons.append(f"invalid delta for metric '{name}': {delta!r}")
            elif delta < -threshold and not math.isclose(
                delta, -threshold, rel_tol=0.0, abs_tol=1e-12
            ):
                # 1e-12 absorbs binary-float representation noise only: a real
                # regression beyond the threshold must still block.
                reasons.append(
                    f"{name} regressed by {-delta:.4f}, exceeds allowed drop {threshold:.4f}"
                )

    return GateDecision(passed=not reasons, reasons=reasons)
