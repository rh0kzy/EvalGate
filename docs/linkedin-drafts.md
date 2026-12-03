# LinkedIn drafts : EvalGate

Brouillons. Aucune publication faite, aucun engagement inventé.

## S1 : concept

Je construis EvalGate : un gate qui sépare retrieval et génération, et bloque un merge quand une métrique passe sous un seuil explicite. Pas encore fini.

Sur un RAG de support, quel seuil de recall refusez-vous de négocier ?

Headline EN : Building EvalGate, a RAG regression gate that fails closed.

## S2 : sneak peek

Joindre la capture de la scorecard locale. Aucune URL publique n'est publiée.

La ligne retrieval_recall_at_5 est rouge. Les deux lignes de génération sont vertes. Le bandeau dit BLOCKED. C'est la scorecard d'EvalGate sur une régression de retrieval provoquée exprès.

Légende à publier avec la capture : "Reçus de démo. Corpus CC0 écrit à la main, RAG de démo déterministe, judge fake. Les rapports portent judge_mode fake, adapter_mode demo, synthetic true. Le gate bloque une régression de retrieval. Il ne mesure pas la qualité des réponses d'un LLM."

Headline EN : Red and green scorecard demo, with the fake judge and synthetic label spelled out.

## S3 : launch

EvalGate est public. Le lien du repo va dans le premier commentaire.

Le gate compare un run candidat à une baseline et garde retrieval et génération séparés. Un delta au-delà du seuil bloque le merge.

Reçus de démo, 22 cas CC0 écrits à la main, version v1, judge_mode fake, adapter_mode demo, synthetic true :

| Métrique | Avant | Après | Delta | Chute autorisée | Verdict |
|---|---:|---:|---:|---:|---|
| retrieval_recall_at_5 | 1.0000 | 0.0000 | -1.0000 | 0.0500 | BLOCKED |
| faithfulness (fake judge, synthétique) | 1.0000 | 1.0000 | 0.0000 | 0.0300 | dans la limite |
| answer_relevancy (fake judge, synthétique) | 1.0000 | 1.0000 | 0.0000 | 0.0300 | dans la limite |

Sur les 22 cas, le retrieval a perdu son chunk attendu. Le judge fake a renvoyé 1.0 à chaque fois, et le gate a bloqué sur recall, pas sur génération. Ces chiffres montrent le mécanisme du gate. Ils ne mesurent pas la qualité des réponses d'un LLM.

Reçu CI réel : PR 1 (https://github.com/rh0kzy/EvalGate/pull/1). Job "Fail on RAG regression", échec après 2m28s. Fin du log (https://github.com/rh0kzy/EvalGate/actions/runs/47143307138/job/144384417461) : "No measured baseline.json artifact from a successful main run; failing closed." EVALGATE_JUDGE_API_KEY, EVALGATE_JUDGE_MODEL et EVALGATE_BASE_URL ne sont pas configurés. Le gate a refusé de juger. Ce n'est pas un blocage sur métrique.

Aucune mesure LLM réelle n'existe encore ici. Je ne présente aucun chiffre de fournisseur comme un résultat obtenu dans ce repo.

Premier commentaire : https://github.com/rh0kzy/EvalGate

Headline EN : EvalGate launch, with synthetic demo scores labelled and one fail-closed CI receipt.
