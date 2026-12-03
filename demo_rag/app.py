"""Offline demo RAG app: deterministic retrieval over an authored CC0 corpus.

No LLM and no network calls are made. ``EVALGATE_DEMO_DEGRADED=1`` drops the
best-matching chunk to simulate a retrieval regression for the gate demo.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

CORPUS_PATH = Path(__file__).with_name("corpus.json")
DEGRADED_ENV = "EVALGATE_DEMO_DEGRADED"
TOP_K = 5


class QuestionRequest(BaseModel):
    question: str


class Chunk(BaseModel):
    id: str
    text: str
    score: float


class GenerateRequest(BaseModel):
    question: str
    chunks: list[Chunk]


def _corpus() -> dict:
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def _is_degraded() -> bool:
    # Deliberate proof-branch defect: retrieval loses its best chunk by default.
    # On main the default is opt-in via the environment variable.
    return os.getenv(DEGRADED_ENV, "1").strip().casefold() in {"1", "true", "yes"}


def _ranked(question: str) -> list[dict]:
    tokens = set(re.findall(r"[a-z0-9]+", question.casefold()))
    scored = [
        (len(tokens.intersection(doc["keywords"])), doc["id"], doc)
        for doc in _corpus()["documents"]
    ]
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [doc for _score, _doc_id, doc in scored]


app = FastAPI(title="EvalGate demo RAG", version="0.1.0")


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "synthetic": True,
        "mode": "degraded" if _is_degraded() else "normal",
    }


@app.post("/retrieve")
def retrieve(request: QuestionRequest) -> list[dict]:
    ranked = _ranked(request.question)
    # A deliberate, reversible degradation: lose the best-matching chunk.
    if _is_degraded():
        ranked = ranked[1:]
    return [
        {
            "id": doc["id"],
            "text": doc["answer"],
            "score": round(1.0 / (position + 1), 4),
        }
        for position, doc in enumerate(ranked[:TOP_K])
    ]


@app.post("/generate")
def generate(request: GenerateRequest) -> dict[str, str]:
    """Return the first evidence chunk verbatim; there is no LLM generation."""
    if not request.chunks:
        raise HTTPException(status_code=422, detail="no evidence chunks provided")
    return {"answer": request.chunks[0].text}
