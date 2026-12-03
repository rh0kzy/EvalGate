"""Machine-readable gate report: provenance for both candidate and baseline."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from evalgate.core import EvalRun
from evalgate.schemas import GateDecision, RunDiff


def _flag(payload: dict[str, Any], key: str, *, nested: dict[str, Any]) -> Any:
    """Read a provenance flag from the report, then from the embedded run."""
    if key in payload:
        return payload[key]
    return nested.get(key)


def read_baseline_provenance(payload: dict[str, Any]) -> tuple[bool, bool]:
    """Return ``(measured, seed)`` for a baseline file.

    A bare ``EvalRun`` carries no provenance and is therefore not measured:
    an unprovenanced file must never authorize a measured pass. A report-shaped
    baseline keeps its flags at the top level and its run under ``run``.
    """
    nested = payload.get("run")
    run_payload = nested if isinstance(nested, dict) else {}
    seed = _flag(payload, "seed", nested=run_payload) is True
    measured = _flag(payload, "measured", nested=run_payload) is True and not seed
    return measured, seed


def write_report(
    path: Path,
    run: EvalRun,
    diff: RunDiff,
    decision: GateDecision,
    *,
    judge_mode: str = "http",
    adapter_mode: str = "http",
    baseline_measured: bool = True,
    baseline_seed: bool = False,
    seed: bool = False,
    measured: bool | None = None,
) -> None:
    """Write run, diff and decision as JSON for CI and the scorecard.

    ``generated_at`` comes from the local clock only. ``judge_mode`` records
    whether generation scores came from the real HTTP judge or the fake
    in-process judge; ``adapter_mode`` records whether the target was a real
    RAG app, the authored demo app or the offline stub. ``baseline_measured``
    and ``baseline_seed`` record what the comparison was made against.

    ``synthetic`` is true whenever *either* side is not a real measurement, so
    a run compared against the unmeasured zero seed can never claim to be a
    measured result. ``measured`` is the explicit inverse, unless a caller
    overrides it; an explicit override still cannot make a synthetic report
    look measured.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    baseline_seed = bool(baseline_seed)
    baseline_measured = bool(baseline_measured) and not baseline_seed
    synthetic = (
        judge_mode != "http"
        or adapter_mode != "http"
        or baseline_seed
        or not baseline_measured
        or bool(seed)
    )
    resolved_measured = (not synthetic) if measured is None else bool(measured) and not synthetic
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "judge_mode": judge_mode,
        "adapter_mode": adapter_mode,
        "synthetic": synthetic,
        "measured": resolved_measured,
        "seed": bool(seed),
        "baseline_measured": baseline_measured,
        "baseline_seed": baseline_seed,
        "run": run.model_dump(mode="json"),
        "diff": diff.model_dump(mode="json"),
        "decision": decision.model_dump(mode="json"),
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
