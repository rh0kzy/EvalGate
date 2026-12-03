# EvalGate — Design doc — 03 déc. 2026

## Intent et why

Aymen Belkadi veut un projet public, démontrable en 15 secondes, qui prouve à un recruteur qu’il sait **évaluer un système RAG/IA** et le mettre sous garde-fou CI — pas seulement appeler une API. EvalGate est un « test de régression pour RAG » : un jeu doré versionné, des métriques séparées (retrieval vs génération), un scorecard web avec diff rouge/vert, et un GitHub Action qui bloque le merge quand la qualité baisse.

Ce design coupe volontairement la boucle « traces de production → nouveaux cas de régression » recommandée dans la recherche initiale : Aymen n’a pas de trafic réel, donc cette boucle serait une fiction. Le jeu doré reste construit à la main et défendable en entretien.

## Goals

- `evalgate run` produit un rapport JSON reproductible à partir d’un jeu doré versionné.
- Un GitHub Action bloque une PR sur une régression définie par des seuils explicites.
- Une interface Next.js montre le diff entre deux runs avec une décision lisible.
- Le dépôt public contient : démo live, repo, README méthodologique, tests + CI, `.env.example`, un tableau avant/après mesuré par Aymen, et une vraie PR bloquée.

## Non-goals

- Pas de dashboard multi-tenant, pas d’auth utilisateur, pas de facturation.
- Pas d’entraînement de modèle, pas de fine-tuning.
- Pas d’ingestion de documents : le RAG testé est une app externe branchée via un adaptateur HTTP.
- Pas de réutilisation des chiffres vendeurs (LangChain 89/52/37 %, Ragas, Mistral) comme résultats personnels.

## Anti-goals

- Un script qui affiche un score unique sans diff ni décision : c’est le clone de tutoriel dénoncé par la recherche.
- Un gate qui « passe » quand une métrique manque ou que le juge tombe : le gate doit échouer fermé.
- Une UI qui affiche des chiffres non mesurés localement.

## Contraintes

- Python ≥ 3.12, FastAPI ≥ 0.115, Pydantic v2, SQLAlchemy 2, Alembic, Ragas (pour les définitions de métriques), Typer, pytest, HTTPX.
- Next.js 15+, Node 20+, TypeScript strict.
- Postgres 16 en production ; SQLite en mémoire pour les tests.
- ChromaDB uniquement comme backend de retrieval de démonstration ; l’adaptateur HTTP permet de tester n’importe quelle app.
- Modèle de juge épinglé via `EVALGATE_JUDGE_MODEL`, `temperature=0`, `seed=42`. Clé API dans `.env` jamais commitée.
- Jeu doré : `data/golden/v<N>.jsonl`, au moins 20 cas avant publication, avec source et droits notés pour chaque cas.
- Seuils : `config/thresholds.yaml` — régression max `retrieval_recall_at_5: 0.05`, `faithfulness: 0.03`, `answer_relevancy: 0.03` ; toute métrique absente = échec fermé.

## Approches considérées

1. **Harness complet (retenu)** : moteur d’éval Python + juge LLM + scorecard Next.js + Action. Coût : 2–3 semaines. Bénéfice : prouve CI, tests, modélisation, écriture technique et produit — les cinq signaux recherchés. C’est le seul choix qui donne une démo visible et une preuve bloquante.
2. **Wrapper fin autour de Ragas/LangSmith + Action** : 3–5 jours, mais le validator a explicitement identifié le risque « réimplémentation vendeur ». Rejeté comme projet-phare ; gardé comme référence de définitions de métriques.
3. **Librairie d’éval sans UI ni CI** : rapide, mais aucune démo en 15 secondes et aucun récit LinkedIn. Rejeté.

Choix : approche 1. Les parties A et B restent utilisables comme validateurs de référence dans les tests, pas comme produit.

## Structure de fichiers

```
EvalGate/
├── api/                 # FastAPI: stockage des runs, endpoints de diff
├── evalgate/            # cœur pur: schemas, adapters, metrics, judge, gate, core
├── cli/                 # Typer CLI utilisé par l'Action
├── action/              # action.yml composite
├── web/                 # Next.js scorecard
├── data/golden/         # jeux dorés versionnés
├── config/thresholds.yaml
├── tests/
├── .github/workflows/eval-gate.yml
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## Ce qui reste au builder

Le fond de chaque fonction est à écrire par l’implémenteur ; le plan fixe les signatures, les noms de fichiers, les valeurs de test et les commandes de vérification. Les choix non fixés (librairie de templates HTTP, style CSS, nom exact des colonnes UI) sont à sa discrétion.

## Handoff

Ce design alimente `docs/superpowers/plans/2026-12-03-evalgate.md`. Aucune implémentation n’est autorisée avant approbation humaine du plan.
