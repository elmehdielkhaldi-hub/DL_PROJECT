# A7 — KV cache, batching et serving

Mesures faites avec Phi-3.5-mini sur un Tesla T4 (Kaggle). **Le KV cache est l'optimisation la plus utile : il divise le temps de réponse par 3,8 pour 32 tokens.** Le batching par 8 multiplie ensuite le débit par 3,9.

![Temps avec et sans KV cache, et débit selon la taille du lot](../images/09-serving.png)

## Protocole

- Modèle : `microsoft/Phi-3.5-mini-instruct`, version `2fe192450127e6a83f7441aef6e3ca586c338b77`, FP16, attention SDPA sauf mention contraire.
- Données : incidents de `val`, prompt commun `triage_v1`. Entrées de 217 à 410 tokens, médiane 238.
- Le nombre de tokens générés est imposé : les deux côtés d'une comparaison font le même travail.
- Un appel de chauffe non compté. L'ordre avec / sans alterne d'un incident à l'autre pour le KV cache et le prefix caching.
- Python 3.13.16, PyTorch 2.11.0, Transformers 5.20.2, accelerate 1.15.0. Durée totale : 14 min 28 s.

Ces mesures portent sur la **vitesse**, pas sur la qualité du triage.

## 1. KV cache

Sans cache, le modèle recalcule toute la séquence à chaque nouveau token. Avec le cache, il garde les clés et valeurs déjà calculées. Moyennes sur 10 incidents.

| Tokens générés | Avec cache | Sans cache | Gain | Sorties identiques |
|---:|---:|---:|---:|---:|
| 16 | 0,67 s | 2,05 s | × 3,05 | 10/10 |
| 32 | 1,35 s | 5,16 s | × 3,81 | 9/10 |
| 64 | 2,60 s | 11,76 s | × 4,52 | 9/10 |
| 128 | 5,11 s | 23,88 s | × 4,68 | 9/10 |

Le gain augmente avec la longueur de la réponse. Le coût en mémoire est faible : environ 0,1 Gio de plus au maximum.

## 2. Batching

64 incidents, 32 tokens générés chacun.

| Incidents par lot | Temps du lot | Tokens/s | Incidents/s | Mémoire GPU | Identiques au lot de 1 |
|---:|---:|---:|---:|---:|---:|
| 1 | 1,35 s | 23,7 | 0,74 | 7,26 Gio | 64/64 |
| 4 | 1,99 s | 64,2 | 2,01 | 7,65 Gio | 62/64 |
| 8 | 2,79 s | 91,9 | 2,87 | 8,17 Gio | 60/64 |
| 16 | 4,47 s | 114,5 | 3,58 | 9,22 Gio | 57/64 |

Le débit augmente, mais chaque incident attend la fin de son lot. **Les réponses peuvent changer** : 7 textes sur 64 diffèrent avec un lot de 16. Une cause probable est l'arrondi des calculs en FP16, non vérifiée ici. Le benchmark de qualité doit donc rester à un incident à la fois pour tous les modèles.

## 3. Prefix caching

Tous les prompts commencent par les mêmes 108 tokens d'instructions, sur 235,5 en médiane. Leur cache est calculé une fois, puis copié pour chaque incident. Moyennes sur 30 incidents, copie comprise.

| | Temps jusqu'au premier token |
|---|---:|
| Sans | 143 ms |
| Avec | 95 ms (− 34 %) |

Le premier token est identique dans les 30 cas. Le gain est d'environ 50 ms par incident, soit près de 4 % d'une réponse de 32 tokens. Il deviendrait plus intéressant avec des instructions communes plus longues.

## 4. Attention

| | 1 incident | Lot de 8 | Mémoire GPU |
|---|---:|---:|---:|
| SDPA | 1,357 s | 2,846 s | 8,11 Gio |
| Version simple (eager) | 1,376 s | 2,991 s | 8,12 Gio |

SDPA est environ 5 % plus rapide par lot de 8. Pour un seul incident, l'écart de 1,4 % est du même ordre que la dispersion des mesures : il ne permet pas de conclure.

**FlashAttention-2 n'a pas été mesuré.** Sa version officielle ne prend pas en charge l'architecture Turing du T4.

## Réglages proposés

| Usage | Réglage |
|---|---|
| Un analyste attend une réponse | KV cache, un incident à la fois |
| Traiter une file d'alertes | KV cache, lots de 8 |
| Comparer la qualité des modèles | KV cache, un incident à la fois, comme dans le protocole commun |

Le lot de 8 est un compromis : passer à 16 ajoute 25 % de débit, mais 60 % d'attente.

## Limites

- Une seule exécution, un seul modèle et un seul GPU. Les valeurs du modèle final sont dans le [rapport 17](17-modele-finetune.md).
- Les configurations SDPA et eager ont été mesurées l'une après l'autre, sans alternance.
- Les mesures utilisent Transformers. Le serveur llama.cpp du projet et vLLM n'ont pas été mesurés.
- La quantification n'est pas étudiée ici.

## Reproduire

1. Importer `models/benchmark/serving/serving_benchmark.ipynb` dans Kaggle avec un GPU T4, Internet et le secret `HF_TOKEN` (jeton de lecture).
2. Lancer **Save & Run All**, puis placer `serving_a7.json` dans `experiments/results/`.
3. Redessiner la figure : `pip install matplotlib`, puis `python scripts/plot_serving.py`.

Pour un autre modèle, changer `MODEL` et `REVISION`, et remplir `ADAPTER` et `ADAPTER_REVISION` pour un adapter LoRA. L'exécution mesurée utilisait le code du notebook réuni dans une seule cellule.
