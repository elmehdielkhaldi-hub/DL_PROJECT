# Dataset de triage `guide_v1`

Échantillon de Microsoft GUIDE commun aux quatre membres. Il sert au benchmark Qwen/Phi, au fine-tuning et au Knowledge Graph. Les fichiers sont partagés sur Hugging Face, pas dans Git.

| Fichier | Incidents | Usage |
|---|---:|---|
| `smoke.jsonl` | 20 | tester que le code fonctionne |
| `train.jsonl` | 6 000 (2 000 par classe) | fine-tuning du modèle choisi |
| `val.jsonl` | 500 | comparer Qwen et Phi, régler les paramètres |
| `test.jsonl` | 500 | comparaison finale base / fine-tuned, **une seule fois** |
| `graph_evidence.csv` | 7 020 (108 727 lignes) | import Neo4j, sans la réponse |
| `manifest.json` | | graine, colonnes, SHA-256 |

Chaque ligne JSONL contient `uid`, `split`, `text` et `label`. Le modèle reçoit seulement `text`. La colonne `uid` relie les JSONL et le CSV du graphe.

## Reproduire

```bash
pip install -r scripts/requirements-data.txt
python scripts/prepare_guide.py --raw-dir CHEMIN_DES_CSV
```

Deux exécutions ont donné des fichiers identiques. Python 3.12 et pandas 2.3.3.

## Choix

- Un incident est identifié par `(OrgId, IncidentId)`. Aucun incident n'est dans deux ensembles.
- Le test vient du test officiel ; tout le reste vient du train officiel.
- Les codes qui signifient « valeur absente » sont vidés.
- `IncidentGrade`, `ActionGrouped`, `ActionGranular` et `Usage` sont exclus du texte et du graphe.

## Prompt et évaluation

Prompt commun : `configs/prompts/triage_v1.json`.

```bash
python models/benchmark/evaluate.py --gold val.jsonl --pred predictions.jsonl --out resultats.json
```

Format des prédictions, une ligne par incident. Seuls `uid` et `raw_output` sont obligatoires :

```json
{"uid": "1-2", "raw_output": "{\"triage\": \"TruePositive\"}", "latency_s": 1.2, "ttft_s": 0.1, "new_tokens": 9}
```

Références simples sur `val`, calculées par `models/benchmark/baselines.py` :

| Méthode | Accuracy | Macro F1 |
|---|---:|---:|
| Toujours `BenignPositive` | 48,6 % | 0,218 |
| Classe majoritaire du détecteur principal (appris sur `train`) | 67,8 % | 0,652 |

## Limites

- GUIDE est anonymisé : des incidents différents peuvent avoir le même résumé. `train` contient 2 374 textes distincts sur 6 000. 318 textes de `val` et 306 de `test` existent aussi dans `train`.
- 147 textes de `train` apparaissent avec plusieurs classes : un score parfait est impossible.
- Avec 500 incidents, la marge d'erreur de l'accuracy est d'environ ±4 points.
- Un incident contient 10 000 lignes de preuves : limiter l'import ou l'affichage du graphe.
