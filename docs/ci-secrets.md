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

## Using opencode-go as the judge

The Hermes profile uses `provider: opencode-go`, `base_url: https://opencode.ai/zen/go/v1`, `api_mode: chat_completions` and default model `hy4-flash`. EvalGate's judge posts directly to a full chat-completions URL (it does not append a path), so set:

```bash
EVALGATE_JUDGE_BASE_URL='https://opencode.ai/zen/go/v1/chat/completions'
EVALGATE_JUDGE_MODEL='hy4-flash'
EVALGATE_JUDGE_API_KEY='...'   # your opencode-go key, from your own secret store
```

In GitHub, those become secret `EVALGATE_JUDGE_API_KEY` and variable `EVALGATE_JUDGE_MODEL`. `EVALGATE_JUDGE_BASE_URL` is read from the environment by the producer job, so add it as a repository variable too if you do not want to rely on the default. `EVALGATE_BASE_URL` stays the URL of the RAG app under test, not the LLM endpoint.

## Where to get the opencode-go key

OpenCode's Console changelog says: open the account menu in the top right corner, then **Account → Personal API keys → Add API key**. A personal key calls models as you and counts against your budget; the Keys tab creates `oc_sk_` workspace keys for Console/Zen, not the Go key. A Go subscription is needed for Go models. Sources: https://opencode.ai/console/changelog/personal-api-keys and https://github.com/anomalyco/opencode/issues/52227.

Copy the key once at creation. Put it in the GitHub secret `EVALGATE_JUDGE_API_KEY`; never paste it into chat, a file, a commit or a PR body.

Endpoint note: OpenCode's model list declares `hy4-flash` as `chat-completions` with base URL `https://opencode.ai/inference/go/openai/v1`. Use `https://opencode.ai/inference/go/openai/v1/chat/completions`. The older `/zen/go/v1` route still works but OpenCode recommends the canonical one for new clients.

The judge sends `temperature=0`. `seed` is opt-in through `EVALGATE_JUDGE_SEED`: opencode-go rejected an unsolicited `seed=42` with HTTP 400, so the default omits it and relies on temperature plus the in-process cache. Set `EVALGATE_JUDGE_SEED=42` only for providers that accept it. HTTP errors now include the provider's response body in the fail-closed message for diagnosis.

OpenCode Go also requires a stable `x-opencode-session` header and an identified user agent. Judges send `User-Agent: evalgate/1.0` and reuse one session id per judge instance; set `EVALGATE_JUDGE_SESSION_ID` if you want a fixed id across runs. Without that header the gateway returns `MissingSessionID` with HTTP 400. Source: https://opencode.ai/docs/console/go#where-can-i-use-it.

The HTTP timeout is 30s by default (`EVALGATE_JUDGE_TIMEOUT` overrides it). A PR run once hit a 10s read timeout while the baseline run with the same setup succeeded, so the longer budget covers gateway latency spikes without relaxing fail-closed behavior.

Current repository variables (verified with `gh variable list`): `EVALGATE_BASE_URL=https://evalgate-demo-rag.onrender.com`, `EVALGATE_JUDGE_BASE_URL=https://opencode.ai/inference/go/openai/v1/chat/completions`, `EVALGATE_JUDGE_MODEL=hy4-flash`. `EVALGATE_JUDGE_API_KEY` is configured as a repository secret. Both CI jobs warm up the Render free-tier service with a retrying `/health` call before evaluating, because a sleeping instance can exceed the adapter's 10s timeout.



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
