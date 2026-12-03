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
    """Reciprocal rank of the highest-priority expected chunk that was retrieved.

    Expected ids are ordered by importance: the first id from ``expected`` that
    appears in ``retrieved`` determines the score (1/rank, rank is 1-based).
    Duplicate retrieved ids use their first occurrence. Returns 0.0 when no
    expected chunk was retrieved.
    """
    ranks: dict[str, int] = {}
    for rank, chunk_id in enumerate(retrieved, start=1):
        ranks.setdefault(chunk_id, rank)

    for chunk_id in expected:
        if chunk_id in ranks:
            return 1.0 / ranks[chunk_id]
    return 0.0
