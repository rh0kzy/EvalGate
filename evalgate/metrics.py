"""Pure, deterministic retrieval metrics. No I/O and no hidden state."""

from __future__ import annotations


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
