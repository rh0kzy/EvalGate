"""Pinned LLM judge with in-process caching and fail-closed error handling.

The judge model is configured through ``EVALGATE_JUDGE_MODEL`` (an explicit
``model`` argument overrides it) and every request is pinned to
``temperature=0``. A ``seed`` is opt-in through ``EVALGATE_JUDGE_SEED``:
gateways that reject unknown sampling parameters leave it unset and rely on
temperature plus the in-process cache for stability. A missing model/key,
failed HTTP call or malformed response raises ``JudgeUnavailable``: there is
no default score that could let a run pass with an untrustworthy judge.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import uuid
from typing import Any, Protocol

import httpx

from evalgate.adapters import RetrievedChunk

MODEL_ENV = "EVALGATE_JUDGE_MODEL"
BASE_URL_ENV = "EVALGATE_JUDGE_BASE_URL"
SEED_ENV = "EVALGATE_JUDGE_SEED"
SESSION_ENV = "EVALGATE_JUDGE_SESSION_ID"
TIMEOUT_ENV = "EVALGATE_JUDGE_TIMEOUT"
DEFAULT_BASE_URL = "https://api.openai.com/v1/chat/completions"
TEMPERATURE = 0
DEFAULT_TIMEOUT_SECONDS = 30.0
USER_AGENT = "evalgate/1.0"


def optional_seed() -> int | None:
    """Seed is opt-in: some gateways reject unknown sampling parameters."""
    raw = os.getenv(SEED_ENV, "").strip()
    return int(raw) if raw else None


def timeout_seconds() -> float:
    """Gateway latency varies; default 30s, override with EVALGATE_JUDGE_TIMEOUT."""
    raw = os.getenv(TIMEOUT_ENV, "").strip()
    return float(raw) if raw else DEFAULT_TIMEOUT_SECONDS

_SCORE_INSTRUCTION = 'Score from 0.0 to 1.0. Reply with JSON only: {"score": <number>}.'


class JudgeUnavailable(Exception):
    """The judge cannot produce a trustworthy score; evaluation must fail."""


class Judge(Protocol):
    """The two generation scores the eval pipeline needs from a judge."""

    def score_faithfulness(
        self, question: str, answer: str, chunks: list[RetrievedChunk], /
    ) -> float: ...

    def score_relevancy(self, question: str, answer: str, /) -> float: ...


def clamp_score(score: float) -> float:
    """Clamp a finite numeric score to ``[0, 1]``; reject anything else."""
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
        raise JudgeUnavailable(f"judge score must be a finite number, got {score!r}")
    return min(1.0, max(0.0, float(score)))


def _faithfulness_prompt(question: str, answer: str, chunks: list[RetrievedChunk]) -> str:
    evidence = "\n".join(f"[{chunk.id}] {chunk.text}" for chunk in chunks)
    return (
        "Judge faithfulness: does the answer follow only from the evidence?\n"
        f"Question: {question}\n"
        f"Answer: {answer}\n"
        f"Evidence:\n{evidence or '(no evidence provided)'}\n"
        + _SCORE_INSTRUCTION
    )


def _relevancy_prompt(question: str, answer: str) -> str:
    return (
        "Judge answer relevancy: does the answer address the question?\n"
        f"Question: {question}\n"
        f"Answer: {answer}\n"
        + _SCORE_INSTRUCTION
    )


def _extract_score(payload: Any) -> float:
    """Read a numeric score from ``{"score": n}`` or an OpenAI-style response."""
    candidate: Any = None
    if isinstance(payload, dict) and "score" in payload:
        candidate = payload["score"]
    elif isinstance(payload, dict):
        try:
            candidate = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise JudgeUnavailable("judge response did not contain a score") from None
        if isinstance(candidate, str):
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                try:
                    candidate = float(candidate.strip())
                except ValueError:
                    raise JudgeUnavailable("judge response did not contain a numeric score") from None
            else:
                candidate = parsed.get("score") if isinstance(parsed, dict) else parsed

    if isinstance(candidate, bool) or not isinstance(candidate, (int, float)):
        raise JudgeUnavailable(f"judge response did not contain a numeric score: {candidate!r}")
    return clamp_score(candidate)


class FakeJudge:
    """Deterministic in-process judge for offline tests and fixtures."""

    def __init__(self, faithfulness: float, relevancy: float) -> None:
        self.faithfulness = faithfulness
        self.relevancy = relevancy

    def score_faithfulness(
        self, _question: str, _answer: str, _chunks: list[RetrievedChunk]
    ) -> float:
        return self.faithfulness

    def score_relevancy(self, _question: str, _answer: str) -> float:
        return self.relevancy


class HttpJudge:
    """HTTP judge for an OpenAI-compatible chat-completions endpoint.

    Responses are cached in-process by a SHA-256 hash of ``(model, prompt)`` so
    repeated prompts are stable and cost one call. The model and API key are
    checked before any request; every failure becomes ``JudgeUnavailable``.
    """

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        session_id: str | None = None,
    ) -> None:
        resolved_model = model or os.getenv(MODEL_ENV)
        if not resolved_model:
            raise JudgeUnavailable(f"judge model is missing: set {MODEL_ENV}")
        if not api_key:
            raise JudgeUnavailable("judge API key is missing")
        self.model = resolved_model
        self.base_url = base_url or os.getenv(BASE_URL_ENV, DEFAULT_BASE_URL)
        self._api_key = api_key
        self.session_id = (
            session_id
            or os.getenv(SESSION_ENV, "").strip()
            or f"evalgate-{uuid.uuid4().hex}"
        )
        self._cache: dict[str, float] = {}

    def _cache_key(self, prompt: str) -> str:
        identity = json.dumps(
            {"model": self.model, "prompt": prompt}, sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    def _score(self, prompt: str) -> float:
        key = self._cache_key(prompt)
        if key in self._cache:
            return self._cache[key]

        payload: dict[str, Any] = {
            "model": self.model,
            "temperature": TEMPERATURE,
            "messages": [{"role": "user", "content": prompt}],
        }
        seed = optional_seed()
        if seed is not None:
            payload["seed"] = seed
        try:
            response = httpx.post(
                self.base_url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "x-opencode-session": self.session_id,
                    "User-Agent": USER_AGENT,
                },
                timeout=timeout_seconds(),
            )
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            response = getattr(exc, "response", None)
            detail = (getattr(response, "text", "") or "")[:400]
            raise JudgeUnavailable(f"judge HTTP call failed: {exc}; response: {detail}") from exc

        score = _extract_score(data)
        self._cache[key] = score
        return score

    def score_faithfulness(
        self, question: str, answer: str, chunks: list[RetrievedChunk]
    ) -> float:
        return self._score(_faithfulness_prompt(question, answer, chunks))

    def score_relevancy(self, question: str, answer: str) -> float:
        return self._score(_relevancy_prompt(question, answer))
