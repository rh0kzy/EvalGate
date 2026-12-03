"""Contract for the authored, offline demo RAG app used by the proof reports."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from demo_rag.app import app
from evalgate.schemas import load_cases

GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden" / "v1.jsonl"


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def cases():
    return load_cases(GOLDEN).cases


def test_demo_corpus_is_authored_and_rights_cleared():
    import json

    from demo_rag.app import CORPUS_PATH

    corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    assert corpus["synthetic"] is True
    assert corpus["rights"]
    assert len(corpus["documents"]) >= 20


def test_demo_app_retrieves_expected_chunks_for_every_case(client, cases, monkeypatch):
    monkeypatch.delenv("EVALGATE_DEMO_DEGRADED", raising=False)
    for case in cases:
        response = client.post("/retrieve", json={"question": case.question})
        assert response.status_code == 200
        ids = [chunk["id"] for chunk in response.json()[:5]]
        assert set(case.expected_chunk_ids) <= set(ids), case.id


def test_demo_app_generate_returns_retrieved_evidence(client, cases, monkeypatch):
    monkeypatch.delenv("EVALGATE_DEMO_DEGRADED", raising=False)
    for case in cases:
        chunks = client.post("/retrieve", json={"question": case.question}).json()
        response = client.post("/generate", json={"question": case.question, "chunks": chunks})
        assert response.status_code == 200
        assert response.json()["answer"] == case.expected_answer


def test_degraded_demo_app_drops_the_best_chunk(client, cases, monkeypatch):
    monkeypatch.delenv("EVALGATE_DEMO_DEGRADED", raising=False)
    case = cases[0]
    before = client.post("/retrieve", json={"question": case.question}).json()
    assert before and before[0]["id"] in case.expected_chunk_ids
    monkeypatch.setenv("EVALGATE_DEMO_DEGRADED", "1")
    after = client.post("/retrieve", json={"question": case.question}).json()
    assert set(case.expected_chunk_ids).isdisjoint({chunk["id"] for chunk in after[:5]})
