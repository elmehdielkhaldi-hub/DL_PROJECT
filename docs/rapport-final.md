# CyberSOC AI — Rapport du projet

> **Brouillon du 24 décembre 2026.** Il deviendra le `README.md` à la fin du projet. Les parties marquées **À COMPLÉTER** attendent un résultat. Ne jamais les remplir avec une estimation.

Assistant pour les analystes d'un centre de sécurité (SOC). Il aide à trier un incident, à retrouver des preuves dans un graphe de connaissances et à proposer une réponse, qu'un humain doit approuver.

**Équipe :** Mehdi et Hammam (binôme MA), Amine et Ayoub (binôme HA). **Remise :** 1er janvier 2027.

## 1. Résultats principaux

| Question | Réponse mesurée |
|---|---|
| Un petit modèle non entraîné sait-il trier les incidents ? | Phi-3.5-mini : non. Macro F1 de 0,207, contre 0,652 pour une règle simple |
| Le graphe retrouve-t-il les bonnes preuves ? | Recall@5 moyen de 93,3 % et MRR de 0,90, sur 15 questions ciblées |
| Quelle optimisation accélère le plus un incident ? | Le KV cache : temps divisé par 3,8 pour 32 tokens |
| Les contrôles arrêtent-ils un modèle trompé ? | 21 attaques synthétiques sur 25 bloquées, 1 retenue pour un humain, 3 passées |
| Qwen fait-il mieux que Phi ? | **À COMPLÉTER (MA)** |
| Le fine-tuning améliore-t-il le modèle ? | **À COMPLÉTER (MA, puis Amine)** |
| Quel mode de RAG est le meilleur ? | **À COMPLÉTER (MA et HA)** |

## 2. Architecture

```mermaid
flowchart LR
    A[Alerte] --> T[Triage]
    T --> R[RAG]
    T --> K[Knowledge Graph]
    K --> TI[Threat Intelligence]
    R --> I[Investigation]
    TI --> I
    I --> P[Response]
    P --> G{Contrôle et<br/>accord humain}
    G -->|approuvé| X[Exécution simulée]
    G -->|refusé| J[(Journal d'audit)]
    X --> J
    N[(Neo4j)] --> K
    C[(ChromaDB)] --> R
    S[(ATT&CK et CISA KEV<br/>copies vérifiées)] --> TI
```

C'est l'architecture visée. État de chaque agent :

| Agent | Responsable | État |
|---|---|---|
| Knowledge Graph | Ayoub | Fait, testé sur Neo4j |
| Threat Intelligence | Amine | Fait, testé sur Neo4j |
| Investigation | Ayoub | **À COMPLÉTER** |
| Triage, RAG, Response | MA | **À COMPLÉTER** |
| Workflow commun des six agents | MA et HA | **À COMPLÉTER** |

Technologies : FastAPI, React, PostgreSQL, ChromaDB, Neo4j, LangGraph, llama.cpp, MLflow, Docker Compose et GitHub Actions. Les modèles sont mesurés sur Kaggle avec un GPU Tesla T4.

## 3. Données

Nous utilisons un échantillon de **Microsoft GUIDE**, un jeu d'incidents réels et anonymisés. Chaque incident est résumé en texte, sans sa réponse. Le modèle doit choisir entre `TruePositive`, `BenignPositive` et `FalsePositive`.

| Partition | Incidents | Usage |
|---|---:|---|
| `train` | 6 000 (équilibré) | Fine-tuning et graphe |
| `val` | 500 | Comparer les modèles |
| `test` | 500 | Ouvert une seule fois, à la fin |

Aucun incident n'est dans deux partitions. En revanche, les résumés sont courts : 63,6 % des textes de `val` existent aussi dans `train`, et 6,2 % des textes distincts de `train` ont plusieurs étiquettes. Un score parfait est donc impossible.

Détails : [préparation du dataset](report/01-dataset.md).

## 4. Benchmark des modèles

Tous les modèles reçoivent le même prompt, les mêmes 500 incidents de `val` et le même matériel. Une réponse illisible compte comme une erreur.

| Mesure | Règle du détecteur | Phi-3.5-mini | Qwen |
|---|---:|---:|---:|
| Accuracy | 67,8 % | 26,2 % | **À COMPLÉTER** |
| Macro F1 | 0,652 | 0,207 | **À COMPLÉTER** |
| JSON strict | sans objet | 0 % | **À COMPLÉTER** |
| Hallucination | sans objet | 0 sur 151 réponses vérifiables | **À COMPLÉTER** |
| Latence moyenne | sans objet | 1,41 s | **À COMPLÉTER** |
| Premier token | sans objet | 0,15 s | **À COMPLÉTER** |
| Débit | sans objet | 22,8 tokens/s | **À COMPLÉTER** |
| Mémoire GPU maximale | sans objet | 7,32 Gio | **À COMPLÉTER** |

![Matrice de confusion de Phi](images/03-phi-val.png)

Phi répond `TruePositive` pour 436 incidents sur 500, alors que 107 le sont. Il cite des faits exacts, mais en tire souvent une mauvaise conclusion.

Détails : [benchmark Phi](report/03-phi-benchmark.md) et [protocole commun](protocole-comparaison-modeles.md).

### Modèle de base ou fine-tuné

**À COMPLÉTER** : modèle choisi et raison, réglages QLoRA, courbes (MA), puis comparaison sur `test` (Amine).

## 5. Graphe de connaissances et RAG

Le graphe Neo4j réunit GUIDE, MITRE ATT&CK 20.1, CISA KEV et CWE : **50 709 nœuds et 101 667 relations**. Il relie des alertes qui partagent un compte, une adresse IP ou une machine, et donne les tactiques et mesures de protection associées à une technique.

![Deux alertes qui partagent un compte et une IP](images/03-correlation.png)

La recherche a été évaluée sur 15 questions, avec 37 sources attendues fixées avant la recherche.

| Mode | Recall@5 | MRR | Questions |
|---|---:|---:|---:|
| Graph RAG | 93,3 % | 0,90 | 15 |
| Sans RAG | sans objet | sans objet | |
| Vector RAG | **À COMPLÉTER** | **À COMPLÉTER** | |
| Hybrid RAG | **À COMPLÉTER** | **À COMPLÉTER** | |

La qualité des réponses des quatre modes, y compris sans RAG, reste **À COMPLÉTER**.

Ces 15 questions ciblent des cas qui ont au plus 4 alertes voisines. Le score serait sans doute plus faible sur une alerte très connectée.

Détails : [graphe](report/02-knowledge-graph.md), [recherche](report/03-graph-rag.md), [évaluation](report/06-graph-evaluation.md).

## 6. Agents

**Knowledge Graph** interroge Neo4j avec des requêtes fixes. Le modèle ne peut pas écrire de requête. L'agent conserve les 15 classements de l'évaluation. Détails : [rapport](report/07-knowledge-graph-agent.md).

**Threat Intelligence** cherche les techniques et les CVE dans des copies locales vérifiées. Sur les 9 473 alertes d'entraînement qui ont une technique, il en documente au moins une pour 9 452. Il n'utilise pas de modèle. Détails : [rapport](report/08-threat-intelligence.md).

![Exemple de l'agent Threat Intelligence](images/08-threat-intel-demo.png)

**Investigation, Triage, RAG et Response : À COMPLÉTER.**

### Un agent ou plusieurs

**À COMPLÉTER (MA et HA)** : mêmes alertes, qualité, latence et erreurs.

## 7. Optimisation de l'inférence

Mesures avec Phi-3.5-mini sur Tesla T4.

![KV cache et batching](images/09-serving.png)

| Technique | Effet mesuré |
|---|---|
| KV cache | × 3,8 pour 32 tokens, × 4,7 pour 128 tokens |
| Batching par 8 | Débit × 3,9, mais 2,8 s d'attente au lieu de 1,35 s |
| Prefix caching | Premier token 34 % plus rapide |
| Attention SDPA | 5 % plus rapide par lot de 8 |
| Flash Attention 2 | Non mesurée : la version officielle ne prend pas en charge le T4 |
| FP16, INT8 et INT4 | **À COMPLÉTER (MA)** |
| Serveur optimisé (vLLM ou llama.cpp) | Non mesuré |

Le batching change certaines réponses. Les modèles sont donc comparés avec un incident à la fois. Détails : [rapport](report/09-serving.md).

## 8. Sécurité

| Risque | Protection | État |
|---|---|---|
| Injection directe ou dans un log | Format strict, sources vérifiées, le modèle ne lance rien | Testé hors workflow |
| Document empoisonné | Liste de documents validés et empreinte SHA-256 | Testé, utilisé par Threat Intelligence |
| Fuite de secret | Masquage des formats connus | Testé hors workflow |
| Outil dangereux | Quatre actions autorisées, paramètres contrôlés | Testé hors workflow |
| Excès d'autonomie | Accord humain, valable une fois, exécution simulée | Testé hors workflow |
| Manque de traces | Journal où chaque ligne est liée à la précédente | Testé hors workflow |
| Jailbreak du modèle | **À COMPLÉTER** : à mesurer sur le modèle final | |

Les tests supposent que le modèle est déjà trompé. Sur 25 attaques, 21 sont bloquées, 1 attend un humain et **3 passent** : une fausse conclusion qui cite une vraie source, un document déjà malveillant quand on le valide, et un secret encodé. Sur 10 demandes normales, 2 sont bloquées à tort.

Détails : [contrôles](report/04-securite.md) et [tests d'attaque](report/10-tests-securite.md).

## 9. LLMOps

Les versions du modèle, du dataset, du prompt et des sources sont fixées et vérifiées par empreinte ou par commit. GitHub Actions lance les tests à chaque pull request.

**À COMPLÉTER** : suivi des expériences dans MLflow (MA), traces des agents dans Langfuse (Ayoub).

## 10. Application et démonstration

Le socle affiche deux alertes de démonstration dans React, via FastAPI et PostgreSQL.

**À COMPLÉTER** : page de triage et d'approbation (MA), pages Graphe et Investigation (Ayoub), captures et lien de la vidéo.

## 11. Installation

```bash
git clone https://github.com/elmehdielkhaldi-hub/DL_PROJECT.git
cd DL_PROJECT
make setup
```

Le tableau de bord s'ouvre sur http://127.0.0.1:3000. Guides : [README actuel](../README.md), [dataset](dataset.md), [Neo4j sous WSL](threat-intelligence-agent.md), [graphe](graph-schema.md).

```bash
python -m pytest -q      # 180 tests
ruff check .
```

## 12. Limites

- Les résumés GUIDE sont courts et anonymisés : le modèle apprend à classer, pas à enquêter.
- Avec 500 incidents, l'incertitude sur l'accuracy est de l'ordre de 4 points.
- Chaque mesure de modèle vient d'une seule exécution, avec un seul prompt.
- Les questions du graphe et les attaques ont été écrites par l'équipe. Leurs scores ne prédisent pas le comportement en production.
- Les actions de réponse sont simulées. L'analyste n'est pas encore authentifié.

## 13. Suivi du cahier des charges

| Expérience demandée | État |
|---|---|
| Qwen ou Phi | Phi fait, Qwen **À COMPLÉTER** |
| Base ou fine-tuné | **À COMPLÉTER** |
| Sans RAG, Vector, Graph ou Hybrid | Recherche Graph faite, reste **À COMPLÉTER** |
| FP16, INT8 ou INT4 | **À COMPLÉTER** |
| Avec ou sans KV cache | Fait |
| Un agent ou plusieurs | **À COMPLÉTER** |
| Sécurité et audit | Contrôles et tests faits, à brancher |
