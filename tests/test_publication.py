"""Publication contract: resolvable README links and a rights-cleared golden set."""

from __future__ import annotations

import re
from pathlib import Path

import requests

from evalgate.schemas import load_cases

REPO_ROOT = Path(__file__).resolve().parents[1]
README = REPO_ROOT / "README.md"
GOLDEN = REPO_ROOT / "data" / "golden" / "v1.jsonl"


def test_readme_links_resolve():
    # Localhost links are intentionally excluded: the scorecard is served
    # locally, and a local URL cannot be resolved from CI or from a reader's
    # machine. Only external links are published as clickable URLs.
    urls = [
        url.rstrip(".,);")
        for url in re.findall(r"https?://\S+", README.read_text(encoding="utf-8"))
        if "localhost" not in url
    ]
    assert urls
    for url in urls:
        # GET rather than HEAD: several hosts reject HEAD with 405.
        assert requests.get(url, timeout=10).status_code < 400, url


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
