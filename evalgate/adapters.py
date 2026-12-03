"""Pluggable RAG adapter protocol and its stub and HTTP implementations."""

from __future__ import annotations

from typing import Any, Protocol

import httpx
from pydantic import BaseModel

from evalgate.schemas import CaseSet, GoldenCase

_UNSET = object()


class RetrievedChunk(BaseModel):
    """One retrieved evidence chunk, normalized across RAG apps.

    Accepts positional (``id, text, score``) or keyword construction; both
    forms go through Pydantic validation.
    """

    id: str
    text: str
    score: float

    def __init__(
        self,
        id: object = _UNSET,
        text: object = _UNSET,
        score: object = _UNSET,
        **data: object,
    ) -> None:
        if id is not _UNSET:
            data["id"] = id
        if text is not _UNSET:
            data["text"] = text
        if score is not _UNSET:
            data["score"] = score
        super().__init__(**data)  # type: ignore[arg-type]


class RagAdapter(Protocol):
    """The two calls the eval runner needs from a RAG application."""

    def retrieve(self, question: str) -> list[RetrievedChunk]: ...

    def generate(self, question: str, chunks: list[RetrievedChunk]) -> str: ...


class DeterministicStubAdapter:
    """Offline adapter: expected ids as evidence, expected answer as generation.

    Scores are fixed at 1.0 and chunk text is a stub label, not real evidence.
    Unknown questions raise ``ValueError`` rather than silently scoring empty.
    """

    def __init__(self, cases: CaseSet) -> None:
        self.cases = cases
        self._by_question = {case.question: case for case in cases.cases}

    def _case(self, question: str) -> GoldenCase:
        try:
            return self._by_question[question]
        except KeyError as exc:
            raise ValueError(f"unknown question: {question}") from exc

    def retrieve(self, question: str) -> list[RetrievedChunk]:
        case = self._case(question)
        return [
            RetrievedChunk(id=chunk_id, text=f"stub evidence for {chunk_id}", score=1.0)
            for chunk_id in case.expected_chunk_ids
        ]

    def generate(self, question: str, chunks: list[RetrievedChunk]) -> str:
        return self._case(question).expected_answer


class HttpRagAdapter:
    """Adapter for any RAG app exposing ``/retrieve`` and ``/generate``.

    Each method issues exactly one POST with a 10-second timeout; there are no
    retries. Failures propagate as httpx errors or ``ValueError`` for malformed
    payloads, so a broken adapter cannot produce a silently passing run.
    """

    TIMEOUT_SECONDS = 10.0

    def __init__(self, base_url: str, api_key: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        response = httpx.post(
            f"{self.base_url}{path}",
            json=payload,
            headers=self._headers,
            timeout=self.TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()

    def retrieve(self, question: str) -> list[RetrievedChunk]:
        payload = self._post("/retrieve", {"question": question})
        if not isinstance(payload, list):
            raise ValueError("retrieve response must be a list of chunks")
        return [RetrievedChunk.model_validate(chunk) for chunk in payload]

    def generate(self, question: str, chunks: list[RetrievedChunk]) -> str:
        payload = self._post(
            "/generate",
            {"question": question, "chunks": [chunk.model_dump() for chunk in chunks]},
        )
        if isinstance(payload, str):
            return payload
        if isinstance(payload, dict) and isinstance(payload.get("answer"), str):
            return payload["answer"]
        raise ValueError('generate response must be a string or {"answer": string}')
