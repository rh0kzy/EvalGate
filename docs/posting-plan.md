# Posting plan — EvalGate

Status: prepared. PR de preuve ouverte, aucune publication LinkedIn ni déploiement public.

PR: https://github.com/rh0kzy/EvalGate/pull/1
Branche: `proof/gate-blocked-demo`, commit `1809323` (dégradation délibérée du retrieval).
Vérification réelle via `gh pr checks`: job `Fail on RAG regression` en échec après 2m28s.

## Résultat CI observé

Le log du run https://github.com/rh0kzy/EvalGate/actions/runs/47143307138/job/144384417461 se termine par:

> No measured baseline.json artifact from a successful main run; failing closed.

C'est un échec fermé sur baseline absente, pas encore un blocage sur métrique. Le secret `EVALGATE_JUDGE_API_KEY` et les variables `EVALGATE_JUDGE_MODEL` / `EVALGATE_BASE_URL` ne sont pas configurés (vérifié avec `gh secret list` et `gh variable list`). Voir `docs/ci-secrets.md`.

## Ce qu'il reste avant les posts publics

1. Configurer le secret et les variables sans jamais les coller dans un chat ou un fichier.
2. Déclencher `workflow_dispatch` sur `main` pour produire l'artifact `baseline.json` mesuré.
3. Rejouer la PR de preuve: elle doit alors bloquer avec `retrieval_recall_at_5 regressed by ..., exceeds allowed drop 0.0500`.
4. Capturer le run bloqué, puis fermer la PR sans la merger.

blocked PR receipt: https://github.com/rh0kzy/EvalGate/actions/runs/47143307138/job/144384417461 (fail closed, pas encore blocage métrique)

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
