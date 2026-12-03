import json

import httpx
import pytest

from evalgate.adapters import RetrievedChunk
from evalgate.judge import FakeJudge, HttpJudge, JudgeUnavailable
from evalgate.metrics import answer_relevancy, faithfulness
from evalgate.schemas import GoldenCase


@pytest.fixture
def case():
    return GoldenCase(
        id="c-1",
        question="Q1?",
        expected_answer="A1",
        expected_chunk_ids=["k1"],
        source="internal",
        rights="cleared",
    )


class _FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


# The three tests mandated by the task brief (verbatim).
def test_fake_judge_scores_are_used(case):
    assert faithfulness(case, "answer", [RetrievedChunk("c1", "t", 1.0)], FakeJudge(0.9, 0.8)) == 0.9


def test_judge_unavailable_fails_closed(case):
    with pytest.raises(JudgeUnavailable):
        faithfulness(case, "answer", [], HttpJudge(model="m", api_key=None))


def test_judge_scores_are_stable(case):
    judge = FakeJudge(0.87, 0.79)
    assert faithfulness(case, "answer", [], judge) == faithfulness(case, "answer", [], judge)


def test_answer_relevancy_uses_judge_score(case):
    assert answer_relevancy(case, "answer", FakeJudge(0.9, 0.8)) == 0.8


def test_metrics_clamp_judge_scores(case):
    assert faithfulness(case, "answer", [], FakeJudge(1.7, 0.8)) == 1.0
    assert faithfulness(case, "answer", [], FakeJudge(-0.2, 0.8)) == 0.0
    assert answer_relevancy(case, "answer", FakeJudge(0.9, 1.4)) == 1.0
    assert answer_relevancy(case, "answer", FakeJudge(0.9, -0.1)) == 0.0


def test_metrics_pass_golden_question_to_judge(case):
    class RecordingJudge:
        def __init__(self):
            self.calls = []

        def score_faithfulness(self, question, answer, chunks):
            self.calls.append(("faithfulness", question, answer, chunks))
            return 0.5

        def score_relevancy(self, question, answer):
            self.calls.append(("relevancy", question, answer))
            return 0.5

    judge = RecordingJudge()
    chunks = [RetrievedChunk("c1", "t", 1.0)]
    faithfulness(case, "answer", chunks, judge)
    answer_relevancy(case, "answer", judge)
    assert judge.calls == [
        ("faithfulness", "Q1?", "answer", chunks),
        ("relevancy", "Q1?", "answer"),
    ]


def test_judge_unavailable_propagates_through_metrics(case):
    class BrokenJudge:
        def score_faithfulness(self, question, answer, chunks):
            raise JudgeUnavailable("judge down")

        def score_relevancy(self, question, answer):
            raise JudgeUnavailable("judge down")

    with pytest.raises(JudgeUnavailable):
        faithfulness(case, "answer", [], BrokenJudge())
    with pytest.raises(JudgeUnavailable):
        answer_relevancy(case, "answer", BrokenJudge())


def test_http_judge_reads_model_from_env(monkeypatch):
    monkeypatch.setenv("EVALGATE_JUDGE_MODEL", "env-model")
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append((url, json, headers, timeout))
        return _FakeResponse({"score": 0.75})

    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    judge = HttpJudge(api_key="test-key")
    assert judge.score_relevancy("Q?", "A") == 0.75
    assert calls[0][1]["model"] == "env-model"


def test_http_judge_posts_pinned_model_temperature_and_auth(monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append((url, json, headers, timeout))
        return _FakeResponse({"score": 0.75})

    monkeypatch.delenv("EVALGATE_JUDGE_SEED", raising=False)
    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    judge = HttpJudge(model="judge-model", api_key="test-key")
    chunks = [RetrievedChunk("c1", "evidence text", 1.0)]
    assert judge.score_faithfulness("Q?", "A", chunks) == 0.75
    assert judge.score_relevancy("Q?", "A") == 0.75

    assert len(calls) == 2
    for _url, payload, headers, timeout in calls:
        assert payload["model"] == "judge-model"
        assert payload["temperature"] == 0
        assert "seed" not in payload
        assert headers["Authorization"] == "Bearer test-key"
        assert headers["User-Agent"] == "evalgate/1.0"
        assert headers["x-opencode-session"] == judge.session_id
        assert headers["x-opencode-session"].startswith("evalgate-")
        assert timeout == pytest.approx(30.0)
        prompt = payload["messages"][0]["content"]
        assert "Q?" in prompt and "A" in prompt
    assert "evidence text" in calls[0][1]["messages"][0]["content"]
    assert "evidence text" not in calls[1][1]["messages"][0]["content"]


def test_http_judge_seed_is_opt_in(monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append(json)
        return _FakeResponse({"score": 0.5})

    monkeypatch.setenv("EVALGATE_JUDGE_SEED", "42")
    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    HttpJudge(model="judge-model", api_key="test-key").score_relevancy("Q?", "A")
    assert calls[0]["seed"] == 42


def test_http_judge_session_id_from_env_is_stable(monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append(headers)
        return _FakeResponse({"score": 0.5})

    monkeypatch.setenv("EVALGATE_JUDGE_SESSION_ID", "ses_evalgate_fixed")
    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    judge = HttpJudge(model="judge-model", api_key="test-key")
    judge.score_relevancy("Q1?", "A1")
    judge.score_relevancy("Q2?", "A2")
    assert [h["x-opencode-session"] for h in calls] == ["ses_evalgate_fixed"] * 2


def test_http_judge_timeout_is_overridable(monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append(timeout)
        return _FakeResponse({"score": 0.5})

    monkeypatch.setenv("EVALGATE_JUDGE_TIMEOUT", "45")
    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    HttpJudge(model="judge-model", api_key="test-key").score_relevancy("Q?", "A")
    assert calls == [45.0]


def test_http_judge_fails_closed_when_model_missing(monkeypatch):
    monkeypatch.delenv("EVALGATE_JUDGE_MODEL", raising=False)
    with pytest.raises(JudgeUnavailable, match="model"):
        HttpJudge(model=None, api_key="test-key")


def test_http_judge_fails_closed_when_api_key_missing(monkeypatch):
    with pytest.raises(JudgeUnavailable, match="API key"):
        HttpJudge(model="judge-model", api_key=None)
    with pytest.raises(JudgeUnavailable, match="API key"):
        HttpJudge(model="judge-model", api_key="")


def test_http_judge_fails_closed_on_http_error(monkeypatch):
    def fake_post(*args, **kwargs):
        raise httpx.ConnectError("network down")

    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    judge = HttpJudge(model="judge-model", api_key="test-key")
    with pytest.raises(JudgeUnavailable, match="HTTP call failed"):
        judge.score_relevancy("Q?", "A")


def test_http_judge_fails_closed_on_invalid_score(monkeypatch):
    monkeypatch.setattr(
        "evalgate.judge.httpx.post",
        lambda *args, **kwargs: _FakeResponse({"score": "not-a-number"}),
    )
    judge = HttpJudge(model="judge-model", api_key="test-key")
    with pytest.raises(JudgeUnavailable):
        judge.score_relevancy("Q?", "A")


def test_http_judge_caches_identical_prompts_and_clamps(monkeypatch):
    calls = []

    def fake_post(url, *, json, headers, timeout):
        calls.append(json)
        return _FakeResponse({"score": 1.7})

    monkeypatch.setattr("evalgate.judge.httpx.post", fake_post)
    judge = HttpJudge(model="judge-model", api_key="test-key")
    chunks = [RetrievedChunk("c1", "t", 1.0)]
    assert judge.score_faithfulness("Q?", "A", chunks) == 1.0
    assert judge.score_faithfulness("Q?", "A", chunks) == 1.0
    assert len(calls) == 1
    assert judge.score_faithfulness("Q?", "A different", chunks) == 1.0
    assert len(calls) == 2
    assert "Answer: A\n" in calls[0]["messages"][0]["content"]
    assert "Answer: A different\n" in calls[1]["messages"][0]["content"]


# Fix round 1: lock down the fail-closed paths claimed in the task report.
def test_http_judge_fails_closed_on_non_2xx_status(monkeypatch):
    request = httpx.Request("POST", "https://judge.test/chat/completions")
    response = httpx.Response(500, request=request, json={"score": 0.9})
    monkeypatch.setattr("evalgate.judge.httpx.post", lambda *args, **kwargs: response)

    judge = HttpJudge(model="judge-model", api_key="test-key")
    with pytest.raises(JudgeUnavailable, match="HTTP call failed"):
        judge.score_relevancy("Q?", "A")


def test_http_judge_fails_closed_on_invalid_json(monkeypatch):
    class InvalidJsonResponse:
        def raise_for_status(self):
            return None

        def json(self):
            raise json.JSONDecodeError("Expecting value", "not json", 0)

    monkeypatch.setattr(
        "evalgate.judge.httpx.post", lambda *args, **kwargs: InvalidJsonResponse()
    )

    judge = HttpJudge(model="judge-model", api_key="test-key")
    with pytest.raises(JudgeUnavailable, match="HTTP call failed"):
        judge.score_relevancy("Q?", "A")


def test_http_judge_fails_closed_on_nan_score(monkeypatch):
    monkeypatch.setattr(
        "evalgate.judge.httpx.post",
        lambda *args, **kwargs: _FakeResponse({"score": float("nan")}),
    )

    judge = HttpJudge(model="judge-model", api_key="test-key")
    with pytest.raises(JudgeUnavailable, match="finite number"):
        judge.score_relevancy("Q?", "A")
