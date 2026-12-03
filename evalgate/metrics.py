"""Retrieval metrics (pure) and judge-backed generation metrics (fail-closed)."""

from __future__ import annotations

from evalgate.adapters import RetrievedChunk
from evalgate.judge import Judge, clamp_score
from evalgate.schemas import GoldenCase


def recall_at_k(expected: list[str], retrieved: list[str], k: int) -> float:
    """Fraction of expected chunk ids found in the first ``k`` retrieved chunks.

    Duplicate ids count once. Retrievals shorter than ``k`` are scored over the
    chunks actually available; an empty expectation scores 0.0 (fail closed).
    """
    if not expected:
        return 0.0

    relevant = set(expected)
    top_k = retrieved[: max(k, 0)]
    return len(relevant.intersection(top_k)) / len(relevant)


def mrr(expected: list[str], retrieved: list[str]) -> float:
    """Reciprocal rank of the first relevant chunk in the retrieved list.

    Standard information-retrieval MRR: any id in ``expected`` is relevant, and
    the score is 1/rank (rank is 1-based) of the earliest relevant result.
    Duplicate retrieved ids are irrelevant because scoring stops at the first
    match. Returns 0.0 when no expected chunk was retrieved.
    """
    relevant = set(expected)
    for rank, chunk_id in enumerate(retrieved, start=1):
        if chunk_id in relevant:
            return 1.0 / rank
    return 0.0


def faithfulness(
    case: GoldenCase, answer: str, chunks: list[RetrievedChunk], judge: Judge
) -> float:
    """Judge whether ``answer`` is supported by ``chunks``, clamped to [0, 1].

    Judge failures propagate: an unavailable judge never yields a score.
    """
    return clamp_score(judge.score_faithfulness(case.question, answer, chunks))


def answer_relevancy(case: GoldenCase, answer: str, judge: Judge) -> float:
    """Judge whether ``answer`` addresses the case question, clamped to [0, 1]."""
    return clamp_score(judge.score_relevancy(case.question, answer))
