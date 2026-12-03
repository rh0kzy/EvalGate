import pytest

from evalgate.metrics import mrr, recall_at_k
from evalgate.schemas import load_cases


def test_recall_at_k_counts_relevant_in_top_k():
    assert recall_at_k(["c1", "c3"], ["c2", "c3", "c4"], 3) == 0.5


def test_mrr_uses_first_relevant_rank():
    assert round(mrr(["c1", "c3"], ["c2", "c3", "c1"]), 3) == 0.333


def test_recall_at_k_with_short_retrieval():
    assert recall_at_k(["c1", "c3"], ["c3"], 5) == 0.5


def test_load_cases_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_cases(tmp_path / "nope.jsonl")
