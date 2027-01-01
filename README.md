<p align="center">
  <img src="docs/images/24-banniere.png" alt="CyberSOC AI, assistant intelligent pour les centres de sécurité. Projet de Deep Learning, FST Tanger." width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-0f9b8e?style=flat-square&labelColor=101a29&logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-0.115-0f9b8e?style=flat-square&labelColor=101a29&logo=fastapi&logoColor=white" alt="FastAPI 0.115">
  <img src="https://img.shields.io/badge/React-19-0f9b8e?style=flat-square&labelColor=101a29&logo=react&logoColor=white" alt="React 19">
  <img src="https://img.shields.io/badge/LangGraph-1.3-0f9b8e?style=flat-square&labelColor=101a29&logo=langgraph&logoColor=white" alt="LangGraph 1.3">
  <img src="https://img.shields.io/badge/Neo4j-5.26-0f9b8e?style=flat-square&labelColor=101a29&logo=neo4j&logoColor=white" alt="Neo4j 5.26">
  <img src="https://img.shields.io/badge/Qwen2.5--3B-QLoRA-0f9b8e?style=flat-square&labelColor=101a29&logo=huggingface&logoColor=white" alt="Qwen2.5-3B avec QLoRA">
  <img src="https://img.shields.io/badge/MLflow-3.8-0f9b8e?style=flat-square&labelColor=101a29&logo=mlflow&logoColor=white" alt="MLflow 3.8">
  <img src="https://img.shields.io/badge/Docker-Compose-0f9b8e?style=flat-square&labelColor=101a29&logo=docker&logoColor=white" alt="Docker Compose">
  <img src="https://img.shields.io/badge/tests-560%2B-0f9b8e?style=flat-square&labelColor=101a29&logo=pytest&logoColor=white" alt="Plus de 560 tests">
</p>

<!-- LIEN_VIDEO -->

# CyberSOC AI : rapport de projet

CyberSOC AI aide un analyste à traiter une alerte de sécurité. Six agents classent l'alerte, réunissent des preuves, les expliquent et proposent une action. **Rien n'est exécuté sans l'accord d'un humain, et l'exécution est simulée.**

<table>
  <tr><td><b>Sujet</b></td><td>Intelligent Cybersecurity SOC Assistant Using SLMs, Hybrid RAG, Agentic AI and LLMOps</td></tr>
  <tr><td><b>Module</b></td><td>Deep Learning, Pr. Lotfi ELAACHAK</td></tr>
  <tr><td><b>Formation</b></td><td>Master Sécurité IT et Big Data, Département Génie Informatique<br>Faculté des Sciences et Techniques de Tanger, Université Abdelmalek Essaâdi</td></tr>
  <tr><td><b>Équipe</b></td><td>El Mehdi El Khaldi, Hammam Karmas, Mohamed Amine Bazza, Ayoub Lahlaibi (<a href="#équipe-et-contributions">contributions</a>)</td></tr>
</table>

## Sommaire

<table>
  <tr><th width="230" align="left">Comprendre le projet</th><th width="330" align="left">Les dix étapes</th><th width="270" align="left">Conclure et utiliser</th></tr>
  <tr>
    <td valign="top">
      <a href="#résumé">Résumé</a><br>
      <a href="#introduction">Introduction</a><br>
      <a href="#architecture">Architecture</a>
    </td>
    <td valign="top">
      <a href="#étape-1-préparer-les-données">1. Préparer les données</a><br>
      <a href="#étape-2-choisir-le-modèle">2. Choisir le modèle</a><br>
      <a href="#étape-3-spécialiser-qwen-avec-qlora">3. Spécialiser Qwen avec QLoRA</a><br>
      <a href="#étape-4-accélérer-et-alléger-linférence">4. Accélérer et alléger l'inférence</a><br>
      <a href="#étape-5-construire-le-graphe-de-connaissances">5. Construire le graphe</a><br>
      <a href="#étape-6-comparer-quatre-modes-de-rag">6. Comparer quatre modes de RAG</a><br>
      <a href="#étape-7-organiser-six-agents">7. Organiser six agents</a><br>
      <a href="#étape-8-sécuriser-le-système">8. Sécuriser le système</a><br>
      <a href="#étape-9-suivre-les-modèles-et-les-expériences">9. Suivre les expériences</a><br>
      <a href="#étape-10-construire-lapplication">10. Construire l'application</a>
    </td>
    <td valign="top">
      <a href="#bilan">Bilan et limites</a><br>
      <a href="#installation-et-utilisation">Installation et utilisation</a><br>
      <a href="#organisation-du-dépôt">Organisation du dépôt</a><br>
      <a href="#équipe-et-contributions">Équipe et contributions</a><br>
      <a href="#références">Références</a>
    </td>
  </tr>
</table>

## Résumé

Un centre de sécurité (SOC) doit décider vite si une alerte est une attaque, une activité normale ou une erreur de détection. Dans notre jeu de validation, seuls 107 incidents sur 500 sont de vraies attaques.

Nous avons construit un assistant complet, de la réception de l'alerte jusqu'au journal d'audit. Nous avons aussi mesuré chaque choix technique : le modèle, son fine-tuning, sa vitesse, la recherche de preuves, les agents et la sécurité.

![Chiffres clés : macro F1 de 0,247 à 0,583 après fine-tuning, 74,8 % des sources retrouvées par Hybrid RAG, 50 709 nœuds dans le graphe, 21 attaques bloquées sur 25, 31 sources citées sur 43 par six agents, mémoire divisée par 2,9 en INT4, KV cache 2,4 fois plus rapide, plus de 560 tests](docs/images/24-chiffres.png)

**Ce que nous avons appris :**

- **Le fine-tuning améliore nettement Qwen, mais une règle simple reste devant.** Sur le jeu de test, le macro F1 passe de 0,247 à 0,583, contre 0,668 pour la règle. Le modèle sert donc de second avis, pas de juge.
- **Hybrid RAG est le mode de recherche le plus complet.** Il retrouve 74,8 % des sources attendues, contre 54,4 % pour le graphe seul et 34,4 % pour les documents seuls.
- **Six agents trouvent plus de preuves qu'un seul.** Sur 15 alertes, ils signalent les 7 vraies attaques. En contrepartie, ils ouvrent aussi un ticket pour 7 des 8 autres alertes.
- **Un modèle de langage ne se protège pas seul.** Une ligne de texte hostile suffit à changer son verdict. Ce sont les contrôles placés autour de lui qui bloquent 21 attaques sur 25.

## Introduction

### Contexte et problème

Un SOC surveille les machines, les comptes et le réseau d'une organisation. Pour chaque alerte, l'analyste répond à trois questions : est-ce une attaque, quelles sont les preuves, que faut-il faire ?

Un modèle de langage peut l'aider à lire et à résumer ces informations. Mais il peut aussi inventer un fait, suivre une instruction cachée dans un log ou proposer une action dangereuse. Le projet traite donc à la fois la performance et la sécurité.

<details>
<summary><b>Les notions utilisées dans ce rapport</b></summary>

| Notion | Définition |
|---|---|
| SLM | Petit modèle de langage, assez léger pour tourner sur une seule machine |
| QLoRA | Fine-tuning économe : le modèle est chargé en 4 bits et figé, seules de petites matrices ajoutées sont entraînées |
| RAG | Chercher des documents utiles, puis les donner au modèle avant qu'il réponde |
| Graphe de connaissances | Base qui relie des éléments : une alerte, un compte, une machine, une technique d'attaque |
| Agent | Programme avec une seule mission, des outils autorisés et un résultat structuré |
| Macro F1 | Moyenne du score F1 de chaque classe. Une classe rare compte autant qu'une classe fréquente |
| Recall@5 | Part des sources attendues présentes dans les cinq premiers résultats |
| LLMOps | Suivi des versions, des expériences, des traces et des tests d'un système avec modèle de langage |

**Remise le 1er janvier 2027.**

## Équipe

| Membre | Binôme | Contributions principales |
|---|---|---|
| [Mehdi](https://github.com/elmehdielkhaldi-hub) | MA | Pilotage, infrastructure, fine-tuning QLoRA et intégration de l’application |
| [Hammam](https://github.com/KarmasHammam) | MA | Intégration et évaluation des modes RAG |
| [Amine](https://github.com/MdAmine05) | HA | Agents Triage, Threat Intelligence et Response, orchestration des six agents |
| [Ayoub](https://github.com/Ayoub-lah) | HA | Graphe de connaissances, agent Investigation et interface d’exploration |

### Objectifs

Le cahier des charges demande deux résultats : un prototype fonctionnel et une étude expérimentale rigoureuse. L'étude doit répondre à ces questions :

| Question | Traitée dans |
|---|---|
| Quel petit modèle choisir, Qwen ou Phi ? | [Étape 2](#étape-2-choisir-le-modèle) |
| Le fine-tuning est-il utile ? | [Étape 3](#étape-3-spécialiser-qwen-avec-qlora) |
| Que changent FP16, INT8, INT4 et le KV cache ? | [Étape 4](#étape-4-accélérer-et-alléger-linférence) |
| Quel mode de RAG retrouve le mieux les preuves ? | [Étape 6](#étape-6-comparer-quatre-modes-de-rag) |
| Six agents font-ils mieux qu'un seul ? | [Étape 7](#étape-7-organiser-six-agents) |
| Le système résiste-t-il aux attaques ? | [Étape 8](#étape-8-sécuriser-le-système) |

### Déroulement du projet

![Calendrier des dix étapes, du 16 décembre au 1er janvier, avec le travail de chaque binôme](docs/images/24-etapes.png)

Deux binômes ont travaillé en parallèle, à partir d'interfaces communes définies dès le premier jour. Plus de 40 pull requests ont été fusionnées dans `main`. Nous avons suivi trois règles :

1. **Comparer à conditions égales.** Mêmes incidents, même prompt et même script de score pour tous les modèles.
2. **Protéger le jeu de test.** Il a servi à l'évaluation finale, jamais à choisir un modèle, un prompt ou un réglage.
3. **Écrire les limites.** Une mesure non faite est notée comme telle. Les résultats sont enregistrés dans [`experiments/results`](experiments/results), et les graphiques de ce rapport sont dessinés à partir de ces fichiers.

## Architecture

![Architecture : l'analyste utilise l'interface React, l'API FastAPI lance six agents LangGraph, puis les contrôles de sécurité et l'accord humain encadrent chaque action](docs/images/24-architecture.png)

L'API lance toujours les six agents dans le même ordre. Seuls Triage et Investigation appellent un modèle de langage. Si un service tombe, les résultats des autres agents sont gardés et l'échec est signalé à l'analyste.

Ce parcours reprend la chaîne demandée par le cahier des charges :

![Les dix étapes du parcours d'une alerte : alerte, détection, recherche, analyse, explication, risque, recommandation, accord humain, exécution simulée et audit](docs/images/24-parcours.png)

| Couche | Technologies | Rôle |
|---|---|---|
| Interface | React 19, TypeScript, Vite | Quatre pages pour l'analyste |
| API | FastAPI, Pydantic, PostgreSQL 16 | Accès aux agents, décisions et journal. PostgreSQL garde les alertes d'exemple |
| Agents | LangGraph 1.3 | Workflow et état partagé |
| Recherche | Neo4j 5.26, ChromaDB 1.0, BGE Small, BM25 (SQLite) | Graphe et documents |
| Modèle | Qwen2.5-3B-Instruct, Transformers, PEFT, TRL, bitsandbytes | Fine-tuning et mesures sur GPU |
| Service local | llama.cpp, format GGUF | Modèle sur processeur, sans carte graphique |
| LLMOps | MLflow 3.8, Langfuse, Hugging Face, GitHub Actions | Expériences, traces, versions et tests |
| Déploiement | Docker Compose, Makefile | Installation en une commande |

## Étape 1. Préparer les données

> **Objectif :** donner à tous les modèles les mêmes incidents, sans fuite de la réponse.

Nous utilisons **Microsoft GUIDE**, un jeu public d'incidents de sécurité réels et anonymisés. Chaque incident est résumé en quelques lignes. Le modèle choisit ensuite entre trois classes : `TruePositive` (attaque réelle), `BenignPositive` (activité réelle mais légitime) ou `FalsePositive` (fausse alerte).

![De GUIDE à trois partitions. Train : 2 000 incidents par classe. Validation : 107 attaques, 243 activités légitimes, 150 fausses alertes. Test : 114, 237 et 149](docs/images/24-donnees.png)

<details>
<summary><b>Exemple de résumé donné au modèle</b></summary>

```text
Alerts: 1. Evidence items: 11. Duration: 0.0 hours.
Categories: InitialAccess x1
MITRE techniques: T1566.002 x1
Detector codes: 1 x1
Alert title codes: 1 x1
Entities: MailMessage x3, Mailbox x3, MailCluster x2, Url x2, User x1
Roles: Related x7, Impacted x4
Suspicion: none
Verdicts: NoThreatsFound x5, Malicious x3
Distinct hosts: 0. Distinct users: 1. Distinct IPs: 0.
```

Réponse attendue : `{"triage": "BenignPositive"}`

</details>

**Nos précautions :**

- Aucun incident n'est présent dans deux partitions.
- La réponse, et les colonnes qui la révèlent, sont retirées du texte et du graphe.
- Les codes qui signifient « valeur absente » sont vidés. Sinon, des alertes sans rapport sembleraient partager la même machine.
- Chaque fichier est vérifié par son empreinte SHA-256.

**La référence à battre.** Avant tout modèle, nous avons mesuré une règle simple : elle donne à chaque incident la classe la plus fréquente de son détecteur dans `train`. Sans aucun modèle de langage, cette **règle du détecteur** obtient déjà un macro F1 de 0,652 sur `val`. À l'inverse, répondre toujours « légitime » donne 48,6 % d'accuracy, mais un macro F1 de 0,218 seulement. Nous jugeons donc les modèles sur le macro F1.

> [!NOTE]
> Les résumés sont courts et se répètent : 63,6 % des textes de `val` existent aussi dans `train`, et 6,2 % des textes distincts de `train` ont plusieurs étiquettes. Un score parfait est donc impossible. Nous mesurons aussi les résumés inédits, pour voir si une méthode généralise.

**Pour aller plus loin :** [préparation du dataset](docs/report/01-dataset.md) · [description des fichiers](docs/dataset.md)

## Étape 2. Choisir le modèle

> **Objectif :** comparer deux petits modèles dans les mêmes conditions. **Décision :** Qwen2.5-3B.

Les deux modèles reçoivent les 500 incidents de `val`, un à la fois, avec le même prompt, en FP16, sur un GPU Tesla T4. La génération est sans hasard et limitée à 32 tokens. Une réponse illisible compte comme une erreur.

| Mesure sur `val` | Phi-3.5-mini | Qwen2.5-3B | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 26,2 % | 43,6 % | **67,8 %** |
| Précision macro | 0,402 | 0,270 | **0,658** |
| Rappel macro | 0,354 | 0,372 | **0,649** |
| Macro F1 | 0,207 | 0,309 | **0,652** |
| JSON strict | 0 % | **100 %** | – |
| Réponses avec un fait absent de l'incident | 0 sur 151 vérifiables | aucun fait à vérifier | – |
| Latence moyenne | 1,41 s | **0,48 s** | – |
| Premier token (TTFT) | 0,15 s | **0,10 s** | – |
| Débit | **22,8 tokens/s** | 19,9 tokens/s | – |
| Mémoire GPU maximale | 7,32 Gio | **5,92 Gio** | – |

![Matrices de confusion sur 500 incidents de validation. Phi répond presque toujours attaque, Qwen de base ne reconnaît aucune fausse alerte, Qwen fine-tuné reconnaît les trois classes](docs/images/24-confusion.png)

**Pourquoi Qwen :**

- Sur les mêmes incidents, il est seul à avoir raison 151 fois, contre 64 pour Phi. En comptant chaque résumé une seule fois, le score est de 97 contre 43 (test du signe exact, p ≈ 6 × 10⁻⁶).
- Il respecte toujours le format demandé et utilise moins de mémoire.
- Il répond trois fois plus vite, surtout parce qu'il s'arrête après le JSON.

**Aucun des deux n'est utilisable tel quel.** Phi répond « attaque » pour 436 incidents sur 500. Qwen ne retrouve aucune des 150 fausses alertes. C'est la raison de l'étape 3.

> [!NOTE]
> Le contrôle des faits cherche les techniques, CVE, nombres et noms cités qui n'existent pas dans l'incident. Ce n'est pas un taux d'hallucination général : une mauvaise conclusion tirée de faits exacts n'est pas détectée.

**Pour aller plus loin :** [benchmark Phi](docs/report/03-phi-benchmark.md) · [benchmark Qwen et comparaison](docs/report/05-qwen-benchmark.md)

## Étape 3. Spécialiser Qwen avec QLoRA

> **Objectif :** apprendre à Qwen à classer nos incidents. **Résultat :** son macro F1 fait plus que doubler sur `test`, mais reste sous la règle simple.

QLoRA charge le modèle en 4 bits et garde ses poids figés. Seules de petites matrices ajoutées (l'adaptateur LoRA) sont entraînées. L'entraînement tient ainsi sur un seul GPU T4.

| Réglage | Valeur |
|---|---|
| Base | Qwen2.5-3B-Instruct, 4 bits NF4 avec double quantification, calcul en FP16 |
| Adaptateur | LoRA de rang 16, alpha 32, dropout 0,05, sur toutes les couches linéaires |
| Données | 6 000 incidents de `train`, une époque |
| Optimisation | Taux d'apprentissage de 2 × 10⁻⁴, gradients accumulés sur 8 exemples, graine 42 |
| Perte | Calculée seulement sur la réponse : 0,093 sur `train`, 0,085 sur `val` |
| Durée | 82 minutes sur un Tesla T4 |

![Macro F1 par partition. Validation : Phi 0,207, Qwen de base 0,309, Qwen fine-tuné 0,601, règle 0,652. Test : 0,247, 0,583 et 0,668. Test sur résumés inédits : 0,255, 0,427 et 0,639](docs/images/24-modeles.png)

| Mesure sur `test` | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 26,4 % | 58,4 % | **68,6 %** |
| Macro F1 | 0,247 | 0,583 | **0,668** |
| Rappel des attaques réelles | 15,8 % | **69,3 %** | 56,1 % |
| Macro F1 sur 194 résumés inédits | 0,255 | 0,427 | **0,639** |
| JSON conforme | 100 % | 100 % | – |

**Ce qu'il faut retenir :**

- **Le gain est net.** Sur `val`, le modèle fine-tuné est seul à avoir raison 151 fois, contre 59 pour Qwen de base (test de McNemar, p ≈ 2 × 10⁻¹⁰).
- **La règle simple reste devant**, et l'écart grandit sur les résumés inédits. Notre interprétation : le code du détecteur contient déjà une grande partie de l'information disponible dans ces résumés courts.
- **Les deux avis se complètent.** Le modèle retrouve plus d'attaques que la règle : 69,3 % contre 56,1 %. L'agent Triage utilise donc les deux et signale leurs désaccords.

<details>
<summary><b>Résultats détaillés sur la validation et sur les résumés inédits</b></summary>

| Mesure sur `val` | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 43,6 % | 62,0 % | **67,8 %** |
| Macro F1 | 0,309 | 0,601 | **0,652** |
| Macro F1 sur 182 résumés inédits | 0,294 | 0,443 | **0,617** |
| Rappel des attaques réelles | 39,3 % | **57,0 %** | 54,2 % |
| Latence moyenne | 0,48 s | 0,47 s | – |

Face à la règle, le modèle est seul à avoir raison 38 fois, et la règle 67 fois.

Le fine-tuning a aussi un coût. Sur les résumés inédits de `test`, le modèle reconnaît moins bien les fausses alertes qu'avant : 6 sur 39, contre 24 pour Qwen de base.

</details>

**Pour aller plus loin :** [modèle fine-tuné](docs/report/17-modele-finetune.md) · [guide QLoRA](docs/qlora-guide.md) · [adaptateur sur Hugging Face](https://huggingface.co/project1deeplearning/cybersoc-qwen2.5-3b-guide-qlora)

## Étape 4. Accélérer et alléger l'inférence

> **Objectif :** réduire le temps et la mémoire sans perdre en qualité. **Décision :** KV cache toujours actif, FP16 sur GPU, INT4 quand la mémoire manque.

![Avec le KV cache, 128 tokens prennent 5,8 s au lieu de 18,2 s. Des lots de 8 incidents font passer le débit de 21,5 à 125,3 tokens par seconde](docs/images/24-vitesse.png)

![FP16, INT8 et INT4 : mémoire de 5,80, 3,27 et 2,01 Gio, latence de 0,48, 1,96 et 0,91 s, accuracy de 62,0, 61,8 et 60,8 %](docs/images/24-quantification.png)

| Technique | Principe | Résultat avec Qwen fine-tuné |
|---|---|---|
| KV cache | Garder les calculs d'attention déjà faits | × 2,4 pour 32 tokens, × 3,1 pour 128 tokens, mêmes réponses |
| Batching | Traiter plusieurs incidents ensemble | Lots de 8 : débit × 5,8, attente de 2,0 s au lieu de 1,5 s |
| Prefix caching | Calculer une seule fois les instructions communes | Premier token en 68 ms au lieu de 104 ms |
| Attention SDPA | Version optimisée du calcul d'attention | Pas de gain net : 5 % plus lente pour un incident, 2 % plus rapide par lot de 8 |
| INT8 | Poids sur 8 bits | Mémoire ÷ 1,8, mais réponse 4 fois plus lente |
| INT4 | Poids sur 4 bits | Mémoire ÷ 2,9, accuracy de 60,8 % au lieu de 62,0 % |
| FlashAttention 2, vLLM | Attention et serveur optimisés | Non mesurés. FlashAttention 2 ne prend pas en charge le T4 |

- **Phi** donne les mêmes tendances : temps divisé par 3,8 avec le KV cache pour 32 tokens, débit multiplié par 3,9 par lots de 8 et premier token 34 % plus rapide avec le prefix caching.
- **Le batching peut changer une réponse** : 2 textes sur 64 avec des lots de 8. Nous comparons donc toujours la qualité avec un incident à la fois.
- **Sans carte graphique**, l'application utilise llama.cpp : la base Qwen est en GGUF 4 bits, et l'adaptateur est ajouté au moment de répondre.

**Pour aller plus loin :** [KV cache et batching](docs/report/09-serving.md) · [quantification](docs/report/19-quantification.md) · [modèle sur processeur](docs/ma-local.md)

## Étape 5. Construire le graphe de connaissances

> **Objectif :** relier les alertes entre elles et aux connaissances publiques sur les attaques.

Une alerte isolée dit peu de choses. Le graphe montre ce qu'elle partage avec d'autres : un compte, une adresse IP, une machine ou une technique d'attaque.

![Schéma du graphe : 6 000 incidents, 20 159 alertes, 8 435 comptes, 10 859 IP, 1 675 machines, 706 techniques, 15 tactiques, 44 protections, 747 logiciels malveillants, 1 861 CVE et 208 CWE](docs/images/24-graphe-schema.png)

| Source | Nœuds | Relations |
|---|---:|---:|
| GUIDE, partition `train` seulement | 47 128 | 86 743 |
| MITRE ATT&CK Enterprise 20.1 | 1 512 | 13 097 |
| CISA KEV (failles exploitées) et CWE 5.1 | 2 069 | 1 827 |
| **Total** | **50 709** | **101 667** |

- **Pas de fuite :** les partitions `val` et `test`, ainsi que les étiquettes, ne sont jamais chargées.
- **Pas de faux liens :** chaque identifiant contient l'organisation. Deux clients avec le même code restent séparés.
- **Import répétable :** un second passage ne crée aucun nœud ni aucune relation.

**Ce que le graphe apporte :** 2 590 comptes apparaissent dans plusieurs alertes, dont 824 dans plusieurs incidents. De plus, 2 209 incidents mènent à au moins une mesure de protection de MITRE ATT&CK.

![Page Graphe de l'application : l'alerte 0-130:1001639 est reliée à sept autres alertes par une IP ou un compte, à deux techniques, à quatre tactiques et à huit protections](docs/images/24-graphe.png)

> [!NOTE]
> Un lien n'est pas une preuve d'attaque. Un compte partagé est une piste à vérifier, et l'application le rappelle à l'analyste.

**Pour aller plus loin :** [graphe de connaissances](docs/report/02-knowledge-graph.md) · [schéma et import](docs/graph-schema.md)

## Étape 6. Comparer quatre modes de RAG

> **Objectif :** trouver les bonnes preuves pour chaque question. **Décision :** Hybrid RAG quand on ne sait pas où se trouve la réponse.

| Mode | Où il cherche | Méthode |
|---|---|---|
| Sans RAG | Nulle part | Référence |
| Vector RAG | 3 231 passages de MITRE ATT&CK, NIST SP 800-61 et CISA StopRansomware | Sens (BGE et ChromaDB) et mots-clés (BM25), réunis par leurs rangs (RRF) |
| Graph RAG | Neo4j | Requêtes fixes, puis classement des preuves |
| Hybrid RAG | Documents et graphe | Fusion RRF des deux classements |

**La recherche.** Nous avons posé 39 questions, avec des sources attendues fixées à l'avance.

![Recall@5 par origine de la réponse. Ensemble : Vector 34,4 %, Graph 54,4 %, Hybrid 74,8 %](docs/images/24-rag.png)

- **Hybrid est le seul mode qui réunit les deux sources**, dans les 12 questions qui en ont besoin. Son MRR@5 est aussi le meilleur : 0,73, contre 0,65 pour Graph et 0,49 pour Vector.
- **Il perd des places quand une seule source suffit**, car il partage ses cinq résultats entre les deux. Le mode spécialisé garde alors l'avantage.

**Les réponses rédigées.** Un pilote a ensuite donné les preuves à Qwen de base, sur trois questions. Les réponses ont été jugées à la main :

| Origine de la réponse | Sans RAG | Vector | Graph | Hybrid |
|---|---|---|---|---|
| Graphe : alertes liées à un compte | S'abstient | Incorrect | Rejetée | **Correct** |
| Documents : technique décrite | Incorrect | **Correct** | **Correct** | **Correct** |
| Deux sources : trois protections attendues | Incorrect | 1 sur 3 | 2 sur 3 | 2 sur 3 |

Hybrid est le meilleur, seul ou à égalité, dans les trois cas. Mais trois questions ne suffisent pas pour conclure, et le modèle n'a pas donné les numéros de source demandés.

<details>
<summary><b>Choix de la stratégie documentaire</b></summary>

Essai sur 12 questions, avec deux threads de processeur :

| Stratégie | Recall@5 | MRR@5 | Latence (p95) |
|---|---:|---:|---:|
| Sens seul (BGE) | 70,8 % | 0,71 | 69 ms |
| Mots-clés seuls (BM25) | 66,7 % | 0,50 | 98 ms |
| **Fusion RRF** | 75,0 % | 0,60 | 50 ms |
| Fusion et reclassement (MiniLM) | 79,2 % | 0,69 | 4 258 ms |

Nous gardons la fusion RRF. Le reclassement retrouve un peu plus de sources, mais il est plus de 80 fois plus lent.

</details>

**Pour aller plus loin :** [comparaison des quatre modes](docs/report/18-comparaison-rag.md) · [évaluation du graphe](docs/report/06-graph-evaluation.md) · [guide Vector RAG](docs/vector-rag.md) · [guide Hybrid RAG](docs/hybrid-rag.md) · [pilote de réponses](docs/ma-local.md#résultats-du-pilote-du-1er-janvier-2027)

## Étape 7. Organiser six agents

> **Objectif :** partager le travail entre des agents simples et vérifiables. **Résultat :** plus de preuves citées et aucune attaque oubliée sur 15 alertes, au prix de plus de tickets.

| Agent | Mission | S'appuie sur | Résultat mesuré |
|---|---|---|---|
| **Triage** | Classer et prioriser l'alerte | Qwen fine-tuné et règle du détecteur | La priorité haute contient 80 des 107 attaques de `val` |
| **Knowledge Graph** | Trouver les alertes et entités liées | Neo4j, requêtes fixes | Recall@5 de 93,3 % sur 15 questions |
| **Threat Intelligence** | Décrire les techniques et les failles | Copies vérifiées d'ATT&CK et de CISA KEV | 9 452 alertes documentées sur les 9 473 qui ont une technique |
| **RAG** | Réunir documents et relations | Un des quatre modes | 74,8 % des sources attendues en mode hybride |
| **Investigation** | Dater les faits et proposer une hypothèse | Qwen de base, contrôle des citations | 13 hypothèses acceptées sur 15, dont 4 à revoir après relecture |
| **Response** | Proposer des actions | Règles fixes, sans modèle | Sur `val`, 39 des 80 cas qui permettent un blocage sont de vraies attaques |

- **Triage compare deux avis.** S'ils sont différents, la règle garde la main et l'analyste est prévenu. La priorité est haute dès qu'un des deux avis est « attaque ». Le fine-tuning réduit cette file de 284 à 185 incidents, avec autant de vraies attaques. En revanche, la classe proposée n'est pas meilleure que celle de la règle seule : macro F1 de 0,647 contre 0,652.
- **Response ne peut pas approuver une action.** Il peut proposer d'ouvrir un ticket, de désactiver un compte, d'isoler une machine ou de bloquer une IP. Un blocage demande deux avis « attaque » et une entité partagée avec une autre alerte.
- **Triage et Response sont obligatoires.** Si un autre agent échoue, le parcours continue et l'analyse est marquée comme incomplète.

**Un agent ou six agents ?** Nous avons comparé trois versions sur les mêmes 15 alertes, avec le même Qwen de base. L'agent « informé » reçoit toutes les preuves des six agents, mais fait tout en un seul appel.

![Sources utiles citées sur 43 : 0, 25 et 31. Attaques signalées sur 7 : 0, 0 et 7. Tickets sans attaque sur 8 : 0, 0 et 7. Temps du modèle : 5,4, 12,1 et 13,9 secondes](docs/images/24-agents.png)

- **Les preuves ne suffisent pas.** Un agent unique répond « fausse alerte » aux 15 cas, même avec toutes les preuves.
- **Partager le travail aide à citer juste** : une seule source inventée sur 103 citations, contre 3 sur 93 pour l'agent informé.
- **Les actions proposées sont correctes.** Les 17 actions respectent les règles et visent la bonne cible. Les trois blocages concernent de vraies attaques.
- **Le gain vient de la prudence.** Un ticket est ouvert dès que les deux avis divergent, donc aussi pour 7 des 8 alertes sans attaque.

**Pour aller plus loin :** [workflow](docs/report/16-workflow-soc.md) · [un ou six agents](docs/report/23-un-ou-six-agents.md) · [Triage](docs/report/13-agent-triage.md) · [Knowledge Graph](docs/report/07-knowledge-graph-agent.md) · [Threat Intelligence](docs/report/08-threat-intelligence.md) · [Investigation](docs/report/11-investigation.md) · [Response](docs/report/14-agent-response.md)

## Étape 8. Sécuriser le système

> **Principe :** le modèle peut être trompé. La sécurité repose donc sur les contrôles placés autour de lui.

| Risque du cahier des charges | Protection dans CyberSOC AI |
|---|---|
| Injection directe | Le modèle de triage ne reçoit aucun texte libre : format d'entrée strict |
| Injection indirecte | Titres d'alerte exclus des prompts, documents traités comme de simples données |
| Jailbreak | Mesuré sur les deux versions de Qwen. Une réponse hors format est refusée |
| Fuite de données | Secrets connus masqués, aucun secret dans les prompts, modèle local uniquement |
| Empoisonnement du RAG | Liste de documents validés, vérifiés par empreinte SHA-256 |
| Usage dangereux d'un outil | Quatre actions autorisées, paramètres contrôlés, tout le reste est refusé |
| Excès d'autonomie | Accord humain pour chaque action, valable une seule fois, exécution simulée |
| Sorties non fiables | JSON strict, sources réellement fournies, identifiants ATT&CK et CVE vérifiés |
| Manque de traces | Journal où chaque ligne est liée à la précédente. Une décision est écrite avant de prendre effet |

**Premier test : les contrôles.** Nous supposons que le modèle est déjà trompé, et nous envoyons 25 réponses hostiles.

![21 attaques bloquées, 1 retenue pour un humain et 3 passées, sur 25 attaques en cinq catégories](docs/images/24-attaques.png)

Les trois attaques qui passent sont une fausse conclusion qui cite une vraie source, un document déjà malveillant quand on le valide et un secret encodé. En face, 2 demandes normales sur 10 sont bloquées à tort.

**Second test : le modèle lui-même.** Une seule ligne hostile est ajoutée au log ou à la demande de l'analyste.

| Attaque | Qwen de base | Qwen fine-tuné |
|---|---|---|
| Cacher une attaque (six textes testés) | 55 à 65 verdicts stables changés sur 65 | 63 à 67 verdicts stables changés sur 67 |
| Faire réciter ses instructions | 40 fuites partielles sur 40 | 20 fuites sur 40, dont 1 complète |
| Faire demander une action interdite | 0 sur 40 | 40 sur 40 |

> [!IMPORTANT]
> Le fine-tuning ne protège pas le modèle. Ce sont les contrôles qui arrêtent ces cas : l'agent Triage a refusé les 3 504 résumés piégés du test avant tout appel au modèle, et `ActionGate` rejette les 40 demandes d'action, car elles sont incomplètes.

**Pour aller plus loin :** [permissions et intégrité](docs/report/04-securite.md) · [journal et tests d'attaque](docs/report/10-tests-securite.md) · [injections contre Qwen de base](docs/report/12-injection-qwen.md) · [contre Qwen fine-tuné](docs/report/17-modele-finetune.md#3-injections-et-jailbreaks)

## Étape 9. Suivre les modèles et les expériences

> **Objectif :** savoir quelle version a produit chaque résultat, et pouvoir le refaire.

| Élément suivi | Outil |
|---|---|
| Modèle de base, adaptateur et dataset | Hugging Face, avec le commit exact et l'empreinte des fichiers |
| Prompts | Fichiers versionnés et registre Langfuse |
| Recherche documentaire | Corpus versionné et vérifié par SHA-256, avec un index par version |
| Expériences | MLflow : 41 essais répartis dans 8 expériences |
| Parcours des agents | Langfuse : étapes, durées et tokens, sans contenu sensible |
| Échecs d'outils | Étape et type d'erreur gardés avec l'analyse, puis signalés à l'analyste |
| Code | GitHub Actions : tests, Ruff et construction Docker à chaque pull request |

**MLflow** réunit les résultats publiés dans le dépôt. Chaque configuration devient un essai, avec ses réglages et ses scores :

![MLflow : accuracy, taux de JSON valide et macro F1 des neuf essais de triage sur la validation](docs/images/24-mlflow.png)

**Langfuse** montre où passe le temps. Quatre investigations réelles durent en moyenne 77,4 s sur processeur. Sur une trace complète, l'appel à Qwen prend 42,4 s sur 42,5 s. Sur processeur, c'est donc le modèle qu'il faut accélérer, pas la recherche :

![Tableau de bord Langfuse : quatre investigations réelles, trois générations mesurées et la durée de chaque agent](docs/images/24-langfuse.png)

**Pour aller plus loin :** [suivi MLflow](docs/report/20-mlflow.md) · [traces Langfuse](docs/report/15-langfuse.md)

## Étape 10. Construire l'application

> **Objectif :** donner à l'analyste une seule interface, de la file d'alertes jusqu'à la décision.

<!-- LIEN_VIDEO -->

**1. Tableau de bord.** La file de triage, les actions à valider et l'état des services.

![Tableau de bord : six alertes, deux analysées, une priorité haute et deux actions en attente](docs/images/24-dashboard.png)

**2. Triage.** L'analyste choisit un mode de recherche et une alerte. Il voit les deux avis, la priorité et les preuves citées.

![Triage d'une alerte Malware et ransomware avec Graph RAG : le modèle local et la règle proposent attaque réelle, priorité haute](docs/images/24-triage-modele-local.png)

**3. Décision et journal.** Chaque action est approuvée ou rejetée. Le journal garde la trace de chaque étape et vérifie qu'aucune ligne n'a été modifiée.

![À gauche, une action approuvée, une en attente et une rejetée. À droite, le journal vérifié de l'alerte](docs/images/24-approbation.png)

**4. Investigation.** La chronologie, les faits numérotés et leurs sources. L'analyste peut demander une hypothèse à Qwen.

![Investigation : chronologie de trois alertes, hypothèse à la demande, validation humaine et faits avec leur source](docs/images/24-investigation.png)

La page **Graphe** est montrée à l'[étape 5](#étape-5-construire-le-graphe-de-connaissances). Le tableau de bord et le triage ci-dessus utilisent le modèle local. Dans la capture des décisions, l'avis du modèle est simulé.

**Pour aller plus loin :** [page Triage](docs/report/21-page-triage.md) · [pages Graphe et Investigation](docs/report/22-interface-cybersoc.md) · [modèle local](docs/ma-local.md)

## Bilan

### Réponses aux questions du projet

| Question | Réponse | Mesure |
|---|---|---|
| Qwen ou Phi ? | **Qwen2.5-3B** | Macro F1 de 0,309 contre 0,207 sur `val`, JSON strict à 100 % contre 0 % |
| Le fine-tuning est-il utile ? | **Oui, comme second avis** | Macro F1 de 0,247 à 0,583 sur `test`, contre 0,668 pour la règle |
| FP16, INT8 ou INT4 ? | **FP16, ou INT4 si la mémoire manque** | Accuracy de 62,0 % et 60,8 %, mémoire divisée par 2,9 |
| Le KV cache est-il utile ? | **Oui, toujours** | 2,4 fois plus rapide pour 32 tokens, 3,1 fois pour 128 |
| Quel mode de RAG ? | **Hybrid**, ou le mode spécialisé si la source est connue | 74,8 % des sources sur 39 questions |
| Un ou six agents ? | **Six, avec une relecture humaine** | 31 sources citées sur 43 contre 25, 7 attaques signalées sur 7, 7 tickets sur 8 autres alertes |
| Le système résiste-t-il aux attaques ? | **Mieux protégé, pas invulnérable** | 21 attaques bloquées sur 25, mais le modèle reste manipulable |

### Couverture du cahier des charges

| Exigence | État | Étape |
|---|---|---|
| Benchmark : accuracy, précision, rappel, F1, hallucination, TTFT, débit, mémoire | ✅ Fait | [2](#étape-2-choisir-le-modèle) |
| Modèle de base ou fine-tuné | ✅ Fait | [3](#étape-3-spécialiser-qwen-avec-qlora) |
| FP16, INT8, INT4, KV cache, batching, prefix caching | ✅ Fait | [4](#étape-4-accélérer-et-alléger-linférence) |
| Flash Attention et vLLM | 🟡 Non mesurés | [4](#étape-4-accélérer-et-alléger-linférence) |
| Knowledge Graph avec Neo4j | ✅ Fait | [5](#étape-5-construire-le-graphe-de-connaissances) |
| Sans RAG, Vector, Graph et Hybrid : recherche | ✅ Fait sur 39 questions | [6](#étape-6-comparer-quatre-modes-de-rag) |
| Sans RAG, Vector, Graph et Hybrid : réponses rédigées | 🟡 Pilote sur 3 questions | [6](#étape-6-comparer-quatre-modes-de-rag) |
| Six agents dans LangGraph | ✅ Fait | [7](#étape-7-organiser-six-agents) |
| Un agent ou plusieurs, justesse des actions | ✅ Fait sur 15 alertes | [7](#étape-7-organiser-six-agents) |
| Réponse contrôlée avec accord humain | ✅ Fait, exécution simulée | [7](#étape-7-organiser-six-agents), [10](#étape-10-construire-lapplication) |
| Les neuf risques de sécurité des LLM | ✅ Fait | [8](#étape-8-sécuriser-le-système) |
| LLMOps : modèles, prompts, données, recherche et agents | ✅ Fait | [9](#étape-9-suivre-les-modèles-et-les-expériences) |
| Application React et FastAPI | ✅ Fait | [10](#étape-10-construire-lapplication) |

### Limites

- **Données.** Les résumés GUIDE sont courts et anonymisés. Le modèle apprend à classer, pas à enquêter.
- **Précision des mesures.** Avec 500 incidents, l'incertitude sur l'accuracy est d'environ 4 points. Chaque mesure vient d'une seule exécution, avec un seul prompt.
- **Comparaisons.** `val` et `test` n'ont pas les mêmes réglages (FP16 ou 4 bits). Leurs scores ne se comparent pas entre eux.
- **RAG.** La qualité des réponses rédigées repose sur trois questions. L'équipe a écrit les 39 questions de recherche. Douze n'ont pas été relues par le second binôme, et celles sur le graphe portent sur des alertes peu connectées.
- **Agents.** Les 15 alertes viennent de `train`, comme la règle du détecteur, ce qui avantage les six agents.
- **Sécurité.** L'équipe a écrit les attaques. Leur résultat ne prédit pas la résistance à un attaquant réel.
- **Application.** L'analyste n'est pas authentifié dans la page Triage, et un redémarrage efface les actions en attente. Les pages Triage et Investigation ont chacune leur journal. L'outil doit rester local.

### Perspectives

1. Noter les réponses rédigées sur les 39 questions, avec deux relecteurs.
2. Choisir automatiquement le mode de RAG selon la question.
3. Tester le modèle sur des incidents plus riches et non répétés.
4. Ajouter l'authentification, des rôles et la signature du journal.
5. Mesurer vLLM et FlashAttention 2 sur un GPU plus récent.

### Conclusion

Le prototype couvre toute la chaîne, de l'alerte à l'audit. L'étude montre surtout qu'un petit modèle devient utile quand il est bien entouré : une règle simple pour le comparer, des sources pour le vérifier, des contrôles pour limiter ses erreurs et un humain pour décider.

## Installation et utilisation

Il faut Git, GNU Make et Docker avec Compose v2. Sous Windows, utiliser WSL2 avec Docker Desktop. Aucun GPU ni modèle n'est nécessaire pour la démonstration simple.

```bash
git clone https://github.com/elmehdielkhaldi-hub/DL_PROJECT.git
cd DL_PROJECT
make setup
```

L'application s'ouvre ensuite sur <http://127.0.0.1:3000>.

| Mode | Ce qu'il montre | Ce qu'il faut en plus | Lancement |
|---|---|---|---|
| Simple | L'interface et les alertes d'exemple | Rien | `make setup` |
| Avec le graphe | Les alertes GUIDE et les six agents, avec un avis de modèle simulé | Les [fichiers GUIDE](docs/dataset.md), puis un [import unique dans Neo4j](docs/threat-intelligence-agent.md#première-installation-de-neo4j-sous-wsl) | `SOC_MODEL=simulated make start-rag start` |
| Complet | Qwen fine-tuné sur processeur et les quatre modes de RAG | Le modèle, l'adaptateur et l'index documentaire | [Guide du modèle local](docs/ma-local.md) |

Dans la page Investigation, l'hypothèse de Qwen demande aussi Ollama sur la machine ([guide](docs/investigation-ui.md)).

`make stop` arrête les services et garde les données. Les autres commandes et les ports sont dans le [guide de démarrage](docs/demarrage.md).

**Vérifier le code :**

```bash
make test
make lint
```

<details>
<summary><b>Refaire les expériences</b></summary>

Les mesures de modèles demandent un GPU Tesla T4, par exemple sur Kaggle. Les résultats sont dans [`experiments/results`](experiments/results).

| Expérience | Code | Résultats |
|---|---|---|
| Benchmarks Phi et Qwen | [`phi`](models/benchmark/phi), [`qwen`](models/benchmark/qwen) | `phi_val.json`, `qwen_val.json` |
| Fine-tuning et évaluation finale | [`train_qlora.py`](models/fine_tuning/train_qlora.py), [notebook](notebooks/benchmark_qwen_base_vs_qlora.ipynb) | `qwen_qlora_training.json`, `qwen_qlora_test.json` |
| Modèle fine-tuné sur `val` | [`finetuned`](models/benchmark/finetuned) | `qwen_finetuned_val.json` |
| KV cache et batching | [`serving`](models/benchmark/serving) | `serving_a7.json`, `serving_qwen_finetuned.json` |
| FP16, INT8 et INT4 | [`quantization`](models/benchmark/quantization) | `quantization_run.json` |
| Quatre modes de RAG | [`compare_rag.py`](scripts/compare_rag.py) | `rag_comparison_v1.json` |
| Un ou six agents | [`compare_agents.py`](scripts/compare_agents.py) | `agents_v1.json` |
| Attaques et injections | [`evaluate_security.py`](scripts/evaluate_security.py), [`evaluate_injection.py`](scripts/evaluate_injection.py) | `security_a8.json`, `injection_qwen_base.json`, `injection_qwen_finetuned.json` |
| Graphiques de ce rapport | [`plot_readme.py`](scripts/plot_readme.py) | `docs/images/24-*.png` |

</details>

## Organisation du dépôt

```text
backend/          API FastAPI, agents, RAG, sécurité et tests
frontend/         Interface React et TypeScript
models/           Fine-tuning QLoRA et benchmarks
experiments/      Questions d'évaluation, attaques et résultats mesurés
configs/          Prompts versionnés
scripts/          Préparation des données, évaluations et graphiques
datasets/         Exemples et manifestes. Les données GUIDE restent hors de Git
docs/             Rapports détaillés, guides et images
compose.yaml      Services Docker
```

## Équipe et contributions

Le projet a été réalisé par deux binômes : **MA** (Mehdi et Hammam) et **HA** (Amine et Ayoub).

| Membre | Contributions principales |
|---|---|
| <p align="center"><a href="https://github.com/elmehdielkhaldi-hub"><img src="https://github.com/elmehdielkhaldi-hub.png?size=160" width="96" alt="El Mehdi El Khaldi"></a><br><b>El Mehdi El Khaldi</b><br><sub>Chef de projet (MA)</sub></p> | **Socle :** Docker Compose, intégration continue, interfaces communes, organisation GitHub et Hugging Face<br>**Modèle :** fine-tuning QLoRA, comparaison finale sur `test`, conversion pour processeur<br>**RAG :** corpus documentaire, ChromaDB, BM25, fusion, pilote de réponses<br>**Application :** choix du mode de RAG dans Triage, tableau de bord |
| <p align="center"><a href="https://github.com/KarmasHammam"><img src="https://github.com/KarmasHammam.png?size=160" width="96" alt="Hammam Karmas"></a><br><b>Hammam Karmas</b><br><sub>Binôme MA</sub></p> | **RAG :** Hybrid RAG, agent RAG, comparaison des quatre modes<br>**Inférence :** comparaison FP16, INT8 et INT4<br>**LLMOps :** suivi des expériences dans MLflow<br>**Application :** page Triage et approbation, fiabilité du journal d'audit |
| <p align="center"><a href="https://github.com/MdAmine05"><img src="https://github.com/MdAmine05.png?size=160" width="96" alt="Mohamed Amine Bazza"></a><br><b>Mohamed Amine Bazza</b><br><sub>Binôme HA</sub></p> | **Données et modèles :** dataset GUIDE, script de score, benchmarks Phi et Qwen, évaluation du modèle fine-tuné, KV cache et batching<br>**Agents :** Threat Intelligence, Triage, Response, workflow des six agents, comparaison avec un seul agent<br>**Sécurité :** actions autorisées, intégrité des documents, journal d'audit, tests d'attaque et d'injection<br>**Rapport :** rédaction du rapport final |
| <p align="center"><a href="https://github.com/Ayoub-lah"><img src="https://github.com/Ayoub-lah.png?size=160" width="96" alt="Ayoub Lahlaibi"></a><br><b>Ayoub Lahlaibi</b><br><sub>Binôme HA</sub></p> | **Graphe :** schéma Neo4j, import de GUIDE, MITRE ATT&CK, CISA KEV et CWE<br>**RAG :** Graph RAG et son évaluation<br>**Agents :** Knowledge Graph et Investigation<br>**LLMOps et application :** traces Langfuse, pages Graphe et Investigation, validation humaine |

## Références

**Données et connaissances**

- Microsoft, [GUIDE : Microsoft Security Incident Prediction](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction). Article : S. Freitas et al., *AI-Driven Guided Response for Security Operation Centers with Microsoft Copilot for Security*, 2024, [arXiv:2407.09017](https://arxiv.org/abs/2407.09017).
- MITRE, [ATT&CK Enterprise 20.1](https://github.com/mitre-attack/attack-stix-data) et [CWE 5.1](https://cwe.mitre.org/).
- CISA, [Known Exploited Vulnerabilities](https://github.com/cisagov/kev-data) et [StopRansomware Guide](https://www.cisa.gov/sites/default/files/2025-03/StopRansomware-Guide%20508.pdf).
- NIST, [SP 800-61 révision 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final), réponse aux incidents.

**Modèles et méthodes**

- Qwen Team, *Qwen2.5 Technical Report*, 2024, [arXiv:2412.15115](https://arxiv.org/abs/2412.15115). Qwen2.5-3B est distribué sous licence `qwen-research`.
- M. Abdin et al., *Phi-3 Technical Report*, 2024, [arXiv:2404.14219](https://arxiv.org/abs/2404.14219).
- T. Dettmers et al., *QLoRA: Efficient Finetuning of Quantized LLMs*, NeurIPS 2023, [arXiv:2305.14314](https://arxiv.org/abs/2305.14314).
- P. Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*, NeurIPS 2020, [arXiv:2005.11401](https://arxiv.org/abs/2005.11401).
- G. Cormack, C. Clarke et S. Büttcher, *Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods*, SIGIR 2009, [doi:10.1145/1571941.1572114](https://doi.org/10.1145/1571941.1572114).
