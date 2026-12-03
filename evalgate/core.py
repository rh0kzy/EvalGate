"""Eval runner: deterministic, per-case evaluation of a RAG adapter."""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable

from pydantic import BaseModel

from evalgate.adapters import RagAdapter, RetrievedChunk
from evalgate.metrics import mrr, recall_at_k
from evalgate.schemas import CaseSet, GoldenCase


class EvalRun(BaseModel):
    """One immutable run record shared by the gate, CLI and storage API."""

    id: str
    git_sha: str
    case_version: str
    metrics: dict[str, float]
    per_case: list[dict]


# Additional metrics (e.g. judge-backed generation metrics) can be registered
# here by later stages without changing run_eval's iteration logic.
MetricComputer = Callable[[GoldenCase, str, list[RetrievedChunk]], float]


def _recall_at_5(case: GoldenCase, _answer: str, chunks: list[RetrievedChunk]) -> float:
    return recall_at_k(case.expected_chunk_ids, [chunk.id for chunk in chunks], 5)


def _mrr(case: GoldenCase, _answer: str, chunks: list[RetrievedChunk]) -> float:
    return mrr(case.expected_chunk_ids, [chunk.id for chunk in chunks])


_METRIC_COMPUTERS: dict[str, MetricComputer] = {
    "retrieval_recall_at_5": _recall_at_5,
    "mrr": _mrr,
}


def register_metric(name: str, computer: MetricComputer) -> None:
    """Make ``name`` available to ``run_eval`` for subsequent cases/runs."""
    _METRIC_COMPUTERS[name] = computer


def run_eval(cases: CaseSet, adapter: RagAdapter, metrics: list[str]) -> EvalRun:
    """Retrieve and generate once per case, then average each requested metric.

    Unknown metric names fail before any adapter call. An empty case set fails
    closed instead of producing misleading zero-valued averages.
    """
    computers: dict[str, MetricComputer] = {}
    for name in metrics:
        if name not in _METRIC_COMPUTERS:
            raise ValueError(f"unknown metric: {name}")
        computers[name] = _METRIC_COMPUTERS[name]
    if not cases.cases:
        raise ValueError("no cases to evaluate")

    totals = {name: 0.0 for name in computers}
    per_case: list[dict] = []
    for case in cases.cases:
        chunks = adapter.retrieve(case.question)
        answer = adapter.generate(case.question, chunks)
        scores = {
            name: computer(case, answer, chunks)
            for name, computer in computers.items()
        }
        for name, score in scores.items():
            totals[name] += score
        per_case.append(
            {
                "case_id": case.id,
                "question": case.question,
                "answer": answer,
                "retrieved_chunk_ids": [chunk.id for chunk in chunks],
                **scores,
            }
        )

    return EvalRun(
        id=str(uuid.uuid4()),
        git_sha=os.getenv("GIT_SHA") or "unknown",
        case_version=cases.version,
        metrics={name: total / len(cases.cases) for name, total in totals.items()},
        per_case=per_case,
    )
