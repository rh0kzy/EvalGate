"""Fail-closed regression gate: signed deltas, exact thresholds, missing inputs."""

from pathlib import Path

import pytest

from evalgate.core import EvalRun
from evalgate.gate import GATE_METRICS, compare_runs, decide_gate, load_thresholds

THRESHOLDS_PATH = Path(__file__).resolve().parents[1] / "config" / "thresholds.yaml"


@pytest.fixture
def baseline():
    return EvalRun(
        id="baseline-1",
        git_sha="aaa111",
        case_version="v1",
        metrics={name: 0.9 for name in GATE_METRICS},
        per_case=[],
    )


@pytest.fixture
def thresholds():
    return load_thresholds(THRESHOLDS_PATH)


def test_regression_over_threshold_blocks(baseline, thresholds):
    candidate = baseline.model_copy(
        update={
            "metrics": {
                **baseline.metrics,
                "retrieval_recall_at_5": baseline.metrics["retrieval_recall_at_5"] - 0.06,
            }
        }
    )
    assert decide_gate(compare_runs(baseline, candidate), thresholds).passed is False


def test_small_regression_passes(baseline, thresholds):
    candidate = baseline.model_copy(
        update={
            "metrics": {
                **baseline.metrics,
                "retrieval_recall_at_5": baseline.metrics["retrieval_recall_at_5"] - 0.04,
            }
        }
    )
    assert decide_gate(compare_runs(baseline, candidate), thresholds).passed is True


def test_missing_metric_fails_closed(baseline, thresholds):
    candidate = baseline.model_copy(update={"metrics": {"retrieval_recall_at_5": 0.8}})
    decision = decide_gate(compare_runs(baseline, candidate), thresholds)
    assert decision.passed is False and any("missing" in r for r in decision.reasons)


def test_missing_baseline_fails_closed(thresholds):
    decision = decide_gate(compare_runs(None, None), thresholds)
    assert decision.passed is False and any("baseline" in r for r in decision.reasons)


def test_missing_candidate_fails_closed(baseline, thresholds):
    decision = decide_gate(compare_runs(baseline, None), thresholds)
    assert decision.passed is False and any("candidate" in r for r in decision.reasons)


def test_missing_baseline_metric_fails_closed(baseline, thresholds):
    incomplete = baseline.model_copy(
        update={"metrics": {k: v for k, v in baseline.metrics.items() if k != "faithfulness"}}
    )
    decision = decide_gate(compare_runs(incomplete, baseline), thresholds)
    reasons = " ".join(decision.reasons)
    assert decision.passed is False
    assert "missing" in reasons and "baseline" in reasons and "faithfulness" in reasons


def test_compare_runs_returns_signed_deltas_for_exactly_gate_metrics(baseline):
    candidate = baseline.model_copy(
        update={
            "metrics": {
                **baseline.metrics,
                "retrieval_recall_at_5": 0.83,
                "faithfulness": 0.92,
                "answer_relevancy": 0.89,
                "mrr": 0.1,
            }
        }
    )
    diff = compare_runs(baseline, candidate)
    assert diff.baseline_id == baseline.id and diff.candidate_id == candidate.id
    assert diff.reasons == []
    assert diff.deltas == {
        "retrieval_recall_at_5": pytest.approx(-0.07),
        "faithfulness": pytest.approx(0.02),
        "answer_relevancy": pytest.approx(-0.01),
    }


def test_threshold_boundary_passes(baseline, thresholds):
    candidate = baseline.model_copy(
        update={
            "metrics": {
                **baseline.metrics,
                "retrieval_recall_at_5": baseline.metrics["retrieval_recall_at_5"] - 0.05,
            }
        }
    )
    assert decide_gate(compare_runs(baseline, candidate), thresholds).passed is True


def test_every_violation_is_collected(baseline, thresholds):
    candidate = baseline.model_copy(
        update={"metrics": {name: value - 0.1 for name, value in baseline.metrics.items()}}
    )
    decision = decide_gate(compare_runs(baseline, candidate), thresholds)
    assert decision.passed is False
    assert all(any(name in reason for reason in decision.reasons) for name in GATE_METRICS)


def test_non_finite_metric_fails_closed(baseline, thresholds):
    candidate = baseline.model_copy(
        update={"metrics": {**baseline.metrics, "faithfulness": float("nan")}}
    )
    decision = decide_gate(compare_runs(baseline, candidate), thresholds)
    assert decision.passed is False and any("faithfulness" in r for r in decision.reasons)


def test_missing_thresholds_fail_closed(baseline):
    decision = decide_gate(compare_runs(baseline, baseline), None)
    assert decision.passed is False and any("threshold" in r for r in decision.reasons)


def test_thresholds_file_uses_exact_constraints():
    thresholds = load_thresholds(THRESHOLDS_PATH)
    assert thresholds.retrieval_recall_at_5 == 0.05
    assert thresholds.faithfulness == 0.03
    assert thresholds.answer_relevancy == 0.03


@pytest.mark.parametrize(
    "body, expected",
    [
        ("faithfulness: 0.03\nanswer_relevancy: 0.03\n", "retrieval_recall_at_5"),
        ("retrieval_recall_at_5: -0.05\nfaithfulness: 0.03\nanswer_relevancy: 0.03\n", "threshold"),
        ("retrieval_recall_at_5: nope\nfaithfulness: 0.03\nanswer_relevancy: 0.03\n", "threshold"),
    ],
)
def test_load_thresholds_rejects_invalid_files(tmp_path, body, expected):
    path = tmp_path / "thresholds.yaml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=expected):
        load_thresholds(path)


def test_load_thresholds_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError, match="thresholds file not found"):
        load_thresholds(tmp_path / "absent.yaml")
