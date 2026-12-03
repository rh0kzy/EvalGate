# CI secret and variable setup — EvalGate

The judge key is a secret. Never paste it into chat, a file, a commit, a PR
body or a command that logs it. The workflow references it by secret
expression only.

## Option A — GitHub UI (safest)

1. Open `https://github.com/rh0kzy/EvalGate/settings/secrets/actions`.
2. Add repository secret `EVALGATE_JUDGE_API_KEY` with the judge API key.
3. Add repository variables:
   - `EVALGATE_JUDGE_MODEL` — the exact pinned model id.
   - `EVALGATE_BASE_URL` — the real RAG app base URL used for candidate runs.

## Option B — gh CLI from a shell where the value is already in the environment

The commands below read the value from your environment; they never echo it.
Run them only after exporting the variables in your own shell:

```bash
: "${EVALGATE_JUDGE_API_KEY:?set it in your shell first}"
: "${EVALGATE_JUDGE_MODEL:?set it in your shell first}"
: "${EVALGATE_BASE_URL:?set it in your shell first}"

gh secret set EVALGATE_JUDGE_API_KEY --repo rh0kzy/EvalGate --body "$EVALGATE_JUDGE_API_KEY"
gh variable set EVALGATE_JUDGE_MODEL --repo rh0kzy/EvalGate --body "$EVALGATE_JUDGE_MODEL"
gh variable set EVALGATE_BASE_URL --repo rh0kzy/EvalGate --body "$EVALGATE_BASE_URL"
```

Verify **names only** (values are never shown):

```bash
gh secret list --repo rh0kzy/EvalGate
gh variable list --repo rh0kzy/EvalGate
```

## What happens next

1. Run the `eval-gate` workflow manually (`workflow_dispatch`) on `main`. Its
   `produce-baseline` job uses the real HTTP judge and RAG app, writes a report
   marked `measured: true`, and uploads it as artifact `baseline.json`.
2. Every PR then downloads that artifact from the last successful `main` run,
   validates its provenance, and blocks on any regression beyond the
   thresholds in `config/thresholds.yaml`.
3. Until step 1 succeeds, PRs **fail closed** with a missing/unmeasured
   baseline — this is deliberate, never a silent pass.

Fork PRs cannot read repository secrets and will therefore fail closed; no
fake-judge fallback exists in CI.
