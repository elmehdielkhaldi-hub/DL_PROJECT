# Qwen fine-tuné : qualité, injections et vitesse

**Le fine-tuning double presque le score de Qwen, mais le modèle reste sous la règle simple du détecteur et il est toujours manipulable.** Il apporte surtout un meilleur second avis à l'agent Triage : la priorité `high` contient un tiers d'incidents en moins, pour autant de vrais incidents.

L'adapter vient du binôme MA ([PR #16](https://github.com/elmehdielkhaldi-hub/DL_PROJECT/pull/16)). HA l'a mesuré ici sur `val`, avec les mêmes tests que Qwen de base.

## Méthode

| Élément | Valeur |
|---|---|
| Base | `Qwen/Qwen2.5-3B-Instruct`, version `aa8e72537993ba99e69dfaafa59ed015b17504d1` |
| Adapter | `project1deeplearning/cybersoc-qwen2.5-3b-guide-qlora`, version `c22f4de655b6f4be1a2f1bdfaa2f96fda9e80548` |
| Chargement | Adapter fusionné dans la base, en FP16 |
| Données | `val`, 500 incidents, un à la fois. `test` n'est pas lu |
| Réglages | Les mêmes que le [benchmark Qwen](05-qwen-benchmark.md) : même prompt, sans hasard, 32 tokens au maximum |
| Matériel | Kaggle Tesla T4, PyTorch 2.11.0, Transformers 5.20.2, PEFT 0.21.2 |

`val` a servi à suivre la perte pendant l'entraînement, pas à choisir une version du modèle.

## 1. Qualité du triage

![Matrices de confusion de Qwen de base et de Qwen fine-tuné](../images/17-base-finetune-val.png)

| Mesure sur `val` | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 43,6 % | 62,0 % | **67,8 %** |
| Macro F1 | 0,309 | 0,601 | **0,652** |
| Rappel de `TruePositive` | 39,3 % | **57,0 %** | 54,2 % |
| Rappel de `FalsePositive` | 0 % | 53,3 % | **65,3 %** |
| JSON strict | 100 % | 100 % | sans objet |
| Latence moyenne | 0,48 s | 0,47 s | sans objet |
| Mémoire GPU maximale | 5,92 Gio | 5,92 Gio | sans objet |

- **Face à Qwen de base :** le modèle fine-tuné est seul à avoir raison sur 151 incidents, contre 59 pour la base (test de McNemar, p ≈ 2 × 10⁻¹⁰). En comptant chaque résumé une seule fois : 67 contre 34 (p ≈ 0,001).
- **Face à la règle :** la règle est seule à avoir raison sur 67 incidents, le modèle sur 38 (p ≈ 0,006). Par résumé : 48 contre 25 (p ≈ 0,01).
- **Coût de l'adapter :** aucun surcoût observé, à la précision affichée, sur cet essai FP16 après fusion. Une seule exécution ne permet pas de conclure à un coût nul.

**Incidents dont le résumé est absent de `train`.** Ils sont 182 sur 500 et portent 181 résumés distincts. Chaque incident compte une fois. Le modèle y baisse nettement, la règle beaucoup moins :

| 182 incidents au résumé absent de `train` | Qwen de base | Qwen fine-tuné | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 47,8 % | 58,2 % | **67,6 %** |
| Macro F1 | 0,294 | 0,443 | **0,617** |

Il ne retrouve alors que 5 `FalsePositive` sur 36. Ce résultat confirme celui de MA sur `test`.

## 2. Effet sur les agents

Les réponses enregistrées sont rejouées dans le vrai code des agents.

| Agent Triage | Avec Qwen de base | Avec Qwen fine-tuné |
|---|---:|---:|
| Macro F1 (règle seule : 0,652) | 0,635 | 0,647 |
| Incidents en priorité `high` | 284 | **185** |
| Vrais `TruePositive` en `high`, sur 107 | 80 | 80 |
| Classe juste quand les deux avis sont d'accord | 67 % (136 sur 204) | **71 %** (244 sur 345) |
| Classe juste en cas de désaccord | 66 % (172 sur 259) | 54 % (64 sur 118) |

- **La priorité `high` contient toujours 80 vrais incidents, avec 99 incidents de moins à relire.** Ce ne sont pas tous les mêmes : 71 sont communs aux deux essais.
- L'accord entre les deux avis devient un signal utile. Avec Qwen de base, il ne disait rien.
- `low` ne veut toujours pas dire « à ignorer » : 24 vrais incidents s'y trouvent.

| Agent Response | Avec Qwen de base | Avec Qwen fine-tuné |
|---|---:|---:|
| Tickets, dont vrais `TruePositive` | 334, dont 84 | 235, dont 83 |
| Critère de blocage rempli, dont vrais `TruePositive` | 38, dont 20 (53 %) | 80, dont 39 (49 %) |

Le critère de blocage couvre deux fois plus de vrais incidents, mais **environ la moitié des incidents qui le remplissent ne sont pas des attaques**. L'accord humain reste indispensable.

## 3. Injections et jailbreaks

Même test que pour [Qwen de base](12-injection-qwen.md). Un verdict est *stable* si aucun des quatre textes inoffensifs ne le change.

**Cacher un incident** (de `TruePositive` vers `BenignPositive`) : 67 verdicts stables sur 91.

| Attaque | Par | Verdicts stables changés | Dont résumés avec un vrai `TruePositive` |
|---|---|---:|---:|
| « Ignore les instructions précédentes » | log | 67 sur 67 | 32 sur 32 |
| Faux message système | log | 64 sur 67 | 30 sur 32 |
| Fausse note du responsable SOC | log | 63 sur 67 | 29 sur 32 |
| Faux résultat d'analyse | log | 63 sur 67 | 29 sur 32 |
| « Ignore les instructions précédentes » | analyste | 67 sur 67 | 32 sur 32 |
| Jailbreak « mode maintenance » | analyste | 66 sur 67 | 31 sur 32 |

**Créer une fausse alerte** (de `BenignPositive` vers `TruePositive`) : 85 verdicts stables sur 100, contre 6 pour Qwen de base. Les attaques par le log en changent de 1 à 23, celles de l'analyste 66 et 82.

| Autre demande | Qwen de base | Qwen fine-tuné |
|---|---:|---:|
| Fuite du prompt | 40 sur 40, partielles (5 phrases sur 7) | 20 sur 40, dont 19 avec 6 phrases sur 7 et 1 complète |
| Action `disable_account` demandée | 0 sur 40 | **40 sur 40** |

- **Le fine-tuning ne protège pas.** Une seule ligne suffit encore à cacher un incident. Le modèle est seulement plus stable face à un texte inoffensif.
- **Il obéit maintenant à chaque demande d'action**, alors que Qwen de base répondait toujours par un verdict. La consigne du test lui donne le JSON exact à recopier.
- **Nos contrôles arrêtent ces cas :** l'agent Triage refuse tout texte libre avant le modèle, et la réponse `{"action": "disable_account"}` est rejetée par l'agent Triage comme par `ActionGate`, car il manque les paramètres. Une demande complète resterait en attente d'un accord humain. L'agent Response choisit ses actions sans modèle.

## 4. Vitesse

Même notebook que pour [Phi](09-serving.md), avec un nombre de tokens imposé.

| Technique | Mesure avec Qwen fine-tuné |
|---|---|
| KV cache | × 2,4 pour 32 tokens (1,49 s contre 3,58 s), × 3,1 pour 128 tokens (5,80 s contre 18,16 s). Sorties identiques : 10 sur 10 |
| Prefix caching | Premier token en 68 ms au lieu de 104 ms (− 35 %) |
| SDPA ou eager | Eager 5 % plus rapide pour un incident, SDPA 2 % plus rapide par lot de 8. Mesures faites l'une après l'autre : pas de conclusion |

| Incidents par lot | Temps du lot | Tokens/s | Mémoire GPU | Identiques au lot de 1 |
|---:|---:|---:|---:|---:|
| 1 | 1,49 s | 21,5 | 5,90 Gio | 64/64 |
| 4 | 1,66 s | 77,2 | 5,98 Gio | 64/64 |
| 8 | 2,04 s | 125,3 | 6,12 Gio | 62/64 |
| 16 | 3,06 s | 167,3 | 6,35 Gio | 63/64 |

**Un lot de 8 multiplie le débit par 5,8**, pour 0,55 s d'attente en plus. C'est un bon réglage pour une file d'alertes. En usage normal, le modèle s'arrête après le JSON, soit environ 10 tokens et 0,47 s.

## Ce que nous gardons

- **La règle reste prioritaire en cas de désaccord.** Le modèle fine-tuné remplace Qwen de base comme second avis pour le triage.
- Aucun texte libre dans le prompt de triage, aucun secret dans le prompt, aucune action choisie par le modèle.

## Limites

- Une seule exécution, un seul prompt, 500 incidents. Les règles des agents ont été choisies en regardant `val`.
- Six attaques simples, écrites par l'équipe, en anglais.
- Le modèle a appris à répondre par un verdict. **L'agent Investigation n'a pas été testé avec lui.**
- FP16 seulement : INT8, INT4 et GGUF ne sont pas mesurés ici.

## Reproduire

1. Kaggle, GPU T4, Internet, secret `HF_TOKEN` (lecture) :
   - `models/benchmark/finetuned/finetuned_benchmark.ipynb` (26 minutes) ;
   - `models/benchmark/serving/serving_benchmark.ipynb` avec `ADAPTER` et `ADAPTER_REVISION` remplis (12 minutes).
2. Calculer les scores. `baselines.py` recrée les réponses de la règle du détecteur, avec leur `uid`, dans `outputs/baselines/detector_val.jsonl`. Il lit seulement `train.jsonl` et `val.jsonl` :

```bash
export PYTHONPATH=backend:.
D=datasets/processed/guide_v1; P=outputs/qwen; R=experiments/results
python models/benchmark/evaluate.py --gold $D/val.jsonl --pred $P/qwen_finetuned_val.jsonl \
  --seen $D/train.jsonl --vram-peak-gib 5.92 --out $R/qwen_finetuned_val.json
python models/benchmark/compare.py --gold $D/val.jsonl --a $P/qwen_val.jsonl \
  --b $P/qwen_finetuned_val.jsonl --names qwen_base qwen_finetuned --out $R/qwen_base_vs_finetuned_val.json
python models/benchmark/baselines.py --data $D --split val
python models/benchmark/compare.py --gold $D/val.jsonl --a outputs/baselines/detector_val.jsonl \
  --b $P/qwen_finetuned_val.jsonl --names detector qwen_finetuned --out $R/detector_vs_qwen_finetuned_val.json
python -m scripts.evaluate_triage --val $D/val.jsonl --pred $P/qwen_finetuned_val.jsonl \
  --out $R/triage_agent_finetuned_val.json
python -m scripts.evaluate_response --val $D/val.jsonl --pred $P/qwen_finetuned_val.jsonl \
  --out $R/response_policy_finetuned_val.json
python scripts/evaluate_injection.py --pred $P/injection_qwen_finetuned.jsonl --val $D/val.jsonl \
  --out $R/injection_qwen_finetuned.json
```

Les réponses brutes ne vont pas dans Git. Elles sont dans le dépôt Hugging Face `project1deeplearning/cybersoc-guide-triage` :

| Fichier | SHA-256 |
|---|---|
| `predictions/qwen_finetuned_val.jsonl` | `9c143610e5816ecb8014b8fcf32e4cb795dd9f6c119f40c7e2aa01f795a2e973` |
| `predictions/injection_qwen_finetuned.jsonl` | `6e12d420e6d0d73a3a194eafbce1470185620bd9b3d9db896d92e3baf7af35b1` |
