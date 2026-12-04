# LinkedIn : post unique EvalGate

Aymen Belkadi. Un seul post, aucune publication faite, aucune réaction inventée.

## Post à publier

EvalGate a bloqué la PR 1 sur trois régressions mesurées par un vrai juge LLM.

retrieval_recall_at_5 passe de 1.0000 à 0.0000 (delta -1.0000, seuil 0.0500). faithfulness de 1.0000 à 0.2727 (delta -0.7273, seuil 0.0300). answer_relevancy de 0.9682 à 0.0000 (delta -0.9682, seuil 0.0300). Le job est sorti en code 1 en 4m15s (run : https://github.com/rh0kzy/EvalGate/actions/runs/47204629212/job/144605289881). La baseline a été mesurée en CI sur main (run : https://github.com/rh0kzy/EvalGate/actions/runs/47202610926), avec le juge opencode-go hy4-flash via l'endpoint OpenAI-compatible canonique.

Le corpus est écrit à la main, CC0, synthétique. Les scores sont des mesures LLM réelles, obtenues avec un vrai juge. Le rapport porte judge_mode http, adapter_mode http, synthetic false, measured true.

Sur votre RAG, comment fixez-vous le seuil de chute autorisé avant de laisser le gate bloquer un merge ?

## Visuel à joindre

Joindre `assets/evalgate-story.mp4` : film de 12 s en 5 scènes, généré en HTML/CSS/JS depuis `assets/evalgate-story.html`. Repli : `assets/evalgate-blocked.png`.

## Hashtags

#FullStackDeveloper #AIEngineer #RAG #DevOps #OpenSource #GitHubActions

## Premier commentaire

https://github.com/rh0kzy/EvalGate

## Headline EN (sous le post)

EvalGate blocks merges on real LLM-judged RAG regressions.

## Audit humanizer appliqué

Dernière passe : aucun emoji, aucun tiret cadratin, aucun « ce n'est pas X mais Y », aucune triade rhétorique, aucune chute slogan, aucune réaction ou résultat inventé. Une observation, une contrainte assumée, une question laissée ouverte. La provenance reste explicite : corpus synthétique, scores mesurés.
