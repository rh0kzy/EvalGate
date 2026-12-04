# Posting plan — EvalGate

Status: preuve complète obtenue. PR de preuve ouverte, aucune publication LinkedIn ni déploiement de scorecard.

PR: https://github.com/rh0kzy/EvalGate/pull/1
Branche: `proof/gate-blocked-demo` (dégradation délibérée du retrieval, puis rattrapage des corrections CI).

## Résultat CI observé

Run bloquant: https://github.com/rh0kzy/EvalGate/actions/runs/47204629212/job/144605289881
Durée: 4m15s. Job `Fail on RAG regression` en **failure** avec `exit code 1`.

Le log se termine par trois reasons réelles, mesurées avec le juge LLM opencode-go (`judge_mode=http`, `synthetic=false`, `measured=true`) :

> gate blocked: retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500
> gate blocked: faithfulness regressed by 0.7273, exceeds allowed drop 0.0300
> gate blocked: answer_relevancy regressed by 0.9682, exceeds allowed drop 0.0300

Rapport JSON téléchargé depuis l'artifact `report.json` du run : recall candidat 0.0, faithfulness 0.2727, answer relevancy 0.0. baseline utilisée par la PR : https://github.com/rh0kzy/EvalGate/actions/runs/47202610926 (recall 1.0, faithfulness 1.0, answer relevancy 0.9682, `measured: true`)

blocked PR receipt: https://github.com/rh0kzy/EvalGate/actions/runs/47204629212/job/144605289881 (blocage métrique réel)

## Ce qu'il reste avant les posts publics

1. Décider si on ferme la PR sans la merger (elle sert de preuve) ou si on la garde ouverte.
2. Déployer la scorecard publiquement si tu veux un lien public dans S3.
3. Publier S1/S2/S3 avec les chiffres ci-dessus, en gardant le libellé « mesure réelle via juge opencode-go, sur corpus CC0 synthétique ».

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
