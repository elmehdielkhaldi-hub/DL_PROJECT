# Comparer Qwen et Phi : protocole et consignes

> **Fait le 25 décembre 2026 par HA.** Qwen de base est mesuré sur `val` : [résultats et comparaison](report/05-qwen-benchmark.md). Ce document reste la référence pour mesurer un autre modèle.

Pour Mehdi, Hammam et leur assistant IA. Phi est déjà mesuré : Qwen doit l'être **dans les mêmes conditions**.

## Consigne à copier dans votre assistant IA

```text
Lis AGENTS.md et docs/protocole-comparaison-modeles.md. Nous devons mesurer Qwen
avec exactement le même protocole que Phi. Partez du notebook
models/benchmark/phi/phi_benchmark.ipynb. Changez seulement ce que la section
« Étapes » indique. N'ouvrez jamais test.jsonl. N'inventez aucun résultat : une
mesure non faite est notée « non mesurée ».
```

## Ce qui doit rester identique

| Élément | Valeur |
|---|---|
| Données | `val.jsonl`, 500 incidents (`smoke.jsonl`, 20, pour tester le code) |
| Révision du dataset | `d8fa231cf1f0ac40230582742d737c03956efb91` |
| Prompt | `configs/prompts/triage_v1.json`, sans modification |
| Génération | sans échantillonnage, 32 tokens maximum, un incident à la fois |
| Matériel | Kaggle Tesla T4, FP16, attention SDPA, un appel de chauffe non compté |
| Score | `models/benchmark/evaluate.py`, sans modification |

## Résultat de Phi

| Mesure | Phi-3.5-mini | Règle du détecteur (sans modèle) |
|---|---:|---:|
| Accuracy | 26,2 % | 67,8 % |
| Macro F1 | 0,207 | 0,652 |
| JSON strict | 0 % | |
| Latence moyenne / premier token | 1,41 s / 0,15 s | |
| Tokens/s | 22,8 | |
| Mémoire GPU maximale | 7,32 Gio | |
| Hallucination (fait absent de l'incident) | 0 sur 151 réponses vérifiables | |

## Étapes

1. Le notebook Phi, `triage_v1.json` et `evaluate.py` sont dans `Dev_HA`, pas encore dans `main` ni dans `Dev_MA`. Dans l'ordre :
   - HA les envoie dans `main` par une pull request depuis `Dev_HA` ;
   - après cette fusion, MA synchronise `main` vers `Dev_MA` par pull request ;
   - MA crée ensuite `feature/ma-qwen-benchmark` depuis `Dev_MA`.
2. Avoir un accès en lecture à `project1deeplearning/cybersoc-guide-triage` sur Hugging Face.
3. Copier le notebook Phi vers `models/benchmark/qwen/qwen_benchmark.ipynb` et changer :
   - `MODEL` : le modèle Qwen choisi (proposé : `Qwen/Qwen2.5-3B-Instruct`, licence `qwen-research`) ;
   - `REVISION` : le commit complet de ce modèle, relevé sur Hugging Face ;
   - le fichier de sortie `phi_val.jsonl` en `qwen_val.jsonl` ;
   - le texte d'introduction, qui parle de Phi.
4. Sur Kaggle : GPU T4, Internet activé, secret `HF_TOKEN` (jeton de lecture). Ne jamais écrire le jeton dans le notebook.
5. Exécuter. Noter les versions des bibliothèques (première cellule) et la ligne `vram_peak_gb`.
6. Télécharger `qwen_val.jsonl` dans `outputs/qwen/` (hors Git), puis calculer les scores :

```bash
python models/benchmark/evaluate.py \
  --gold datasets/processed/guide_v1/val.jsonl \
  --pred outputs/qwen/qwen_val.jsonl \
  --out experiments/results/qwen_val.json \
  --vram-peak-gib VALEUR
```

   Remplacer `VALEUR` par la valeur `vram_peak_gb` affichée par le notebook. Le script calcule aussi l'hallucination. Ses autres scores n'ont pas changé depuis la première version.

7. Déposer les réponses brutes sur Hugging Face, pour vérifier les scores et comparer les modèles incident par incident (droit d'écriture requis) :

```bash
hf upload project1deeplearning/cybersoc-guide-triage outputs/qwen/qwen_val.jsonl predictions/qwen_val.jsonl --repo-type dataset
```

## Fichiers à livrer

```text
models/benchmark/qwen/qwen_benchmark.ipynb
experiments/results/qwen_val.json
docs/report/05-qwen-benchmark.md
docs/images/05-qwen-val.png
```

Le rapport suit le plan de `docs/report/03-phi-benchmark.md` : protocole, résultats, analyse, limites.

Format d'une prédiction, une ligne par incident (`uid` et `raw_output` obligatoires) :

```json
{"uid": "1-2", "raw_output": "{\"triage\": \"TruePositive\"}", "latency_s": 1.2, "ttft_s": 0.1, "new_tokens": 9}
```

## Choisir le modèle (proposition)

- Décider sur `val` uniquement. `test` reste fermé jusqu'à la comparaison base / fine-tuned.
- Critère principal : le macro F1. Regarder ensuite la mémoire et la latence.
- Avec 500 incidents, l'incertitude sur une accuracy est de l'ordre de quatre points. C'est un ordre de grandeur, pas un seuil de décision.
- Les deux modèles répondent aux mêmes incidents. Pour juger leur écart d'accuracy, comparer par `uid` : les incidents que seul Phi classe bien, et ceux que seul Qwen classe bien (test exact de McNemar sur ces deux nombres).
- `compare.py` fait ce calcul. Il donne aussi le résultat avec un seul vote par résumé distinct, car beaucoup de résumés se répètent.
- Écrire le choix et sa raison dans le README.

## Prédictions de référence

Les réponses brutes, avec leur `uid`, sont dans le dépôt privé `project1deeplearning/cybersoc-guide-triage` sur Hugging Face, révision `2fc20796991d6fb9e69dd3c4db76db03d763cd47`. Elles ne vont pas dans Git.

| Fichier | Contenu | SHA-256 |
|---|---|---|
| `predictions/phi_val.jsonl` | Phi | `fef1ae9eeb089c6809085aa1e3120d2d00064e985d995e4c9bb5d09fc8cde3fb` |
| `predictions/qwen_val.jsonl` | Qwen, pénalité 1,0 | `72724c226b7b55a524ec5e51f642bb2a20cfe000340718a9e8b89968eb599288` |
| `predictions/qwen_val_default_penalty.jsonl` | Qwen, pénalité 1,05 | `59b1d12b80f5d5c7a35b8e5d0bdcf352fce12b704e15e08b0ddfabaee305f980` |

Les réponses du modèle fine-tuné ont été ajoutées ensuite : voir le [rapport 17](report/17-modele-finetune.md).

Télécharger, vérifier les empreintes, puis refaire les deux comparaisons :

```bash
hf download project1deeplearning/cybersoc-guide-triage --repo-type dataset \
  --revision 2fc20796991d6fb9e69dd3c4db76db03d763cd47 --include "predictions/*.jsonl" --local-dir outputs/hf
sha256sum outputs/hf/predictions/*.jsonl

P=outputs/hf/predictions
GOLD=datasets/processed/guide_v1/val.jsonl
# 64 succès propres à Phi, 151 propres à Qwen
python models/benchmark/compare.py --gold $GOLD --a $P/phi_val.jsonl --b $P/qwen_val.jsonl --names phi qwen
# Les deux réglages de Qwen : même matrice de confusion
python models/benchmark/evaluate.py --gold $GOLD --pred $P/qwen_val.jsonl
python models/benchmark/evaluate.py --gold $GOLD --pred $P/qwen_val_default_penalty.jsonl
```

Les fichiers ont des fins de ligne LF. Un téléchargement depuis Kaggle sous Windows peut les convertir en CRLF, ce qui change l'empreinte mais pas les scores.

## Pull request

De `feature/ma-qwen-benchmark` vers `Dev_MA`, relue par le binôme, puis `Dev_MA` vers `main`.
