# Before / after — EvalGate demo receipts

**Read this first:** these numbers demonstrate gate mechanics and a retrieval
regression in an authored, offline demo app. They are **NOT measured LLM answer
quality**. There is no LLM, no Ollama and no judge API key on the host used for
these runs. Generation scores are a constant `1.0` from the `fake` judge and
must not be interpreted as answer-quality measurements.

Both reports are machine-readably labelled:

| Field | Both reports |
|---|---|
| `judge_mode` | `fake` |
| `adapter_mode` | `demo` |
| `synthetic` | `true` |
| `case_version` / cases | `v1` / 22 authored CC0 cases |
| candidate `git_sha` | `4c56f1c` |

## Run values (synthetic)

Values are copied from `reports/demo-before.json` and
`reports/demo-after.json` (`run.metrics`, `diff.deltas`, `decision`). Allowed
drops come from `config/thresholds.yaml`.

| Metric | Before (normal retrieval) | After (degraded retrieval) | Delta (after - before) | Allowed drop | Gate verdict |
|---|---:|---:|---:|---:|---|
| `retrieval_recall_at_5` | 1.0000 | 0.0000 | -1.0000 | 0.0500 | BLOCKED |
| `faithfulness` (fake judge, synthetic) | 1.0000 | 1.0000 | 0.0000 | 0.0300 | within |
| `answer_relevancy` (fake judge, synthetic) | 1.0000 | 1.0000 | 0.0000 | 0.0300 | within |

`decision` before: `passed: true`, `reasons: []` (compared to the committed
seed baseline `seed-not-measured`, whose scores are `0.0`).

`decision` after: `passed: false`, `reasons:
["retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500"]`.

The degradation is a deliberate, reversible change in `demo_rag/app.py`:
`EVALGATE_DEMO_DEGRADED=1` drops the best-matching chunk from `/retrieve`. It
removed the expected chunk for all 22 cases, which is why recall is `0.0`,
while the fake judge stayed at `1.0`. That contrast is the point of the demo:
generation scores from an untrustworthy judge cannot hide a retrieval
regression.

## Run identifiers and receipts

| Run | id | generated_at (local clock) |
|---|---|---|
| before | `7f10056e-4864-40e9-b841-a18ec119b8b5` | `2026-12-03T16:13:37.285699+01:00` |
| after | `a8e1432e-9a80-492a-9658-4c71cdfe7083` | `2026-12-03T16:14:15.039458+01:00` |

`reports/demo-baseline.json` is the before run's `run` object plus explicit
`synthetic: true` and `measured: false` labels; it is not a real judge-backed
baseline. Artifacts: `reports/demo-before.json`, `reports/demo-baseline.json`,
`reports/demo-after.json`.

Commands and real output:

```text
$ curl -fsS http://127.0.0.1:8765/health
{"ok":true,"synthetic":true,"mode":"normal"}

$ GIT_SHA=$(git rev-parse --short HEAD) .venv/bin/python -m cli.evalgate run --cases data/golden/v1.jsonl --baseline reports/baseline.json --out reports/demo-before.json --thresholds config/thresholds.yaml --adapter http --base-url http://127.0.0.1:8765 --adapter-mode demo --judge fake
WARNING: fake judge / stub adapter mode is for local tests and demos only; its scores are synthetic, not a real measurement.
gate passed; report written to reports/demo-before.json
BEFORE_EXIT=0

$ curl -fsS http://127.0.0.1:8766/health
{"ok":true,"synthetic":true,"mode":"degraded"}

$ GIT_SHA=$(git rev-parse --short HEAD) .venv/bin/python -m cli.evalgate run --cases data/golden/v1.jsonl --baseline reports/demo-baseline.json --out reports/demo-after.json --thresholds config/thresholds.yaml --adapter http --base-url http://127.0.0.1:8766 --adapter-mode demo --judge fake
WARNING: fake judge / stub adapter mode is for local tests and demos only; its scores are synthetic, not a real measurement.
gate blocked: retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500
AFTER_EXIT=1
```

## Local scorecard receipt

The same two `run` objects were posted to the local FastAPI service and
rendered by the local Next.js scorecard:

```text
$ curl -s -o scorecard.html -w 'HTTP=%{http_code}\n' 'http://127.0.0.1:3000/runs/a8e1432e-9a80-492a-9658-4c71cdfe7083?baseline=7f10056e-4864-40e9-b841-a18ec119b8b5'
HTTP=200
# rendered HTML contained: BLOCKED, retrieval_recall_at_5, 1.0000, EvalGate
```

That URL is local and only resolves while the API and web dev servers run. No
public scorecard deployment or GitHub Actions run URL is claimed here; see
`docs/posting-plan.md` for the publishing steps that still require consent.
