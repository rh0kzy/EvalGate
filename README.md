# EvalGate

EvalGate is a RAG regression gate: a versioned golden set, separated retrieval
and generation metrics, a red/green scorecard, and a GitHub Action that blocks
a merge when a metric drops past an explicit threshold. The gate fails closed
when a run, metric, threshold or judge is missing.

## Problem

A RAG app can look fine in a chat demo and still silently lose answer quality
after a retrieval or prompt change. A single "quality score" hides which layer
regressed. EvalGate makes the evidence explicit: retrieval and generation are
scored separately, the comparison is saved as JSON, and CI refuses the merge
when an allowed drop is exceeded.

## Architecture

- `evalgate/` — pure evaluation core: schemas and JSONL loader, HTTP/stub
  adapters, metrics, pinned judge, fail-closed gate decision, JSON report.
- `cli/evalgate.py` — `python -m cli.evalgate run`, the same entry point the
  Action calls. Exit codes: `0` pass, `1` regression/blocked, `2` config error.
- `demo_rag/` — an authored, rights-cleared offline demo app exposing
  `/retrieve` and `/generate`. It does deterministic keyword ranking and
  returns the evidence text verbatim; there is no LLM and no network call.
  `EVALGATE_DEMO_DEGRADED=1` drops the best-matching chunk to simulate a
  retrieval regression.
- `api/` — FastAPI run storage and diff endpoint backed by SQLite/Postgres.
- `web/` — Next.js scorecard: run list plus a red/green metric diff page.
- `.github/workflows/eval-gate.yml` and `action/action.yml` — CI gate with a
  trusted, measured `baseline.json` artifact produced on main, validated
  before a PR is judged, and an always-uploaded report. The committed
  `reports/baseline.json` is a seed used only for local demos, never by CI.

The CLI is the single decision source: CI and the scorecard both consume the
same `compare_runs` + `decide_gate` result, not a second implementation.

## Metric definitions and limitations

All scores are in `[0, 1]` and are averaged over the golden cases.

- `retrieval_recall_at_5`: fraction of expected chunk ids present in the first
  five retrieved chunks. Duplicate ids count once; an empty expectation scores
  `0.0`. This is a pure, deterministic metric.
- `mrr` (diagnostic, not gated): reciprocal rank of the first relevant chunk,
  `1/rank`, or `0.0` if none was retrieved.
- `faithfulness`: judge score for whether an answer is supported by the
  retrieved evidence, clamped to `[0, 1]`.
- `answer_relevancy`: judge score for whether an answer addresses the question,
  clamped to `[0, 1]`.

A diff stores `candidate - baseline` per gated metric. The allowed drops in
`config/thresholds.yaml` are `0.05` for recall, `0.03` for faithfulness and
`0.03` for answer relevancy. A delta exactly equal to `-threshold` passes; any
missing or non-finite input blocks. Judge calls use `temperature=0`, `seed=42`
and are cached in-process by `(model, prompt)`; judge failures never become a
default score.

Limitations: generation scores are only as trustworthy as the judge model and
the authored cases; the golden set is hand-written, not sampled from real
traffic; the demo app is deterministic, not an LLM. The fake judge always
returns `1.0` regardless of the answer, so it can prove gate mechanics but
cannot measure answer quality. See `reports/before-after.md`: those numbers
demonstrate the gate and a retrieval regression, **not** measured LLM answer
quality. No vendor benchmark number is quoted here as a personal result;
published vendor figures are literature, not measurements made in this repo.

The golden set is synthetic: `data/golden/v1.jsonl` has a `# synthetic=true`
header, every case carries `synthetic: true`, and all text is originally
authored for this repository and dedicated under CC0-1.0 in
`demo_rag/corpus.json`.

## How to run

```bash
python -m venv .venv && .venv/bin/python -m pip install -e '.[test]'
(cd web && npm install)                        # required by the Python UI tests
.venv/bin/python -m demo_rag.build_golden       # regenerate 22 authored cases
.venv/bin/pytest                               # full suite (live links opt-in)
(cd web && npm run build)                      # production scorecard build
```

`npm install` must run before `pytest`: the UI contract tests compile TypeScript
with `web/node_modules/.bin/tsc` and skip with an explicit reason when the
dependencies are absent. Live README link checks are opt-in so a clean or
offline checkout stays green:

```bash
EVALGATE_RUN_NETWORK_TESTS=1 .venv/bin/pytest tests/test_publication.py
```

Reproduce the two demo reports in two shells (normal app, then degraded app):

```bash
# shell 1 — normal
.venv/bin/python -m uvicorn demo_rag.app:app --host 127.0.0.1 --port 8765
# shell 2
GIT_SHA=$(git rev-parse --short HEAD) .venv/bin/python -m cli.evalgate run \
  --cases data/golden/v1.jsonl --baseline reports/baseline.json \
  --out reports/demo-before.json --thresholds config/thresholds.yaml \
  --adapter http --base-url http://127.0.0.1:8765 \
  --adapter-mode demo --judge fake
```

```bash
# shell 1 — after stopping the normal app
EVALGATE_DEMO_DEGRADED=1 .venv/bin/python -m uvicorn demo_rag.app:app \
  --host 127.0.0.1 --port 8766
# shell 2 — use the before run's `run` object as the baseline
GIT_SHA=$(git rev-parse --short HEAD) .venv/bin/python -m cli.evalgate run \
  --cases data/golden/v1.jsonl --baseline reports/demo-baseline.json \
  --out reports/demo-after.json --thresholds config/thresholds.yaml \
  --adapter http --base-url http://127.0.0.1:8766 \
  --adapter-mode demo --judge fake
```

To view the same diff in the scorecard, start the API with a database URL and
the web app, then open the local candidate page:

```bash
DATABASE_URL=sqlite:///evalgate.db .venv/bin/python -m uvicorn api.main:app --port 8000
(cd web && npm run dev)
```

`POST /runs` both report `run` objects, then visit
`http://localhost:3000/runs/<candidate-id>?baseline=<baseline-id>`. The exact
receipts and IDs are in `reports/before-after.md`. This is a local URL: no
public scorecard deployment has been published as part of this repository.

Public repository: https://github.com/rh0kzy/EvalGate

## How to read a diff

Open a report JSON (for example `reports/demo-after.json`):

- `judge_mode`, `adapter_mode`, `synthetic` say where the candidate scores came
  from. `baseline_measured` and `baseline_seed` say what it was compared
  against; `measured: true` requires both sides to be real measurements.
  `synthetic: true` means the report must not be presented as a measurement.
- `run` is the candidate; `diff.baseline_id` identifies what it was compared
  against; `diff.deltas` are signed `candidate - baseline` values.
- `decision.passed` is true only with no reasons. `decision.reasons` names the
  regressed metric and the exceeded threshold; exit code `1` is the CLI's
  blocked verdict.
- In the scorecard, red rows are deltas below `-threshold`, green rows are
  within it, and a red banner lists the same gate reasons.

Example from the demo receipts: recall delta `-1.0000` against an
allowed drop of `0.0500` produced
`retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500` and
`decision.passed: false`.

## Using a real judge

The default is `--judge http`. Set `EVALGATE_JUDGE_MODEL` and
`EVALGATE_JUDGE_API_KEY` in your environment (names only are listed in
`.env.example`; never commit values), then omit `--judge fake`:

First produce a **measured** baseline with the same real judge and real RAG
app you will use for candidate runs. Never use `reports/baseline.json` here:
it is a zero seed and the CLI refuses a measured pass against it.

```bash
export EVALGATE_JUDGE_MODEL='your-pinned-model'
export EVALGATE_JUDGE_API_KEY='...'   # supply from your own secret store
export EVALGATE_BASE_URL='http://your-rag-app:8000'

.venv/bin/python -m cli.evalgate baseline \
  --cases data/golden/v1.jsonl --out baseline.json \
  --thresholds config/thresholds.yaml

.venv/bin/python -m cli.evalgate run \
  --cases data/golden/v1.jsonl --baseline baseline.json \
  --out report.json --thresholds config/thresholds.yaml \
  --adapter http --base-url "$EVALGATE_BASE_URL"
```

`baseline` has no fake or stub option; the resulting `baseline.json` is marked
`measured: true`, `synthetic: false`, `seed: false`. See
`docs/ci-secrets.md` for the GitHub secret and variable setup used by CI.

For an OpenAI-compatible endpoint, `EVALGATE_JUDGE_BASE_URL` can override the
default endpoint. Missing key/model, HTTP errors or malformed scores make the
judge unavailable and the CLI exit `2` with no report. CI pins `--judge http`
inside the composite action and has no fake fallback; fork PRs without the
secret therefore fail closed.

## Trusted baseline in CI

The committed `reports/baseline.json` is a zero seed (`seed: true`,
`measured: false`) and is only for local demos. CI never uses it: a PR would
otherwise compare against zero scores and no regression could ever be detected.

`eval-gate.yml` has a producer job on `push` to `main` and on
`workflow_dispatch`. It runs `python -m cli.evalgate baseline`, which uses the
real HTTP judge and the real HTTP RAG adapter (no fake/stub option), and writes
a report with `measured: true`, `synthetic: false` and `seed: false`. That file
is uploaded as the artifact `baseline.json`. Configure the repository secret
`EVALGATE_JUDGE_API_KEY` and the variables `EVALGATE_JUDGE_MODEL` and
`EVALGATE_BASE_URL`; the key is referenced by secret expression only, never
committed, printed or passed as an action input.

Every PR downloads that artifact from the last successful `main` run and
validates its provenance (measured, not synthetic, not a seed, http judge and
adapter, case version `v1`). A missing, corrupt or unmeasured artifact exits
`1` — there is no seed fallback. `POST /runs` stores each run's `judge_mode`,
`adapter_mode`, `synthetic` and baseline flags, and a diff against a seed or
unprovenanced baseline is always blocked. The scorecard shows a `SYNTHETIC`
badge so demo runs cannot be mistaken for measurements.

Thresholds are read from `config/thresholds.yaml` only. The API resolves them
via `EVALGATE_THRESHOLDS_PATH`, then an upward search from the module and cwd,
then the installed package copy `api/data/thresholds.yaml`, so
`GET /runs/{id}/diff` also works after a normal non-editable install.
