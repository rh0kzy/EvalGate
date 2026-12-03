import uuid

import pytest

from evalgate.adapters import DeterministicStubAdapter, HttpRagAdapter, RetrievedChunk
from evalgate.core import configure_judge_metrics, register_metric, run_eval
from evalgate.judge import FakeJudge
from evalgate.schemas import CaseSet, GoldenCase


@pytest.fixture
def cases():
    return CaseSet(
        version="v1",
        cases=[
            GoldenCase(
                id="c-1",
                question="Q1?",
                expected_answer="A1",
                expected_chunk_ids=["k1", "k2"],
                source="internal",
                rights="cleared",
            ),
            GoldenCase(
                id="c-2",
                question="Q2?",
                expected_answer="A2",
                expected_chunk_ids=["k3"],
                source="internal",
                rights="cleared",
            ),
        ],
    )


def test_run_eval_produces_retrieval_metrics(cases):
    run = run_eval(cases, DeterministicStubAdapter(cases), ["retrieval_recall_at_5", "mrr"])
    assert 0.0 <= run.metrics["retrieval_recall_at_5"] <= 1.0
    assert len(run.per_case) == len(cases.cases)


def test_run_eval_rejects_unknown_metric(cases):
    with pytest.raises(ValueError, match="unknown metric"):
        run_eval(cases, DeterministicStubAdapter(cases), ["not_a_metric"])


def test_run_eval_returns_judge_metrics(cases):
    judge = FakeJudge(0.9, 0.8)
    configure_judge_metrics(judge)
    run = run_eval(cases, DeterministicStubAdapter(cases), ["faithfulness", "answer_relevancy"])
    assert run.metrics["faithfulness"] == judge.faithfulness
    assert run.metrics["answer_relevancy"] == judge.relevancy
    assert all(
        entry["faithfulness"] == 0.9 and entry["answer_relevancy"] == 0.8
        for entry in run.per_case
    )


def test_register_metric_rejects_reserved_per_case_keys():
    with pytest.raises(ValueError, match="reserved per_case key"):
        register_metric("case_id", lambda *_args: 0.0)


def test_stub_adapter_returns_expected_evidence_and_answer(cases):
    adapter = DeterministicStubAdapter(cases)
    case = cases.cases[0]
    chunks = adapter.retrieve(case.question)
    assert [chunk.id for chunk in chunks] == case.expected_chunk_ids
    assert all(isinstance(chunk, RetrievedChunk) and chunk.score == 1.0 for chunk in chunks)
    assert adapter.generate(case.question, chunks) == case.expected_answer


def test_run_eval_uses_per_case_scores_and_run_metadata(cases, monkeypatch):
    monkeypatch.setenv("GIT_SHA", "abc123")
    run = run_eval(cases, DeterministicStubAdapter(cases), ["retrieval_recall_at_5", "mrr"])
    assert uuid.UUID(run.id)
    assert run.git_sha == "abc123"
    assert run.case_version == "v1"
    assert run.metrics == {"retrieval_recall_at_5": 1.0, "mrr": 1.0}
    assert [entry["case_id"] for entry in run.per_case] == [case.id for case in cases.cases]
    assert all(entry["mrr"] == 1.0 and entry["answer"] for entry in run.per_case)


def test_run_eval_git_sha_defaults_to_unknown(cases, monkeypatch):
    monkeypatch.delenv("GIT_SHA", raising=False)
    run = run_eval(cases, DeterministicStubAdapter(cases), ["mrr"])
    assert run.git_sha == "unknown"


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_http_adapter_posts_once_per_call_with_timeout_and_auth(cases, monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append((url, json, headers, timeout))
        if url.endswith("/retrieve"):
            return _FakeResponse([{"id": "k1", "text": "evidence", "score": 0.75}])
        return _FakeResponse({"answer": "A1"})

    monkeypatch.setattr("evalgate.adapters.httpx.post", fake_post)
    adapter = HttpRagAdapter("https://rag.example/api/", api_key="test-key")
    chunks = adapter.retrieve("Q1?")
    assert chunks == [RetrievedChunk(id="k1", text="evidence", score=0.75)]
    assert adapter.generate("Q1?", chunks) == "A1"
    assert calls == [
        (
            "https://rag.example/api/retrieve",
            {"question": "Q1?"},
            {"Authorization": "Bearer test-key"},
            10.0,
        ),
        (
            "https://rag.example/api/generate",
            {
                "question": "Q1?",
                "chunks": [{"id": "k1", "text": "evidence", "score": 0.75}],
            },
            {"Authorization": "Bearer test-key"},
            10.0,
        ),
    ]


def test_http_adapter_without_api_key_omits_auth_header(monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append(headers)
        return _FakeResponse([])

    monkeypatch.setattr("evalgate.adapters.httpx.post", fake_post)
    adapter = HttpRagAdapter("https://rag.example/api", api_key=None)
    assert adapter.retrieve("Q1?") == []
    assert calls == [{}]
