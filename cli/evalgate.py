"""EvalGate CLI: run the gate and emit a machine-readable report."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

import httpx
import typer
from click.core import ParameterSource

from evalgate.adapters import DeterministicStubAdapter, HttpRagAdapter, RagAdapter
from evalgate.core import EvalRun, configure_judge_metrics, run_eval
from evalgate.gate import (
    DEFAULT_THRESHOLDS_PATH,
    GATE_METRICS,
    compare_runs,
    decide_gate,
    load_thresholds,
)
from evalgate.judge import FakeJudge, HttpJudge, Judge, JudgeUnavailable
from evalgate.report import read_baseline_provenance, write_report
from evalgate.schemas import CaseSet, GateDecision, load_cases

JUDGE_API_KEY_ENV = "EVALGATE_JUDGE_API_KEY"
ADAPTER_API_KEY_ENV = "EVALGATE_ADAPTER_API_KEY"

app = typer.Typer(
    name="evalgate",
    help="RAG regression gate: versioned golden cases, explicit thresholds, fail-closed decisions.",
)


@app.callback()
def main() -> None:
    """EvalGate command line interface."""


def _build_judge(mode: str) -> Judge:
    """Build the selected judge; a missing config fails closed."""
    if mode == "fake":
        return FakeJudge(faithfulness=1.0, relevancy=1.0)
    return HttpJudge(api_key=os.getenv(JUDGE_API_KEY_ENV))


def _build_adapter(
    adapter: str, cases: CaseSet, base_url: str | None
) -> RagAdapter:
    if adapter == "stub":
        return DeterministicStubAdapter(cases)
    if not base_url:
        raise ValueError("--base-url is required with --adapter http")
    return HttpRagAdapter(base_url, api_key=os.getenv(ADAPTER_API_KEY_ENV))


@app.command("run")
def run(
    ctx: typer.Context,
    cases: Path = typer.Option(..., "--cases", help="Golden cases JSONL file."),
    baseline: Path = typer.Option(..., "--baseline", help="Baseline EvalRun JSON file."),
    out: Path = typer.Option(..., "--out", help="JSON report to write."),
    adapter: Literal["stub", "http"] = typer.Option(
        "http", "--adapter", help="RAG app source: http (real) or stub (offline demo)."
    ),
    base_url: str | None = typer.Option(
        None, "--base-url", help="Base URL of the RAG app for --adapter http."
    ),
    judge: Literal["fake", "http"] = typer.Option(
        "http",
        "--judge",
        help="Judge backend: http (default) or fake (tests/demo only). "
        "The stub adapter selects fake unless --judge is explicit.",
    ),
    adapter_mode: Literal["http", "demo"] = typer.Option(
        "http",
        "--adapter-mode",
        help="Label the HTTP target: demo for the authored offline demo app, "
        "http for a real RAG app. Demo reports are marked synthetic.",
    ),
    thresholds: Path = typer.Option(
        DEFAULT_THRESHOLDS_PATH,
        "--thresholds",
        help="Thresholds YAML file (default: config/thresholds.yaml).",
    ),
) -> None:
    """Evaluate the golden set and block on a regression or a broken input."""
    judge_mode = judge
    judge_source = ctx.get_parameter_source("judge")
    if (
        judge_source is not None
        and judge_source.name == ParameterSource.DEFAULT.name
        and adapter == "stub"
    ):
        judge_mode = "fake"
    if judge_mode == "fake" or adapter == "stub":
        typer.echo(
            "WARNING: fake judge / stub adapter mode is for local tests and demos "
            "only; its scores are synthetic, not a real measurement.",
            err=True,
        )

    try:
        judge_instance = _build_judge(judge_mode)
        configure_judge_metrics(judge_instance)
        caseset = load_cases(cases)
        if not baseline.is_file():
            raise ValueError(f"baseline file not found: {baseline}")
        baseline_payload: dict[str, Any] = json.loads(
            baseline.read_text(encoding="utf-8")
        )
        run_payload = baseline_payload.get("run", baseline_payload)
        if not isinstance(run_payload, dict):
            raise ValueError(f"baseline file has no run object: {baseline}")
        baseline_run = EvalRun.model_validate(run_payload)
        baseline_measured, baseline_seed = read_baseline_provenance(baseline_payload)
        thresholds_config = load_thresholds(thresholds)
        adapter_instance = _build_adapter(adapter, caseset, base_url)
        candidate = run_eval(caseset, adapter_instance, list(GATE_METRICS))
        diff = compare_runs(baseline_run, candidate)
        decision = decide_gate(diff, thresholds_config)
        # A measured (http judge + real http adapter) run must never be
        # presented as a pass when the baseline is the unmeasured zero seed or
        # otherwise lacks provenance. Synthetic demos may still exercise the
        # gate, but their report explicitly says synthetic/measured: false.
        if (
            judge_mode == "http"
            and adapter == "http"
            and not baseline_measured
        ):
            decision = GateDecision(
                passed=False,
                reasons=[
                    *decision.reasons,
                    "baseline is not measured (seed or unprovenanced); "
                    "refusing a measured pass",
                ],
            )
        resolved_adapter_mode = "stub" if adapter == "stub" else adapter_mode
        write_report(
            out,
            candidate,
            diff,
            decision,
            judge_mode=judge_mode,
            adapter_mode=resolved_adapter_mode,
            baseline_measured=baseline_measured,
            baseline_seed=baseline_seed,
        )
    except (OSError, ValueError, JudgeUnavailable, httpx.HTTPError) as exc:
        typer.echo(f"configuration error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if not decision.passed:
        for reason in decision.reasons:
            typer.echo(f"gate blocked: {reason}", err=True)
        raise typer.Exit(code=1)

    typer.echo(f"gate passed; report written to {out}")


@app.command("baseline")
def baseline(
    cases: Path = typer.Option(..., "--cases", help="Golden cases JSONL file."),
    out: Path = typer.Option(
        ..., "--out", help="Measured baseline report to write (upload as baseline.json)."
    ),
    thresholds: Path = typer.Option(
        DEFAULT_THRESHOLDS_PATH,
        "--thresholds",
        help="Thresholds YAML file (default: config/thresholds.yaml).",
    ),
    base_url: str | None = typer.Option(
        None,
        "--base-url",
        help="Base URL of the real RAG app (default: EVALGATE_BASE_URL).",
    ),
) -> None:
    """Produce a trusted baseline with the real HTTP judge and RAG app.

    There is deliberately no fake judge or stub adapter option: a baseline
    produced by this command is marked measured=true, synthetic=false and seed=false.
    The judge key is read from the environment (a GitHub secret in CI) and is
    never accepted as an argument or printed.
    """
    if not os.getenv(JUDGE_API_KEY_ENV):
        typer.echo(
            f"configuration error: judge API key is missing: set {JUDGE_API_KEY_ENV}",
            err=True,
        )
        raise typer.Exit(code=2)
    resolved_base_url = base_url or os.getenv("EVALGATE_BASE_URL")
    if not resolved_base_url:
        typer.echo(
            "configuration error: --base-url or EVALGATE_BASE_URL is required",
            err=True,
        )
        raise typer.Exit(code=2)

    try:
        judge_instance = _build_judge("http")
        configure_judge_metrics(judge_instance)
        caseset = load_cases(cases)
        thresholds_config = load_thresholds(thresholds)
        adapter_instance = _build_adapter("http", caseset, resolved_base_url)
        measured_run = run_eval(caseset, adapter_instance, list(GATE_METRICS))
        diff = compare_runs(measured_run, measured_run)
        decision = decide_gate(diff, thresholds_config)
        write_report(
            out,
            measured_run,
            diff,
            decision,
            judge_mode="http",
            adapter_mode="http",
            baseline_measured=True,
            baseline_seed=False,
            seed=False,
            measured=True,
        )
    except (OSError, ValueError, JudgeUnavailable, httpx.HTTPError) as exc:
        typer.echo(f"configuration error: {exc}", err=True)
        raise typer.Exit(code=2) from exc

    if not decision.passed:
        for reason in decision.reasons:
            typer.echo(f"gate blocked: {reason}", err=True)
        raise typer.Exit(code=1)

    typer.echo(
        f"measured baseline written to {out}; upload it as artifact baseline.json"
    )


if __name__ == "__main__":
    app()
