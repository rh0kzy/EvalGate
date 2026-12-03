"""Versioned golden case schema and its JSONL loader."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel


class GoldenCase(BaseModel):
    """One answerable question with the evidence and answer expected from a RAG app."""

    id: str
    question: str
    expected_answer: str
    expected_chunk_ids: list[str]
    source: str
    rights: str


class CaseSet(BaseModel):
    """A versioned golden set; ``version`` is the JSONL file stem (e.g. ``v1``)."""

    version: str
    cases: list[GoldenCase]


def load_cases(path: Path) -> CaseSet:
    """Load one golden case per JSONL line.

    A missing or empty file is an explicit error, never a silent zero-case pass.
    Blank lines are ignored; malformed lines raise ``ValueError`` with the line
    number, and Pydantic validates every case's required fields.
    """
    file = Path(path)
    if not file.is_file():
        raise FileNotFoundError(f"golden case file not found: {file}")

    cases: list[GoldenCase] = []
    for line_number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON in {file} at line {line_number}: {exc}") from exc
        cases.append(GoldenCase.model_validate(payload))

    if not cases:
        raise ValueError(f"golden case file contains no cases: {file}")

    return CaseSet(version=file.stem, cases=cases)
