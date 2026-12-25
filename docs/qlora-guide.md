# Fine-tuning QLoRA de triage

Le binôme MA a entraîné Qwen2.5-3B-Instruct avec QLoRA. Le pipeline accepte l’identifiant et la révision complète du modèle de base. Le benchmark sur le jeu de test mesure le gain apporté par cet adaptateur.

## Données

Le format supervisé GUIDE fournit `uid`, `split`, `text` et `label`. Utiliser `train.jsonl` pour l’entraînement et `val.jsonl` pour la validation. Conserver `test.jsonl` pour la comparaison finale Base/QLoRA. `graph_evidence.csv` alimente Neo4j et ne contient pas les classes cibles. Le fichier JSONL d’évaluation Graph RAG dans GitHub contient des questions et des preuves attendues. [Dataset privé sur Hugging Face](https://huggingface.co/datasets/project1deeplearning/cybersoc-guide-triage)

Télécharger uniquement les fichiers nécessaires à l’entraînement depuis la révision utilisée par l’équipe. La commande ci-dessous utilise la révision déclarée dans le benchmark Phi. Si HA publie une autre version, valider collectivement le changement avant de comparer les scores. Les fichiers téléchargés et les poids restent hors Git.

```bash
hf auth login
hf download project1deeplearning/cybersoc-guide-triage train.jsonl val.jsonl manifest.json --repo-type dataset --revision d8fa231cf1f0ac40230582742d737c03956efb91 --local-dir datasets/processed/guide_v1
```

Le [prompt partagé](https://github.com/elmehdielkhaldi-hub/DL_PROJECT/blob/main/configs/prompts/triage_v1.json) est intégré à `main`. Après synchronisation de `Dev_MA` avec `main` par PR, passer directement `--prompt configs/prompts/triage_v1.json`. En attendant, extraire la version de `origin/main` dans le dossier local ignoré depuis la racine du dépôt.

```bash
python -c "from pathlib import Path; from subprocess import check_output; p=Path('.local/triage_v1.json'); p.parent.mkdir(exist_ok=True); p.write_bytes(check_output(['git','show','origin/main:configs/prompts/triage_v1.json']))"
python models/fine_tuning/train_qlora.py --prompt .local/triage_v1.json --validate-only
```

Ce contrôle vérifie les deux empreintes du manifeste, les identifiants, les splits et l’absence des libellés cibles dans les résumés. Il signale aussi les résumés de validation identiques à des résumés d’entraînement. Rapporter ce chevauchement lors de l’évaluation de la généralisation. Pour vérifier tous les artefacts lors de la préparation des données, HA maintient `scripts/check_dataset.py` dans `Dev_HA`.

## Lancement sur Kaggle

Activer Internet et un GPU CUDA, par exemple une Tesla T4. Utiliser le PyTorch CUDA fourni par Kaggle. Dans le notebook, attacher le secret de lecture `HF_TOKEN`, puis effectuer le téléchargement depuis la racine du dépôt avec cette cellule.

```python
from huggingface_hub import snapshot_download
from kaggle_secrets import UserSecretsClient

snapshot_download(
    "project1deeplearning/cybersoc-guide-triage",
    repo_type="dataset",
    revision="d8fa231cf1f0ac40230582742d737c03956efb91",
    allow_patterns=["train.jsonl", "val.jsonl", "manifest.json"],
    local_dir="datasets/processed/guide_v1",
    token=UserSecretsClient().get_secret("HF_TOKEN"),
)
```

Utiliser un seul GPU visible pendant l’entraînement.

Sur Tesla T4, le calcul utilise FP16 et le script rétablit les paramètres LoRA entraînables en FP32 après l’initialisation de TRL. Le modèle de base reste quantifié en 4 bits. Relancer l’essai court après une modification du script ou de l’environnement.

```bash
pip install -r models/fine_tuning/requirements-qlora.txt
CUDA_VISIBLE_DEVICES=0 python models/fine_tuning/train_qlora.py \
  --prompt .local/triage_v1.json \
  --dataset-revision d8fa231cf1f0ac40230582742d737c03956efb91 \
  --model "$SELECTED_MODEL_ID" --model-revision "$SELECTED_MODEL_SHA" \
  --max-steps 5 --output-dir outputs/guide-qlora-smoke
```

Renseigner `SELECTED_MODEL_ID` et `SELECTED_MODEL_SHA` avec le choix validé par l’équipe. Pour un premier entraînement complet, omettre `--max-steps` et choisir un dossier de sortie vide. Les valeurs initiales sont un rang LoRA de 16, une époque et un budget de 512 tokens. Le script refuse les exemples qui dépassent le budget afin de préserver le JSON cible. L’entraînement part d’un modèle 4 bits NF4 et calcule la perte sur la complétion. Le dossier de sortie contient l’adaptateur, le tokenizer et `run.json`. La perte de validation suit l’entraînement. Le benchmark ci-dessous évalue la qualité du triage à partir des prédictions. [Configuration QLoRA](https://huggingface.co/docs/peft/main/developer_guides/quantization) · [Format TRL](https://huggingface.co/docs/trl/v0.26.2/en/sft_trainer)

## Benchmark Qwen de base et QLoRA

Importer le [notebook de benchmark](../notebooks/benchmark_qwen_base_vs_qlora.ipynb) dans Kaggle. Garder le notebook et ses entrées privés, activer Internet et un GPU Tesla T4, puis rattacher le secret `HF_TOKEN`. Ajouter l’archive de l’adaptateur ou le dossier extrait comme entrée Kaggle. Lancer **Save Version → Save & Run All** et ouvrir **Output → benchmark_qwen** pour récupérer `metrics.json` et `predictions.csv`.

### Configuration du run mesuré

- Modèle de base `Qwen/Qwen2.5-3B-Instruct` à la révision `aa8e72537993ba99e69dfaafa59ed015b17504d1`.
- Adaptateur `qwen-full-20261225-010724-157784`, rang 16. Une époque sur 6 000 incidents, avec 500 incidents de validation. La perte d’entraînement finale est de 0,0929.
- Dataset GUIDE à la révision `d8fa231cf1f0ac40230582742d737c03956efb91`. Le benchmark utilise les 500 incidents de test. Le sous-ensemble de 194 incidents contient les résumés absents de train et validation après normalisation de la casse et des espaces.
- Tesla T4, NF4 avec calcul FP16, lots de huit, génération gloutonne et maximum de 32 nouveaux tokens. Le débit mesure uniquement les appels de génération synchronisés, après échauffement.

### Résultats

| Métrique | Qwen de base | Qwen + QLoRA |
|---|---:|---:|
| F1 macro sur les 500 incidents | 24,66 % | 58,26 % |
| Exactitude sur les 500 incidents | 26,40 % | 58,40 % |
| Rappel TruePositive sur les 500 incidents | 15,79 % | 69,30 % |
| Réponses conformes au JSON attendu | 100 % | 100 % |
| F1 macro sur les 194 résumés inédits | 25,51 % | 42,66 % |
| Rappel FalsePositive sur les 194 résumés inédits | 61,54 % | 15,38 % |
| Débit de génération, incidents/s | 4,61 | 2,92 |

Le F1 macro gagne 33,60 points sur le test complet et 17,15 points sur le sous-ensemble inédit. Sur ce sous-ensemble, QLoRA retrouve 6 des 39 incidents FalsePositive, contre 24 pour Qwen de base. Les métriques ont été recalculées à partir des 500 prédictions, et les empreintes des trois fichiers de l’adaptateur ont été vérifiées. Le [rapport agrégé](../experiments/results/qwen_qlora_test.json) est versionné. Les exports détaillés sont conservés localement dans `outputs/benchmark_qwen/`, qui est ignoré par Git.

### Comparaison des modèles sur la validation

La comparaison de Qwen de base et Phi sur les 500 incidents de validation GUIDE a été réalisée par le binôme HA et intégrée à `Dev_HA`. Qwen obtient un F1 macro de 0,309 et Phi de 0,207. Le jeu de test sert à l’évaluation finale Base/QLoRA. [Benchmark Qwen/Phi sur `val`](https://github.com/elmehdielkhaldi-hub/DL_PROJECT/pull/17)

### Étapes restantes

- Valider en équipe le compromis entre qualité de triage par classe et débit, puis publier l’adaptateur et sa configuration dans un dépôt Hugging Face privé avec une révision explicite.
- Intégrer le modèle retenu à l’interface commune d’inférence du backend.
