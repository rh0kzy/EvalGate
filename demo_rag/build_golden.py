"""Regenerate data/golden/v1.jsonl from the authored demo corpus.

The JSONL loader accepts '#'-prefixed header lines; this header records that
the whole case set is synthetic and rights-cleared.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "demo_rag" / "corpus.json"
GOLDEN_PATH = ROOT / "data" / "golden" / "v1.jsonl"
RIGHTS = "Original text authored for EvalGate; CC0-1.0; see demo_rag/corpus.json"


def main() -> None:
    corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    lines = [
        "# synthetic=true; authored CC0-1.0 corpus demo_rag/corpus.json; "
        "not a measured LLM quality benchmark"
    ]
    for index, doc in enumerate(corpus["documents"], start=1):
        case = {
            "id": f"eg-{index:03d}",
            "question": doc["question"],
            "expected_answer": doc["answer"],
            "expected_chunk_ids": [doc["id"]],
            "source": f"demo_rag/corpus.json#{doc['id']}",
            "rights": RIGHTS,
            "synthetic": True,
        }
        lines.append(json.dumps(case, ensure_ascii=False))
    GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    GOLDEN_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(corpus['documents'])} cases to {GOLDEN_PATH}")


if __name__ == "__main__":
    main()
