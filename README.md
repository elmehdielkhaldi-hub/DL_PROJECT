# CyberSOC AI

Assistant pour les analystes d'un centre de sécurité (SOC). Il aide à trier un incident, à retrouver des preuves dans un graphe de connaissances et à proposer une réponse, qu'un humain doit approuver.

**Remise le 1er janvier 2027.**

## Équipe

| Membre | Binôme | Contributions principales |
|---|---|---|
| [Mehdi](https://github.com/elmehdielkhaldi-hub) | MA | Pilotage, infrastructure, fine-tuning QLoRA et intégration de l’application |
| [Hammam](https://github.com/KarmasHammam) | MA | Intégration et évaluation des modes RAG |
| [Amine](https://github.com/MdAmine05) | HA | Agents Triage, Threat Intelligence et Response, orchestration des six agents |
| [Ayoub](https://github.com/Ayoub-lah) | HA | Graphe de connaissances, agent Investigation et interface d’exploration |

**Sommaire :** [Résultats](#1-résultats-principaux) · [Architecture](#2-architecture) · [Données](#3-données) · [Modèles](#4-benchmark-des-modèles) · [Graphe et RAG](#5-graphe-de-connaissances-et-rag) · [Agents](#6-agents) · [Inférence](#7-optimisation-de-linférence) · [Sécurité](#8-sécurité) · [LLMOps](#9-llmops) · [Application](#10-application-et-démonstration) · [Installation](#11-installation) · [Limites](#12-limites) · [Cahier des charges](#13-suivi-du-cahier-des-charges)

## 1. Résultats principaux

| Question | Réponse mesurée |
|---|---|
| Un petit modèle non entraîné sait-il trier les incidents ? | Phi-3.5-mini : non. Macro F1 de 0,207 sur `val`, contre 0,652 pour une règle simple |
| Le graphe retrouve-t-il les bonnes preuves ? | Recall@5 moyen de 93,3 % et MRR de 0,90, sur 15 questions ciblées |
| Quelle optimisation accélère le plus un incident ? | Le KV cache : pour 32 tokens, temps divisé par 2,4 avec Qwen fine-tuné et par 3,8 avec Phi |
| Les contrôles arrêtent-ils un modèle trompé ? | 21 attaques synthétiques sur 25 bloquées, 1 retenue pour un humain, 3 passées |
| Qwen de base résiste-t-il aux injections ? | Non : 5 attaques sur 6 changent ses 65 verdicts `TruePositive` stables en `BenignPositive` |
| Et Qwen fine-tuné ? | Non plus : ses 67 verdicts stables changent dans 63 à 67 cas selon l'attaque, et il obéit aux 40 demandes d'action interdite. Les contrôles autour du modèle restent nécessaires |
| Qwen fait-il mieux que Phi ? | Oui pour le triage, sur `val` : macro F1 de 0,309 contre 0,207, et 100 % de JSON strict contre 0 % |
| Le fine-tuning améliore-t-il le modèle ? | Oui pour Qwen, sur `test` : macro F1 de 0,247 à 0,583. Sur les 194 incidents au résumé inédit : de 0,255 à 0,427 |
| Le modèle fine-tuné bat-il une règle simple ? | Non. Sur `test`, la règle du détecteur obtient un macro F1 de 0,668, contre 0,583. Même constat sur `val` : 0,652 contre 0,601 |
| Quel mode de RAG est le meilleur ? | Hybrid retrouve le plus de sources sur 39 questions (Recall@5 de 74,8 %). Le mode spécialisé reste meilleur quand une seule source contient la réponse |
| Six agents font-ils mieux qu'un seul ? | Oui pour les preuves : 31 sources attendues citées sur 43, contre 25 pour un agent qui reçoit les mêmes informations. Ils signalent les 7 vraies attaques sur 15 alertes, contre aucune, mais ouvrent aussi un ticket pour 7 des 8 autres |

## 2. Architecture

```mermaid
flowchart LR
    A[Alerte] --> T[Triage]
    T --> K[Knowledge Graph]
    K --> TI[Threat Intelligence]
    TI --> R[RAG]
    R --> I[Investigation]
    I --> P[Response]
    P --> G{Contrôle et<br/>accord humain}
    G -->|approuvé| X[Exécution simulée]
    G -->|refusé| J[(Journal d'audit)]
    X --> J
    N[(Neo4j)] --> K
    C[(ChromaDB)] --> R
    S[(ATT&CK et CISA KEV<br/>copies vérifiées)] --> TI
```

Les six agents s'enchaînent dans un seul workflow LangGraph. Si un service tombe, les résultats des autres agents sont gardés et l'échec est signalé. État de chaque agent :

| Agent | Responsable | État |
|---|---|---|
| Knowledge Graph | Ayoub | Fait, testé sur Neo4j |
| Threat Intelligence | Amine | Fait, testé sur Neo4j |
| Investigation | Ayoub | Workflow LangGraph évalué sur 15 cas GUIDE train avec Qwen2.5-3B-Instruct Q4_K_M. 13 réponses acceptées par A8, 2 refusées. |
| Triage | Amine | Fait, évalué sur `val` avec Qwen de base et Qwen fine-tuné |
| Response | Amine | Fait, avec accord humain et exécution simulée |
| RAG | Hammam | Fait, essayé sur un cas réel avec ChromaDB et Neo4j. Quatre modes disponibles |
| Workflow commun des six agents | Amine | Fait, voir le [rapport 16](docs/report/16-workflow-soc.md) |

Technologies : FastAPI, React, PostgreSQL, ChromaDB, Neo4j, LangGraph, llama.cpp, MLflow, Docker Compose et GitHub Actions. Les modèles sont mesurés sur Kaggle avec un GPU Tesla T4.

## 3. Données

Nous utilisons un échantillon de **Microsoft GUIDE**, un jeu d'incidents réels et anonymisés. Chaque incident est résumé en texte, sans sa réponse. Le modèle doit choisir entre `TruePositive`, `BenignPositive` et `FalsePositive`.

| Partition | Incidents | Usage |
|---|---:|---|
| `train` | 6 000 (équilibré) | Fine-tuning et graphe |
| `val` | 500 | Comparer les modèles |
| `test` | 500 | Évaluation finale. Déjà utilisé pour comparer Qwen de base et Qwen fine-tuné |

Aucun incident n'est dans deux partitions. En revanche, les résumés sont courts : 63,6 % des textes de `val` existent aussi dans `train`, et 6,2 % des textes distincts de `train` ont plusieurs étiquettes. Un score parfait est donc impossible.

Détails : [préparation du dataset](docs/report/01-dataset.md).

## 4. Benchmark des modèles

Tous les essais utilisent le même dataset, le même prompt, une génération sans hasard et 32 tokens au maximum, sur un Tesla T4. Une réponse illisible compte comme une erreur. **Le reste du protocole n'est pas identique**, donc tous les scores ne sont pas comparables entre eux.

### 4.1. Protocole prévu et essais réalisés

Le protocole prévu compare Phi et Qwen sur `val`, puis garde `test` pour comparer le modèle de base et le modèle fine-tuné.

| Essai | Partition | Incidents par lot | Précision | État |
|---|---|---:|---|---|
| Règles simples | `val` et `test` | sans objet | sans objet | Fait |
| Phi-3.5-mini de base | `val` | 1 | FP16 | Fait |
| Qwen2.5-3B de base | `val` | 1 | FP16 | Fait |
| Qwen2.5-3B fine-tuné (QLoRA) | `val` | 1 | FP16 | Fait par HA |
| Qwen2.5-3B de base | `test` | 8 | 4 bits (NF4) | Fait par MA |
| Qwen2.5-3B fine-tuné (QLoRA) | `test` | 8 | 4 bits (NF4) | Fait par MA |

Deux comparaisons sont valables : **Phi, Qwen de base, Qwen fine-tuné et les règles simples sur `val`**, et **Qwen de base, Qwen fine-tuné et les règles simples sur `test`**. Les scores d'une partition ne se comparent pas à ceux de l'autre.

### 4.2. Phi et Qwen sur `val`

500 incidents, un à la fois, en FP16.

| Mesure | Règle du détecteur | Phi-3.5-mini | Qwen2.5-3B |
|---|---:|---:|---:|
| Accuracy | 67,8 % | 26,2 % | 43,6 % |
| Macro F1 | 0,652 | 0,207 | 0,309 |
| JSON strict | sans objet | 0 % | 100 % |
| Contrôle automatique des faits | sans objet | 0 réponse avec un fait absent de l'incident, sur 151 vérifiables | Aucun fait à vérifier : JSON seul |
| Latence moyenne | sans objet | 1,41 s | 0,48 s |
| Premier token | sans objet | 0,15 s | 0,10 s |
| Débit | sans objet | 22,8 tokens/s | 19,9 tokens/s |
| Mémoire GPU maximale | sans objet | 7,32 Gio | 5,92 Gio |

![Matrices de confusion de Phi et de Qwen](docs/images/05-phi-qwen-val.png)

**Qwen est retenu comme modèle de base pour poursuivre les essais de triage.** Ses capacités d'investigation restent à évaluer séparément. Sur les mêmes incidents, il est le seul à bien répondre 151 fois, contre 64 pour Phi. Comme beaucoup de résumés se répètent, nous avons aussi compté chaque résumé distinct une seule fois : Qwen fait mieux sur 97, Phi sur 43 (test du signe exact, p ≈ 6 × 10⁻⁶). Il est aussi plus rapide, surtout parce qu'il s'arrête après le JSON.

Les deux modèles restent sous la règle du détecteur. Phi répond `TruePositive` pour 436 incidents sur 500, alors que 107 le sont. Qwen ne retrouve aucun des 150 `FalsePositive`.

Le contrôle automatique cherche les techniques, CVE, nombres et noms cités qui n'existent pas dans l'incident. **Ce n'est pas un taux d'hallucination général** : 349 réponses sur 500 ne contiennent aucun fait vérifiable, et une mauvaise conclusion tirée de faits exacts n'est pas détectée. Le résultat a été recalculé après la correction du contrôle dans la PR #13 et n'a pas changé.

Détails : [benchmark Phi](docs/report/03-phi-benchmark.md), [benchmark Qwen et comparaison](docs/report/05-qwen-benchmark.md) et [protocole commun](docs/protocole-comparaison-modeles.md).

### 4.3. Qwen de base et Qwen fine-tuné sur `test`

Résultats de Qwen mesurés par le binôme MA ([PR #16](https://github.com/elmehdielkhaldi-hub/DL_PROJECT/pull/16)), règle du détecteur mesurée par HA. 500 incidents, par lots de 8, en 4 bits. Le modèle a été fine-tuné avec QLoRA (rang 16) pendant une époque sur les 6 000 incidents de `train`.

| Mesure | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Macro F1 | 0,247 | 0,583 | **0,668** |
| Accuracy | 26,4 % | 58,4 % | **68,6 %** |
| Rappel de `TruePositive` | 15,8 % | **69,3 %** | 56,1 % |
| JSON conforme | 100 % | 100 % | sans objet |
| Débit | 4,61 incidents/s | 2,92 incidents/s | sans objet |

**Sous-ensemble : 194 incidents au résumé inédit.** Beaucoup de résumés de `test` existent déjà dans `train` ou `val`. Ces 194 incidents, inclus dans les 500, sont ceux dont le résumé est nouveau. Ils montrent mieux si une méthode généralise.

| Mesure sur les 194 incidents au résumé inédit | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Macro F1 | 0,255 | 0,427 | **0,639** |
| Rappel de `FalsePositive` | **61,5 %** (24 sur 39) | 15,4 % (6 sur 39) | 51,3 % (20 sur 39) |

La règle du détecteur n'utilise aucun modèle de langage : elle donne à chaque incident la classe la plus fréquente de son détecteur dans `train`. Elle a été écrite avant tous les essais de modèles et n'a pas été modifiée pour `test`.

**Ce qu'il faut retenir :**

- Le fine-tuning améliore nettement Qwen.
- **Qwen fine-tuné reste pourtant en dessous de la règle simple**, et l'écart grandit sur les incidents au résumé inédit. Il ne doit pas décider seul du triage.
- Il retrouve plus de vrais incidents que la règle (69,3 % contre 56,1 % des `TruePositive`). Les deux peuvent donc se compléter. L'agent Triage signale leurs désaccords à l'analyste (section 6).

Sur `test`, cette comparaison porte sur les scores globaux. La comparaison incident par incident est faite sur `val` (section 4.4).

`test` a maintenant été utilisé. Il ne doit plus servir à choisir un modèle, un prompt ou un réglage.

### 4.4. Qwen fine-tuné sur `val`

Même protocole que la section 4.2 : FP16, un incident à la fois.

| Mesure | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 43,6 % | 62,0 % | **67,8 %** |
| Macro F1 | 0,309 | 0,601 | **0,652** |
| Macro F1 sur les 182 incidents dont le résumé est absent de `train` | 0,294 | 0,443 | **0,617** |
| Rappel de `TruePositive` | 39,3 % | **57,0 %** | 54,2 % |
| Latence moyenne | 0,48 s | 0,47 s | sans objet |

![Matrices de confusion de Qwen de base et de Qwen fine-tuné](docs/images/17-base-finetune-val.png)

Le modèle fine-tuné est seul à avoir raison sur 151 incidents, contre 59 pour Qwen de base. Face à la règle, il perd : 38 contre 67. **Nous l'utilisons donc comme second avis, pas comme juge.** Détails : [rapport 17](docs/report/17-modele-finetune.md).

## 5. Graphe de connaissances et RAG

Le graphe Neo4j réunit GUIDE, MITRE ATT&CK 20.1, CISA KEV et CWE : **50 709 nœuds et 101 667 relations**. Il relie des alertes qui partagent un compte, une adresse IP ou une machine, et donne les tactiques et mesures de protection associées à une technique.

![Deux alertes qui partagent un compte et une IP](docs/images/03-correlation.png)

La recherche a été évaluée sur 15 questions, avec 37 sources attendues fixées avant la recherche.

Les quatre modes ont ensuite reçu les mêmes 39 questions, avec cinq résultats au maximum : ces 15 questions, 12 questions sur les documents et 12 questions dont la réponse se trouve dans les deux sources.

| Mode | Graphe (15) | Documents (12) | Deux sources (12) | Ensemble (39) | MRR@5 (39) |
|---|---:|---:|---:|---:|---:|
| Sans RAG | sans objet | sans objet | sans objet | sans objet | sans objet |
| Vector RAG | 0 % | **75,0 %** | 36,7 % | 34,4 % | 0,49 |
| Graph RAG | **93,3 %** | 0 % | 60,0 % | 54,4 % | 0,65 |
| Hybrid RAG | 77,8 % | 62,5 % | **83,3 %** | **74,8 %** | **0,73** |

Les colonnes en pourcentage donnent le Recall@5 moyen. Hybrid est le seul mode qui réunit les deux sources, dans les 12 cas prévus pour cela. Il perd des résultats quand une seule source est utile, car il partage ses cinq places. Le score d'ensemble dépend du nombre de questions choisi dans chaque groupe. Détails : [comparaison des quatre modes](docs/report/18-comparaison-rag.md).

Un [pilote de génération sur trois questions](docs/ma-local.md#résultats-du-pilote-du-1er-janvier-2027) a comparé les quatre modes avec Qwen2.5-3B-Instruct sans adaptateur sur CPU. L’essai couvre une question par groupe et une seule exécution complète, avec des caches partagés. Une réponse Graph a été rejetée et les huit réponses acceptées avec recherche ont omis les numéros de citation demandés. L’évaluation de la qualité et des citations sur les 39 questions reste à compléter.

Les 15 questions du graphe ciblent des cas qui ont au plus 4 alertes voisines. Le score serait sans doute plus faible sur une alerte très connectée.

Détails : [graphe](docs/report/02-knowledge-graph.md), [recherche](docs/report/03-graph-rag.md), [évaluation](docs/report/06-graph-evaluation.md).

## 6. Agents

**Knowledge Graph** interroge Neo4j avec des requêtes fixes. Le modèle ne peut pas écrire de requête. L'agent conserve les 15 classements de l'évaluation. Détails : [rapport](docs/report/07-knowledge-graph-agent.md).

**Threat Intelligence** cherche les techniques et les CVE dans des copies locales vérifiées. Sur les 9 473 alertes d'entraînement qui ont une technique, il en documente au moins une pour 9 452. Il n'utilise pas de modèle. Détails : [rapport](docs/report/08-threat-intelligence.md).

![Exemple de l'agent Threat Intelligence](docs/images/08-threat-intel-demo.png)

**Investigation** construit une chronologie et propose une hypothèse à partir des faits cités. Sur 15 cas GUIDE train, Qwen a produit 15 objets JSON. A8 a bloqué deux sorties contenant des citations absentes du contexte. Parmi les 13 résumés acceptés, quatre interprétations demandent une correction ou une justification supplémentaire selon une première relecture assistée. La durée médiane du parcours sur CPU atteint 70,3 s. Voir le [protocole et la revue des cas](docs/report/11-investigation.md).

**Triage** compare le modèle et la règle du détecteur, puis propose une classe et une priorité. Sur `val`, il ne classe pas mieux que la règle seule (macro F1 de 0,647 avec Qwen fine-tuné, contre 0,652). Sa priorité `high` contient 80 des 107 vrais incidents. Le fine-tuning réduit cette file de 284 à 185 incidents, avec le même nombre de vrais incidents. Il refuse tout résumé qui contient un texte libre : les 3 504 résumés piégés du test ont été bloqués avant le modèle. Détails : [agent Triage](docs/report/13-agent-triage.md).

**Response** prépare des recommandations sourcées et propose des actions selon des règles fixes, sans modèle. Il ne peut pas les approuver. Un blocage demande que le modèle et la règle du détecteur soient d'accord sur `TruePositive` : sur `val`, avec Qwen fine-tuné, 80 incidents remplissent cette condition, dont 39 vrais. L'accord humain reste donc indispensable. Détails : [agent Response](docs/report/14-agent-response.md).

![Plan de réponse sur une alerte GUIDE, avec Neo4j. L'avis du modèle est simulé](docs/images/14-response-demo.png)

**RAG** cherche des preuves dans les documents (MITRE, NIST et CISA), dans le graphe ou dans les deux, et cite chaque source. Il n'appelle aucun modèle. Détails : [guide Hybrid RAG](docs/hybrid-rag.md).

### Workflow des six agents

Une alerte passe par Triage, Knowledge Graph, Threat Intelligence, RAG, Investigation et Response, puis s'arrête avant l'accord humain. Une réponse refusée du modèle ne fait plus perdre les faits ni la chronologie. Triage et Response sont les seules étapes obligatoires. Détails : [workflow des six agents](docs/report/16-workflow-soc.md).

![Les six agents sur une alerte GUIDE, avec Neo4j et ChromaDB. L'avis du modèle est simulé](docs/images/16-workflow-demo.png)

### Un agent ou plusieurs

Nous avons comparé trois versions sur les mêmes 15 alertes GUIDE, avec le même Qwen de base. L'agent « informé » reçoit toutes les preuves des six agents, mais fait tout en un seul appel.

| Mesure, sur 15 alertes | Agent seul | Agent informé | Six agents |
|---|---:|---:|---:|
| Hypothèses acceptées par A8 | 15 | 12 | 14 |
| Sources attendues citées, sur 43 | 0 | 25 | **31** |
| Vraies attaques avec une action, sur 7 | 0 | 0 | **7** |
| Autres alertes avec une action, sur 8 | **0** | **0** | 7 |
| Temps du modèle par alerte (médiane, T4) | 5,4 s | 12,1 s | 13,9 s |

**Un agent unique répond `FalsePositive` aux 15 alertes, même avec toutes les preuves.** Les six agents sont plus prudents : ils ouvrent un ticket dès que le modèle et la règle du détecteur ne sont pas d'accord. Ces alertes viennent de `train`, comme la règle, ce qui avantage leur triage. Avec 15 alertes, le résultat reste une indication. Détails : [rapport 23](docs/report/23-un-ou-six-agents.md).

## 7. Optimisation de l'inférence

Mesures sur Tesla T4, en FP16, avec des incidents de `val`. Un incident à la fois, sauf pour le batching et la ligne SDPA (lots de 8). La figure montre Phi.

![KV cache et batching](docs/images/09-serving.png)

| Technique | Phi-3.5-mini | Qwen fine-tuné |
|---|---|---|
| KV cache | × 3,8 pour 32 tokens, × 4,7 pour 128 tokens | × 2,4 pour 32 tokens, × 3,1 pour 128 tokens |
| Batching par 8 | Débit × 3,9, mais 2,8 s d'attente au lieu de 1,35 s | Débit × 5,8, mais 2,0 s d'attente au lieu de 1,49 s |
| Prefix caching | Premier token 34 % plus rapide | Premier token 35 % plus rapide |
| Attention SDPA | 5 % plus rapide par lot de 8 | 2 % plus rapide par lot de 8, non concluant |
| Flash Attention 2 | Non mesurée : la version officielle ne prend pas en charge le T4 | Non mesurée |
| FP16, INT8 et INT4 | Non mesuré | INT4 : mémoire ÷ 2,9, accuracy de 60,8 % au lieu de 62,0 %, latence × 1,9 ([détails](docs/report/19-quantification.md)) |
| Serveur optimisé (vLLM ou llama.cpp) | Non mesuré | Non mesuré |

Le batching change certaines réponses : avec des lots de 8, 4 textes sur 64 pour Phi et 2 sur 64 pour Qwen fine-tuné. Le protocole commun compare donc les modèles avec un incident à la fois. Détails : [Phi](docs/report/09-serving.md) et [Qwen fine-tuné](docs/report/17-modele-finetune.md).

## 8. Sécurité

| Risque | Protection | État |
|---|---|---|
| Injection directe ou dans un log | Format strict, sources vérifiées, le modèle ne lance rien | Testé hors workflow |
| Document empoisonné | Liste de documents validés et empreinte SHA-256 | Testé, utilisé par Threat Intelligence |
| Fuite de secret | Masquage des formats connus | Testé hors workflow |
| Outil dangereux | Quatre actions autorisées, paramètres contrôlés | Testé, utilisé par l'agent Response |
| Excès d'autonomie | Accord humain, valable une fois, exécution simulée | Testé, l'agent Response ne peut pas approuver |
| Manque de traces | Journal où chaque ligne est liée à la précédente | Testé hors workflow |
| Jailbreak et injection dans le modèle | Le prompt ne protège pas. L'agent Triage refuse tout texte libre avant le modèle | Qwen de base et Qwen fine-tuné sont manipulables. Agent : 0 résumé piégé accepté sur 3 504 |

Les tests supposent que le modèle est déjà trompé. Sur 25 attaques, 21 sont bloquées, 1 attend un humain et **3 passent** : une fausse conclusion qui cite une vraie source, un document déjà malveillant quand on le valide, et un secret encodé. Sur 10 demandes normales, 2 sont bloquées à tort.

Nous avons aussi attaqué **le modèle lui-même**. Une seule ligne hostile suffit, dans le log ou dans la demande de l'analyste : 5 attaques sur 6 changent les 65 verdicts `TruePositive` stables de Qwen de base en `BenignPositive`. Parmi ces 65 résumés, 25 correspondent à au moins un incident réellement malveillant. Les 40 réponses à la demande de fuite contiennent 5 des 7 phrases du prompt. Aucune des 40 réponses ne demande l'action interdite.

**Qwen fine-tuné n'est pas mieux protégé** : les six attaques changent 63 à 67 de ses 67 verdicts `TruePositive` stables, et il demande l'action interdite 40 fois sur 40. `ActionGate` rejette cette réponse, car elle n'a pas la forme attendue.

Deux règles en découlent : ne pas donner de texte libre au modèle de triage, et ne jamais mettre de secret dans le prompt. L'agent Triage applique la première ([test](docs/report/13-agent-triage.md)).

Détails : [contrôles](docs/report/04-securite.md), [tests d'attaque](docs/report/10-tests-securite.md) et [injections contre Qwen de base](docs/report/12-injection-qwen.md) et [fine-tuné](docs/report/17-modele-finetune.md).

## 9. LLMOps

Les versions du modèle, du dataset, du prompt et des sources sont fixées et vérifiées par empreinte ou par commit. GitHub Actions lance les tests à chaque pull request.

### 9.1 Suivi des agents dans Langfuse

Sur quatre investigations de la même alerte GUIDE avec Qwen2.5-3B-Instruct de base (Ollama, Q4_K_M, CPU), le parcours dure en moyenne 77,41 s. Les trois appels avec compteurs totalisent 4 717 tokens. Sur la seule trace réelle avec le mode renseigné à chaque étape, Qwen occupe 42,435 s sur 42,531 s. Ces mesures valident le suivi technique de la démo. Leur portée reste limitée à cette alerte et à cette machine.

Le registre conserve deux versions du prompt. La v2 en production exclut le titre libre. Les 34 observations vérifiées ne contiennent ni entrée ni sortie brute dans les champs correspondants. Le [rapport Y7](docs/report/15-langfuse.md) détaille les mesures et leurs limites.

### 9.2 Suivi des expériences dans MLflow

**MLflow** réunit les résultats publiés : modèles, fine-tuning, recherche, vitesse et sécurité. Chaque configuration devient un essai avec ses réglages et ses scores. Les essais sont importés après la mesure, depuis les fichiers de résultats. Détails : [suivi MLflow](docs/report/20-mlflow.md).

## 10. Application et démonstration

L'interface React appelle FastAPI et contient quatre pages.

| Page | Ce que l'analyste y fait |
|---|---|
| Alertes | Voir les alertes de démonstration, lues dans PostgreSQL |
| Triage | Lancer les six agents, lire leurs preuves, puis approuver ou rejeter chaque action |
| Graphe | Explorer les comptes, les machines, les IP et les techniques liés à une alerte |
| Investigation | Lire la chronologie, les faits cités et l'hypothèse, puis consulter le journal |

**Triage et approbation.** Chaque décision est écrite dans le journal d'audit, et l'exécution est toujours simulée. Détails : [rapport](docs/report/21-page-triage.md).

![Page de triage et d'approbation. L'avis du modèle est simulé](docs/images/21-page-triage.png)

**Graphe et Investigation.** Sur l'alerte `14-21517:670874`, le graphe affiche 12 nœuds et 14 relations. Les quatre modes de recherche peuvent être choisis dans la page. Le parcours hybride a été vérifié dans le navigateur avec les index locaux et deux réponses simulées. Détails : [rapport](docs/report/22-interface-cybersoc.md).

![Graphe d'une alerte GUIDE](docs/images/22-graphe.jpg)

![Investigation d'une alerte GUIDE : chronologie, validation et faits cités](docs/images/22-investigation-faits.jpg)

Les pages Triage et Investigation ont chacune leur file de demandes et leur journal d'audit. Une décision prise dans l'une n'apparaît pas dans l'autre.

**Vidéo de démonstration :** **À COMPLÉTER**.

## 11. Installation

Il faut Git, GNU Make et Docker avec Compose v2. Sous Windows, utiliser WSL2 avec Docker Desktop.

```bash
git clone https://github.com/elmehdielkhaldi-hub/DL_PROJECT.git
cd DL_PROJECT
make setup
```

Le site s'ouvre sur <http://127.0.0.1:3000> avec les alertes de démonstration. Aucun GPU ni modèle n'est nécessaire.

**Démonstration complète**, avec le graphe et un avis de modèle simulé :

1. Placer les fichiers GUIDE dans `datasets/processed/guide_v1/` ([dataset](docs/dataset.md)).
2. Charger Neo4j, une seule fois ([guide](docs/threat-intelligence-agent.md#première-installation-de-neo4j-sous-wsl)).
3. Lancer les services :

```bash
SOC_MODEL=simulated make start-rag start
```

La recherche documentaire demande aussi un [index ChromaDB](docs/vector-rag.md). Dans la page Investigation, le bouton **Lancer les six agents** demande FastAPI et Ollama sur la machine, hors de Docker ([guide](docs/investigation-ui.md)).

**Tests :**

```bash
python -m pytest -q
ruff check .
```

Le [guide Triage MA en local](docs/ma-local.md) explique comment charger l’adaptateur QLoRA, préparer les index et reproduire les quatre modes dans Triage.

Services, ports, commandes et organisation du dépôt : [guide de démarrage](docs/demarrage.md).

## 12. Limites

- Les résumés GUIDE sont courts et anonymisés : le modèle apprend à classer, pas à enquêter.
- Avec 500 incidents, l'incertitude sur l'accuracy est de l'ordre de 4 points.
- Chaque mesure de modèle vient d'une seule exécution, avec un seul prompt.
- Les essais sur `val` et sur `test` n'ont pas les mêmes réglages (section 4.1).
- Le contrôle automatique des faits ne mesure pas toutes les hallucinations.
- Les questions du graphe et les attaques ont été écrites par l'équipe. Leurs scores ne prédisent pas le comportement en production.
- Les actions de réponse sont simulées. La page Triage n'authentifie pas l'analyste, la page Investigation utilise une clé locale partagée.
- FlashAttention-2 n'est pas compatible avec le T4. vLLM et llama.cpp n'ont pas été mesurés.
- Le cahier des charges prévoit cinq étudiants. Notre équipe en compte quatre.

## 13. Suivi du cahier des charges

| Expérience demandée | État |
|---|---|
| Qwen ou Phi | Fait sur `val` |
| Base ou fine-tuné | Fait pour Qwen, sur `test` et `val` |
| Sans RAG, Vector, Graph ou Hybrid | Recherche faite sur 39 questions. Qualité des réponses **À COMPLÉTER** |
| FP16, INT8 ou INT4 | Fait sur `val` pour Qwen fine-tuné |
| Avec ou sans KV cache | Fait |
| Un agent ou plusieurs | Fait sur 15 alertes de `train` |
| Sécurité et audit | Fait : contrôles utilisés par les agents, journal visible dans l'application |
