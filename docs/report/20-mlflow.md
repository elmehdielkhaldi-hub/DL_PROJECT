# Suivi des expériences dans MLflow

**Une commande enregistre dans MLflow tous les résultats publiés dans le dépôt.** Chaque configuration mesurée devient un essai, avec ses réglages, ses scores et son fichier d'origine. On peut alors comparer les modèles et les modes de recherche dans une seule page.

![Accuracy et macro F1 des modèles sur val](../images/20-mlflow-triage-val.png)

## Principe

Les mesures se font sur Kaggle, sur Google Colab ou sur nos ordinateurs. MLflow tourne en local, donc ces machines ne peuvent pas lui écrire directement. Les résultats passent par les fichiers JSON de `experiments/results`, déjà relus dans les pull requests. Le script les lit et ne recalcule rien.

| Expérience | Contenu | Essais |
|---|---|---|
| `triage-val` | Scores de triage sur `val` | Un par modèle ou règle |
| `triage-test` | Scores de triage sur `test` | Un par modèle ou règle |
| `qlora-training` | Rang, taux d'apprentissage, durée et pertes du fine-tuning | Un |
| `rag-comparison` | Les quatre modes sur les questions communes | Un par mode |
| `rag-vector-pilot` | Stratégies de recherche documentaire, 12 questions | Un par stratégie |
| `rag-graph` | Recherche dans le graphe, 15 questions | Un |
| `inference-speed` | KV cache, lots, prefix caching, attention | Un par modèle |
| `agents-and-security` | Agents, attaques, comparaisons deux à deux | Un par fichier |

- **`val` et `test` sont séparés** : leurs scores ne se comparent pas.
- Une expérience apparaît quand son fichier de résultats est présent dans la branche.
- Chaque essai garde l'empreinte SHA-256 de son fichier. Relancer la commande n'ajoute que les résultats nouveaux ou modifiés.

## Utiliser

Depuis la racine :

```bash
make start-llmops
pip install -r scripts/requirements-mlflow.txt
python -m scripts.track_experiments --dry-run
python -m scripts.track_experiments
```

`--dry-run` affiche les essais sans rien envoyer. Ouvrir ensuite <http://127.0.0.1:5000>, choisir une expérience, puis la vue graphique. Chercher `macro_f1` pour comparer les modèles.

Pour ajouter une expérience, enregistrer son fichier JSON dans `experiments/results` et relancer la commande. Pour un nouveau modèle de triage, compléter aussi ses réglages dans `TRIAGE_PARAMS` ([script](../../scripts/track_experiments.py)).

## Vérification

Le 30 décembre 2026, avec MLflow 3.8.1 dans Docker : 17 essais ajoutés au premier lancement, 0 au second. Le macro F1 du modèle fine-tuné sur `test` relu dans MLflow est identique à celui du fichier (0,583).

```bash
python -m pytest -q backend/tests/test_track_experiments.py
```

Les tests vérifient que chaque fichier de résultats du dépôt peut être lu. Ils n'ont pas besoin du serveur.

## Limites

- **Les essais sont importés après la mesure.** Leur date dans MLflow est celle de l'import, pas celle de l'expérience.
- L'entraînement n'a pas enregistré la perte étape par étape : seules les valeurs finales du [fichier de l'adapter](../../experiments/results/qwen_qlora_training.json) sont disponibles.
- La base MLflow est locale à chaque ordinateur. Chacun la remplit avec la même commande.
