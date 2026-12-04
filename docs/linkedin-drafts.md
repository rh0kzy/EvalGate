# LinkedIn drafts : EvalGate

Brouillons. Aucune publication faite, aucun engagement inventé.

## S1 : concept

EvalGate est un gate de CI pour les RAG. Il garde le retrieval et la génération dans deux colonnes distinctes. Quand une métrique chute au-delà du seuil autorisé, le merge est bloqué.

La baseline est mesurée en CI sur main. Le juge est un vrai LLM, pas un mock.

Sur un RAG de support, quel seuil de recall refusez-vous de négocier ?

Visuel à joindre : `assets/evalgate-baseline.png` ou `assets/evalgate-proof.mp4` (11 s).
#FullStackDeveloper #AIEngineer #RAG #DevOps #OpenSource #GitHubActions

Headline EN : EvalGate keeps retrieval and generation apart, then blocks the merge on a real regression.

## S2 : sneak peek

Joindre `assets/evalgate-blocked.png`. Variante vidéo : `assets/evalgate-proof.mp4`, 11 secondes, générée depuis `assets/evalgate-proof.html` en HTML/CSS/JS. Aucune URL publique n'est publiée ici.

retrieval_recall_at_5 passe de 1.0000 à 0.0000. faithfulness passe de 1.0000 à 0.2727. answer_relevancy passe de 0.9682 à 0.0000. Les trois lignes franchissent leur seuil. Le bandeau dit BLOCKED.

Ces scores viennent d'un juge LLM réel. Le corpus est écrit à la main et publié en CC0, donc synthétique. Les scores ne sont pas synthétiques : ils sont mesurés. Le rapport porte judge_mode http, adapter_mode http, synthetic false, measured true.

Légende à publier avec la capture : "Scorecard d'EvalGate sur une régression de retrieval provoquée exprès. Corpus CC0 synthétique, scores mesurés par un vrai juge LLM. Le gate bloque sur trois métriques."

Headline EN : A red scorecard from a real LLM judge, before the launch.

## S3 : launch

EvalGate est public. Le lien du repo va dans le premier commentaire.

Le gate compare un run candidat à la baseline mesurée en CI sur main. Retrieval et génération restent séparés. Un delta au-delà du seuil bloque le merge.

Baseline mesurée sur main, juge opencode-go hy4-flash via l'endpoint OpenAI-compatible canonique, run utilisé par la PR : https://github.com/rh0kzy/EvalGate/actions/runs/47202610926 :

| Métrique | Baseline | Candidat | Delta | Chute autorisée | Verdict |
|---|---:|---:|---:|---:|---|
| retrieval_recall_at_5 | 1.0000 | 0.0000 | -1.0000 | 0.0500 | BLOCKED |
| faithfulness | 1.0000 | 0.2727 | -0.7273 | 0.0300 | BLOCKED |
| answer_relevancy | 0.9682 | 0.0000 | -0.9682 | 0.0300 | BLOCKED |

Le gate a bloqué la PR 1 en 4m15s, code de sortie 1 (run : https://github.com/rh0kzy/EvalGate/actions/runs/47204629212/job/144605289881). Raisons du gate, à la lettre : "retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500" ; "faithfulness regressed by 0.7273, exceeds allowed drop 0.0300" ; "answer_relevancy regressed by 0.9682, exceeds allowed drop 0.0300".

Le corpus est écrit à la main, CC0, synthétique. Les scores sont des mesures LLM réelles, pas un judge fake. Le rapport porte judge_mode http, adapter_mode http, synthetic false, measured true. Un premier test utilisait un juge fake pour vérifier la mécanique du gate ; ce n'est plus la preuve ici.

Premier commentaire : https://github.com/rh0kzy/EvalGate

Visuels à joindre : `assets/evalgate-blocked.png` et `assets/evalgate-proof.mp4` (11 s, HTML/CSS/JS).
#FullStackDeveloper #AIEngineer #RAG #DevOps #OpenSource #GitHubActions

Headline EN : EvalGate is public. A real LLM judge blocked a PR in 4m15s.
