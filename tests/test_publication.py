"""Publication contract: resolvable README links and a rights-cleared golden set."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
import requests

from evalgate.schemas import load_cases

REPO_ROOT = Path(__file__).resolve().parents[1]
README = REPO_ROOT / "README.md"
GOLDEN = REPO_ROOT / "data" / "golden" / "v1.jsonl"
NETWORK_OPT_IN = "EVALGATE_RUN_NETWORK_TESTS"


def test_readme_links_resolve():
    """Live URL checks are opt-in so a clean/offline checkout passes pytest."""
    if os.getenv(NETWORK_OPT_IN, "").strip().lower() not in {"1", "true", "yes"}:
        pytest.skip(
            f"live README link checks are opt-in; set {NETWORK_OPT_IN}=1 to run them"
        )
    # Only public https links are publishable URLs. http://localhost and
    # http://127.0.0.1 are local demo addresses, and placeholder hosts are
    # not links a reader can resolve.
    urls = [
        url.rstrip(".,);")
        for url in re.findall(r"https?://\S+", README.read_text(encoding="utf-8"))
        if url.startswith("https://")
    ]
    assert urls
    for url in urls:
        # GET rather than HEAD: several hosts reject HEAD with 405.
        try:
            assert requests.get(url, timeout=10).status_code < 400, url
        except requests.RequestException as exc:
            pytest.skip(f"network unavailable for {url}: {exc}")


def test_golden_set_has_at_least_20_cases_with_rights():
    cases = load_cases(GOLDEN)
    assert len(cases.cases) >= 20
    assert all(case.source.strip() and case.rights.strip() for case in cases.cases)
    assert all("TODO" not in case.source + case.rights for case in cases.cases)
    assert len({case.id for case in cases.cases}) == len(cases.cases)
    assert len({case.question for case in cases.cases}) == len(cases.cases)


def test_golden_file_declares_its_synthetic_origin():
    lines = GOLDEN.read_text(encoding="utf-8").splitlines()
    headers = [line for line in lines if line.startswith("#")]
    assert headers and "synthetic" in headers[0].lower()
    cases = load_cases(GOLDEN)
    assert all(case.synthetic is True for case in cases.cases)
