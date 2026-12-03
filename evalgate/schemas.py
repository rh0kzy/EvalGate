"""Versioned golden case schema and its JSONL loader."""

from __future__ import annotations

import json
import math
from pathlib import Path

from pydantic import BaseModel, field_validator


class GoldenCase(BaseModel):
    """One answerable question with the evidence and answer expected from a RAG app."""

    id: str
    question: str
    expected_answer: str
    expected_chunk_ids: list[str]
    source: str
    rights: str
    synthetic: bool = False


class CaseSet(BaseModel):
    """A versioned golden set; ``version`` is the JSONL file stem (e.g. ``v1``)."""

    version: str
    cases: list[GoldenCase]


def load_cases(path: Path) -> CaseSet:
    """Load one golden case per JSONL line.

    A missing or empty file is an explicit error, never a silent zero-case pass.
    Blank lines and '#' header/comment lines are ignored so a JSONL file can
    declare its synthetic origin and rights; malformed lines raise ``ValueError``
    with the line number, and Pydantic validates every case's required fields.
    """
    file = Path(path)
    if not file.is_file():
        raise FileNotFoundError(f"golden case file not found: {file}")

    cases: list[GoldenCase] = []
    for line_number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {file} at line {line_number}: {exc}") from exc
        cases.append(GoldenCase.model_validate(payload))

    if not cases:
        raise ValueError(f"golden case file contains no cases: {file}")

    return CaseSet(version=file.stem, cases=cases)


class Thresholds(BaseModel):
    """Maximum allowed score drop (baseline - candidate) per gate metric."""

    retrieval_recall_at_5: float
    faithfulness: float
    answer_relevancy: float

    @field_validator("*")
    @classmethod
    def _finite_non_negative(cls, value: float) -> float:
        if isinstance(value, bool) or not math.isfinite(value) or value < 0:
            raise ValueError("threshold must be a finite, non-negative number")
        return value


class RunDiff(BaseModel):
    """Signed deltas (candidate - baseline) plus reasons the diff is unusable."""

    baseline_id: str
    candidate_id: str
    deltas: dict[str, float]
    reasons: list[str]


class GateDecision(BaseModel):
    """Fail-closed verdict: ``passed`` is true only when there are no reasons."""

    passed: bool
    reasons: list[str]
