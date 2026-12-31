# Quantification : FP16, INT8 et INT4

Sur les 500 incidents de `val`, **INT4 divise la mémoire GPU par 2,9** (2,01 Gio au lieu de 5,80) pour 1,2 point d'accuracy en moins, un écart non significatif. En contrepartie, une réponse prend 0,91 s au lieu de 0,48 s. **INT8 garde presque les mêmes réponses que FP16, mais il est 4 fois plus lent.**

## Protocole

- Modèle : `Qwen/Qwen2.5-3B-Instruct` avec l'adapter QLoRA de l'équipe. L'adapter est fusionné une seule fois, en FP16. Les trois versions partent des mêmes poids.
- INT8 : LLM.int8 de bitsandbytes. INT4 : NF4 avec double quantification et calcul en FP16.
- Données : les 500 incidents de `val`. `test` n'est pas utilisé.
- Prompt `triage_v1`, SDPA, un incident à la fois, sans échantillonnage, 32 tokens maximum. Un appel de chauffe n'est pas compté.
- Google Colab, Tesla T4, exécution du 30 décembre 2026. Les versions exactes sont dans [`quantization_run.json`](../../experiments/results/quantization_run.json).

**Contrôle :** les 500 réponses FP16 sont identiques, mot pour mot, à celles de l'évaluation du modèle fine-tuné faite par HA avec une autre version de Transformers.

## Résultats

| Mesure | FP16 | INT8 | INT4 |
|---|---:|---:|---:|
| Accuracy | 62,0 % | 61,8 % | 60,8 % |
| Macro F1 | 0,601 | 0,597 | 0,592 |
| F1 BenignPositive | 0,683 | 0,681 | 0,665 |
| F1 FalsePositive | 0,643 | 0,640 | 0,625 |
| F1 TruePositive | 0,477 | 0,470 | 0,487 |
| JSON strict | 100 % | 100 % | 100 % |
| Même classe que FP16 | 500 | 490 | 469 |
| Mémoire du modèle | 5,76 Gio | 3,18 Gio | 1,93 Gio |
| Mémoire GPU maximale | 5,80 Gio | 3,27 Gio | 2,01 Gio |
| Latence moyenne | 0,48 s | 1,96 s | 0,91 s |
| Premier token | 0,10 s | 0,26 s | 0,15 s |
| Tokens/s | 19,8 | 4,9 | 10,4 |

## Comparaison incident par incident

| Incidents | INT8 | INT4 |
|---|---:|---:|
| Bien classés par FP16 seulement | 5 | 17 |
| Bien classés par la version quantifiée seulement | 4 | 11 |
| p du test exact de McNemar | 1,00 | 0,34 |
| p avec un vote par résumé distinct | 1,00 | 0,11 |

Aucun écart n'est significatif. **Cela ne prouve pas que les versions sont équivalentes** : avec 500 incidents, une petite perte peut passer inaperçue. INT4 change la classe de 31 incidents sur 500.

## Choix

- **FP16** quand le GPU a assez de mémoire, comme le T4 : c'est la version la plus rapide, avec le meilleur score mesuré.
- **INT4** quand la mémoire manque. Il est plus léger et deux fois plus rapide qu'INT8.
- **INT8** n'est pas retenu : sa perte de vitesse est la plus forte, et INT4 économise plus de mémoire.

## Limites

- Une seule exécution, sur un seul type de GPU et avec des réponses très courtes (9 ou 10 tokens).
- Les vitesses sont celles de bitsandbytes. Un autre format, comme GGUF ou AWQ, peut donner un autre classement.
- La mémoire est celle allouée par PyTorch, sans le contexte CUDA.

## Refaire la mesure

Ouvrir [`quantization_benchmark.ipynb`](../../models/benchmark/quantization/quantization_benchmark.ipynb) dans Kaggle ou Google Colab avec un GPU T4, puis tout exécuter (environ 35 minutes, sans token). Calculer ensuite les scores :

```bash
python models/benchmark/evaluate.py --gold val.jsonl \
  --pred qwen_finetuned_int4_val.jsonl --vram-peak-gib 2.01 \
  --out experiments/results/qwen_finetuned_int4_val.json
python models/benchmark/compare.py --gold val.jsonl \
  --a qwen_finetuned_fp16_val.jsonl --b qwen_finetuned_int4_val.jsonl \
  --names FP16 INT4 --out experiments/results/fp16_vs_int4_val.json
```
