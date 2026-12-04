# LinkedIn : post unique EvalGate

Aymen Belkadi. Un seul post, aucune publication faite, aucune réaction inventée.

## Post à publier

EvalGate a bloqué la PR 1 sur une régression de retrieval mesurée.

retrieval_recall_at_5 passe de 1.0000 sur la baseline à 0.0000 sur le candidat. Chute autorisée : 0.0500. Le job est sorti en code 1 avec cette raison : "retrieval_recall_at_5 regressed by 1.0000, exceeds allowed drop 0.0500" (run : https://github.com/rh0kzy/EvalGate/actions/runs/47204629212/job/144605289881). La baseline a été mesurée en CI sur main (run : https://github.com/rh0kzy/EvalGate/actions/runs/47202610926), avec le juge opencode-go hy4-flash via l'endpoint OpenAI-compatible canonique.

Le corpus est écrit à la main, CC0, synthétique. Les scores sont des mesures LLM réelles, obtenues avec un vrai juge. Le rapport porte judge_mode http, adapter_mode http, synthetic false, measured true.

Sur votre RAG, comment fixez-vous le seuil de chute autorisé avant de laisser le gate bloquer un merge ?

## Visuel à joindre

Joindre `assets/evalgate-proof.mp4` (11 s, généré depuis la carte HTML/CSS/JS). Repli : `assets/evalgate-blocked.png`.

## Hashtags

#FullStackDeveloper #AIEngineer #RAG #DevOps #OpenSource #GitHubActions

## Premier commentaire

https://github.com/rh0kzy/EvalGate

## Headline EN (sous le post)

EvalGate blocks merges on real LLM-judged RAG regressions.

## Audit humanizer appliqué

Dernière passe : aucun emoji, aucun tiret cadratin, aucun « ce n'est pas X mais Y », aucune triade rhétorique, aucune chute slogan, aucune réaction ou résultat inventé. Une observation, une contrainte assumée, une question laissée ouverte. La provenance reste explicite : corpus synthétique, scores mesurés.
