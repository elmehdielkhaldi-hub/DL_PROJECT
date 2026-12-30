# Suivi Dev_HA (Amine et Ayoub)

État au **25 décembre 2026**. À lire par les quatre membres. Ce fichier explique ce qui est fait côté HA, comment le reproduire, ce qui reste et ce qu'il faut décider ensemble.

Binômes actuels : **MA = Mehdi + Hammam** (`Dev_MA`), **HA = Amine + Ayoub** (`Dev_HA`). `AGENTS.md` et l'ancienne répartition indiquent d'autres binômes et sont à mettre à jour.

**Rapport final :** le brouillon est dans [rapport-final.md](rapport-final.md). Chacun remplit ses parties « À COMPLÉTER » avec des résultats mesurés.

## 1. En bref

| Élément | État |
|---|---|
| Dataset commun `guide_v1` | Fait, dans `Dev_HA` et sur Hugging Face |
| Script d'évaluation commun (A2) | Fait, hallucination et mémoire GPU comprises |
| Références simples | Faites |
| Benchmark Phi | Fait, dans `Dev_HA` |
| Schéma du graphe | Fait, dans `Dev_HA` |
| Import Neo4j | Fait, dans `Dev_HA` |
| Permissions et intégrité du RAG | Fait, dans `Dev_HA`. Intégrité utilisée par l'agent Threat Intelligence, permissions pas encore branchées |
| Agent Threat Intelligence (A5) | Fait, en pull request vers `Dev_HA` |
| KV cache, batching, prefix caching (A7) | Fait avec Phi, à relancer sur le modèle final |
| Journal d'audit et tests d'attaque (A8) | Fait hors workflow : 21 attaques bloquées sur 25. À refaire avec le modèle final |
| Benchmark Qwen de base sur `val` | Fait côté HA : macro F1 0,309, contre 0,207 pour Phi ([rapport](report/05-qwen-benchmark.md)) |
| Fine-tuning Qwen (QLoRA) et évaluation sur `test` | Fait par MA, PR #16. **Macro F1 de 0,583, sous la règle du détecteur (0,668)** : voir la section 4.3 du [rapport final](rapport-final.md) |

La recherche dans le graphe (Y3) et son [évaluation Y4](report/06-graph-evaluation.md) sont dans `Dev_HA`. L’[agent Knowledge Graph Y5](report/07-knowledge-graph-agent.md) a été validé localement sur 15 questions dans un workflow LangGraph autonome. Le raccordement au workflow commun reste à coordonner avec MA.

L'[agent Threat Intelligence A5](report/08-threat-intelligence.md) ajoute les groupes, les logiciels malveillants et les failles exploitées liés à une alerte, à partir de copies locales vérifiées. Guide : [threat-intelligence-agent.md](threat-intelligence-agent.md).

Les [mesures de vitesse A7](report/09-serving.md) montrent un temps divisé par 3,8 avec le KV cache pour 32 tokens. **Le benchmark de qualité doit rester à un incident à la fois** : le batching change certaines réponses.

Les [tests de sécurité A8](report/10-tests-securite.md) ajoutent `AuditedGate` (journal) et `check_assessment` (contrôle de la réponse). **L'agent Response doit utiliser `AuditedGate`**, et tout agent qui affiche une analyse du modèle doit passer par `check_assessment`. Ce contrôle exige du JSON strict.

**Injections :** Qwen de base est manipulable par une seule ligne de texte ([rapport](report/12-injection-qwen.md)). **Les agents Triage et Investigation ne doivent pas envoyer `Alert.title` ni un autre texte libre au modèle.**

**Agent Triage :** fait par HA ([rapport](report/13-agent-triage.md)). Il attend `incident_summary` dans l'état initial, au format exact de `guide_v1`, et renvoie `triage`.

**Agent Response :** fait par HA ([rapport](report/14-agent-response.md)). À placer après Triage et Investigation. L'API garde `AuditedGate` et donne seulement `gate.propose` à l'agent.

**Workflow des six agents :** fait ([rapport](report/16-workflow-soc.md)). Point d'entrée : `build_soc_workflow` dans `backend/app/agents/workflow.py`.

## 2. Dataset commun

Échantillon de Microsoft GUIDE. Chaque incident est résumé en texte, **sans sa réponse**.

| Fichier | Incidents | BenignPositive / FalsePositive / TruePositive | Usage |
|---|---:|---|---|
| `train.jsonl` | 6 000 | 2000 / 2000 / 2000 | fine-tuning |
| `val.jsonl` | 500 | 243 / 150 / 107 | comparer Qwen et Phi |
| `test.jsonl` | 500 | 237 / 149 / 114 | **à ouvrir une seule fois, à la fin** |
| `smoke.jsonl` | 20 | 12 / 7 / 1 | tester le code |

S'ajoutent `graph_evidence.csv` (108 727 lignes, pour Neo4j) et `manifest.json` (SHA-256).

- Aucun incident n'est dans deux ensembles.
- Les codes GUIDE qui signifient « valeur absente » sont vidés.
- `IncidentGrade` (la réponse) n'est ni dans le texte ni dans le graphe.

Télécharger (dépôt privé, il faut un compte invité dans l'organisation et un jeton de lecture) :

```bash
hf auth login
hf download project1deeplearning/cybersoc-guide-triage --repo-type dataset --local-dir datasets/processed/guide_v1
```

Détails : `docs/dataset.md` et `docs/report/01-dataset.md`.

**Limite importante.** Plusieurs incidents différents donnent le même résumé : 63,6 % des textes de `val` existent aussi dans `train`, et 6,2 % des textes distincts de `train` ont plusieurs classes. Un score parfait est impossible.

## 3. Évaluation commune

Même prompt pour tous : `configs/prompts/triage_v1.json` (température 0, 32 tokens maximum).

```bash
python models/benchmark/evaluate.py --gold val.jsonl --pred predictions.jsonl --out resultats.json
```

Une ligne par incident. Seuls `uid` et `raw_output` sont obligatoires :

```json
{"uid": "1-2", "raw_output": "{\"triage\": \"TruePositive\"}", "latency_s": 1.2, "ttft_s": 0.1, "new_tokens": 9}
```

Le script calcule accuracy, précision, rappel, F1 macro et par classe, matrice de confusion, JSON valide, latence, TTFT, tokens/s et hallucination (réponses qui citent une technique, une CVE, un nombre ou un nom absent de l'incident). La mémoire GPU se mesure dans le notebook et se transmet avec `--vram-peak-gib`.

Références sans modèle de langage, sur `val` :

| Méthode | Accuracy | Macro F1 |
|---|---:|---:|
| Toujours répondre `BenignPositive` | 48,6 % | 0,218 |
| Classe majoritaire du détecteur | 67,8 % | 0,652 |

## 4. Benchmark Phi

`microsoft/Phi-3.5-mini-instruct` (version `2fe192450127e6a83f7441aef6e3ca586c338b77`), modèle de base, Kaggle Tesla T4, FP16, attention SDPA, un incident à la fois.

| Mesure | Résultat |
|---|---:|
| Accuracy | 26,2 % |
| Macro F1 | 0,207 |
| JSON strict | 0 % (label lisible dans 499 cas sur 500) |
| Latence moyenne / premier token | 1,41 s / 0,15 s |
| Débit | 22,8 tokens/s |
| Mémoire GPU maximale | 7,32 Gio |
| Hallucination | 0 sur 151 réponses vérifiables |

Phi répond `TruePositive` pour 436 incidents sur 500, alors que 107 le sont. **Il fait moins bien que les deux références simples.** Qwen, mesuré avec le même protocole, fait mieux : [comparaison](report/05-qwen-benchmark.md).

Limites : une seule exécution, un seul prompt, versions des bibliothèques non relevées.

Fichiers (branche `feature/ha-phi-benchmark`) : `models/benchmark/phi/phi_benchmark.ipynb`, `experiments/results/phi_val.json`, `docs/report/03-phi-benchmark.md`.

## 5. Graphe de connaissances (Ayoub)

- **Schéma** : `docs/graph-schema.md`, fusionné dans `Dev_HA`.
- **Import** (PR #4, branche `feature/ha-graph-import`) : GUIDE, MITRE ATT&CK et CISA KEV/CWE vers Neo4j.
- Comptages du `train` vérifiés par Amine sur le CSV : 6 000 incidents, 20 159 alertes, 8 435 comptes, 10 859 IP, 1 675 machines, 48 298 liens `INVOLVES`.
- Liens `USES` : 18 286 importés contre 18 338 dans le CSV. Les 52 paires en moins portent des codes absents d'ATT&CK, conservés dans la propriété `technique_ids`.

## 6. Permissions et intégrité du RAG

Code écrit avec un assistant IA, relu en pull request. Les 28 tests passent.

`backend/app/security/tools.py` :

- Actions autorisées : `isolate_host`, `disable_account`, `block_ip`, `open_ticket` (noms à valider ensemble).
- Tout le reste est refusé : action inconnue, champ en trop, identifiant avec espace ou caractère de shell.
- Le modèle propose (`propose`), l'analyste approuve (`approve`), puis l'exécution est **simulée** (`execute`). Une approbation ne sert qu'une fois.

`backend/app/security/rag_integrity.py` :

- Un manifeste liste les documents relus, leur source et leur SHA-256.
- `load_document` refuse un document inconnu, modifié, absent, hors du dossier ou de source non autorisée.

```bash
pytest -q backend/tests/test_security_tools.py backend/tests/test_rag_integrity.py
```

**À brancher** : MA doit passer ses documents Vector RAG par `load_document` avant indexation, et l'agent Response doit passer par `ActionGate.propose`. Exemple :

```python
manifest = load_manifest(Path("manifest.json"))
document = load_document(Path("knowledge"), "mitre/T1059.md", manifest)
# indexer document.content

gate = ActionGate()
request_id = gate.propose(sortie_du_modele)
gate.approve(request_id, "nom de l'analyste")   # route humaine uniquement
result = gate.execute(request_id)
```

Limites : demandes gardées en mémoire, analyste non authentifié, et un document déjà malveillant au moment de créer le manifeste n'est pas détecté.

## 7. Ce qu'il reste côté HA

Le [suivi Langfuse Y7](report/15-langfuse.md) de la démo Investigation a été validé localement le 28 décembre. Le [guide](langfuse-local.md) décrit les contrôles à reproduire avant intégration.

| Tâche | Qui | Date prévue |
|---|---|---|
| Comparaison base / fine-tuned | Amine | dès réception du modèle |
| Relancer les mesures de vitesse sur le modèle final | Amine | dès réception du modèle |
| Refaire le [test d'injection](report/12-injection-qwen.md) sur le modèle fine-tuné (fait sur Qwen de base) | Amine | dès réception du modèle |
| Relancer l'[agent Triage](report/13-agent-triage.md) avec le modèle fine-tuné, sur `val` | Amine | dès réception du modèle |
| Comparer un seul agent et plusieurs agents | à décider | 30-31 déc. |
| Pages Graphe et Investigation | Ayoub | 27-28 déc. |

## 8. Ce que HA attend de MA

1. L'adaptateur Qwen fine-tuné sur Hugging Face, avec sa révision.
2. La comparaison des quatre modes de RAG sur les mêmes questions.
3. Les mesures FP16, INT8 et INT4, MLflow, et la page de triage et d'approbation.

## 9. Décisions à prendre à quatre

- **Contrats partagés** (`contracts.py`) : ajouter `threat_intel` à `Evidence.kind`, les champs de l'alerte (incident, techniques MITRE, comptes, IP) et une classe pour l'action proposée.
- Qui assemble le README et qui monte la démo.
- Confirmer avec le professeur l'équipe de 4 (le cahier des charges demande 5) et le fine-tuning d'un seul modèle.

Remise : **1er janvier 2027** (GitHub, rapport Markdown, démo de 5 minutes maximum).
