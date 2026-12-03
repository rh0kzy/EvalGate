# Posting plan — EvalGate

Status: prepared, **not published**. No GitHub PR was opened and no public
deployment was created during this task: both are side effects that require
explicit user consent. The controller reviews `evalgate-impl` and merges after
review. A branch pointer `proof/evalgate-demo` is pushed for stable review, but
a branch is not a PR and does not trigger the pull-request workflow.

## Exact PR steps (to run only after consent)

1. Confirm the proof commit is on the remote:

   ```bash
   git fetch origin
   git ls-remote --heads origin proof/evalgate-demo
   ```

2. Open the PR from `proof/evalgate-demo` into `main` at
   `https://github.com/rh0kzy/EvalGate/compare/main...proof/evalgate-demo`
   (or with `gh pr create --repo rh0kzy/EvalGate --base main --head
   proof/evalgate-demo --title "feat: EvalGate proof artifacts" --fill`).
   Do not push to `main` directly.

3. Wait for the `eval-gate` workflow on that PR. Expected honest outcome: the
   job fails with
   `retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500`
   if the degradation commit is included. If the secret or judge endpoint is
   unavailable, it must fail closed instead of passing with a fake judge.

4. Copy the failing run URL from the PR checks (format:
   `https://github.com/rh0kzy/EvalGate/actions/runs/<run-id>`) into the
   " blocked PR receipt" line below. It is intentionally blank here: no PR
   exists yet, so inventing a run URL would be false evidence.

   blocked PR receipt: _not yet created — no PR was opened_

5. Close the PR without merging after the screenshot is captured; the gate is
   meant to block it. Do not treat the local synthetic demo numbers as a
   production measurement.

## Live scorecard

Local receipt (real, verified during this task):
`http://127.0.0.1:3000/runs/a8e1432e-9a80-492a-9658-4c71cdfe7083?baseline=7f10056e-4864-40e9-b841-a18ec119b8b5`
returned HTTP 200 and rendered `BLOCKED`, `retrieval_recall_at_5`, `1.0000`.
It is local only and stops resolving when the dev servers stop.

Public RAG under test: https://evalgate-demo-rag.onrender.com (Render free tier, Frankfurt, auto-deploy from `main`; `/health`, `/retrieve` and `/generate` verified HTTP 200). CI warms it up before evaluating because a sleeping free instance can exceed the 10s adapter timeout.

Public scorecard URL: _not published — deployment requires explicit consent_. Once deployed, replace this line with the verified URL and re-run
`pytest tests/test_publication.py` so the README link check covers it.

Public repo: `https://github.com/rh0kzy/EvalGate`

## Posting sequence

**S1 — concept post (1–2 lines, unfinished, one open question).**

> I'm building EvalGate: a regression gate that scores retrieval and answer
> generation separately and blocks a merge when a metric drops past an
> explicit threshold. Still unfinished — the judge is fail-closed, but which
> threshold should be non-negotiable for a support RAG?

**S2 — sneak peek with the red/green scorecard.**

Attach the local scorecard screenshot or screen recording showing the red
`retrieval_recall_at_5` row and the `BLOCKED` banner. Caption it plainly:
"Demo receipts: authored CC0 corpus, fake judge, synthetic report — this
proves the gate blocks a retrieval regression, not measured answer quality."

**S3 — launch with receipts.**

Post the repo link plus the three receipts before-after table, the JSON
reports, the passing test run, the blocked-PR run URL from step 4, and the
public scorecard URL if deployment was consented. Put the repo URL in a
comment rather than the opening line so the post reads like a finding, not an
ad. State explicitly that no vendor benchmark is presented as a personal
result.

Follow-up posts decay: stop after these three. Metric-by-metric sequels only
add noise unless a genuinely new measurement exists.
