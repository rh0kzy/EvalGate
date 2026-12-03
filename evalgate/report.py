"""Machine-readable gate report: one local timestamp, no vendor timestamps."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from evalgate.core import EvalRun
from evalgate.schemas import GateDecision, RunDiff


def write_report(
    path: Path,
    run: EvalRun,
    diff: RunDiff,
    decision: GateDecision,
    *,
    judge_mode: str = "http",
) -> None:
    """Write run, diff and decision as JSON for CI and the scorecard.

    ``generated_at`` comes from the local clock only. ``judge_mode`` records
    whether generation scores came from the real HTTP judge or from the fake
    in-process judge, so a demo run can never masquerade as a measurement.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(),
        "judge_mode": judge_mode,
        "run": run.model_dump(mode="json"),
        "diff": diff.model_dump(mode="json"),
        "decision": decision.model_dump(mode="json"),
    }
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
