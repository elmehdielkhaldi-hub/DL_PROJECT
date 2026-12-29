## 1. Préparation du dataset GUIDE

**Objectif.** Créer un échantillon de triage commun aux quatre membres, pour comparer
Qwen et Phi puis fine-tuner un seul modèle. Chaque incident est résumé en texte, sans sa réponse.

**Environnement.** WSL2 Ubuntu, Python 3.12.3, pandas 2.3.3, graine 42, 2026-12-20.

**Commandes.**

```bash
python scripts/prepare_guide.py --raw-dir ../../data
python -m pytest -q
python scripts/check_dataset.py
```

**Résultat.** 28 tests passent.

| split | incidents | BenignPositive | FalsePositive | TruePositive |
|---|---:|---:|---:|---:|
| train | 6000 | 2000 | 2000 | 2000 |
| val | 500 | 243 | 150 | 107 |
| test | 500 | 237 | 149 | 114 |
| smoke | 20 | 12 | 7 | 1 |

Quatre contrôles réussis : aucun incident dans deux ensembles, aucune réponse dans les textes,
`train` équilibré, fichiers conformes aux SHA-256 de `manifest.json`.

![Tests](../images/01-tests.png)
![Vérification du dataset](../images/01-check-dataset.png)

### Références simples (validation, 500 incidents)

Ces deux règles n'utilisent aucun modèle de langage. Un modèle doit les dépasser pour être utile.

| Méthode | Accuracy | Macro F1 | F1 BenignPositive | F1 FalsePositive | F1 TruePositive |
|---|---:|---:|---:|---:|---:|
| Toujours BenignPositive | 48,6 % | 0,218 | 0,654 | 0,000 | 0,000 |
| Classe majoritaire du détecteur | 67,8 % | 0,652 | 0,736 | 0,700 | 0,520 |

Matrice de confusion de la règle du détecteur (lignes : vraie classe, colonnes : réponse).

| | Benign | False | True |
|---|---:|---:|---:|
| **BenignPositive** | 183 | 15 | 45 |
| **FalsePositive** | 39 | 98 | 13 |
| **TruePositive** | 32 | 17 | 58 |

![Règle majoritaire](../images/01-baseline-majority.png)
![Règle du détecteur](../images/01-baseline-detector.png)

### Références simples (test, 500 incidents)

Calculées le 25 décembre 2026, après l'évaluation finale de Qwen sur `test`. Les règles sont les mêmes que sur `val`, sans modification.

| Méthode | Accuracy | Macro F1 | F1 BenignPositive | F1 FalsePositive | F1 TruePositive |
|---|---:|---:|---:|---:|---:|
| Toujours BenignPositive | 47,4 % | 0,214 | 0,643 | 0,000 | 0,000 |
| Classe majoritaire du détecteur | 68,6 % | 0,668 | 0,730 | 0,717 | 0,557 |
| Détecteur, 194 résumés inédits seulement | 70,6 % | 0,639 | 0,798 | 0,556 | 0,564 |

```bash
D=datasets/processed/guide_v1
python models/benchmark/baselines.py --data $D --split test
python models/benchmark/evaluate.py --gold $D/test.jsonl --pred outputs/baselines/detector_test.jsonl \
  --seen $D/train.jsonl $D/val.jsonl --out experiments/results/detector_test.json
```

### Interprétation et limites

- L'accuracy seule est trompeuse : la règle « toujours Benign » obtient 48,6 % mais ne trouve
  aucune alerte réelle (macro F1 0,218). On rapporte donc toujours le macro F1.
- `TruePositive` est la classe la plus difficile, même pour la règle du détecteur (F1 0,52).
- Avec 500 incidents, la marge d'erreur de l'accuracy est d'environ ±4 points : un écart plus petit
  entre deux modèles ne permet pas de conclure.
- GUIDE est anonymisé : les titres d'alertes, comptes et machines sont des codes. Le modèle apprend
  donc à classer, pas à rédiger des explications.

### Textes répétés entre les ensembles

```bash
python scripts/check_text_overlap.py
```

| Mesure | Résultat |
|---|---:|
| Textes distincts dans `train` (sur 6 000 incidents) | 2 374 |
| Textes de `train` avec plusieurs étiquettes différentes | 147 (6,2 %) |
| Textes de `val` déjà présents dans `train` | 318 sur 500 (63,6 %) |
| Textes de `test` déjà présents dans `train` | 306 sur 500 (61,2 %) |
| Recopier l'étiquette de `train` sur les textes de `val` répétés | 239 sur 318 (75,2 %) |
| Recopier l'étiquette de `train` sur les textes de `test` répétés | 228 sur 306 (74,5 %) |

![Textes répétés](../images/01-text-overlap.png)

**Interprétation.** Le résumé d'un incident est grossier : plusieurs incidents différents donnent
le même texte, parfois avec des étiquettes différentes. Même pour un texte déjà vu, la bonne étiquette
n'est retrouvée que dans environ 75 % des cas. Ces 75 % sont calculés sur les textes répétés
seulement : ils ne sont pas comparables à l'accuracy de 67,8 % des références, qui porte sur
les 500 incidents. Les 182 incidents de `val` et les 194 de `test` dont le texte est nouveau
sont ceux où un modèle doit vraiment généraliser.
