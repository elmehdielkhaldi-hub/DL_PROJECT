# Benchmark de Qwen2.5-3B et comparaison avec Phi

Sur les 500 incidents de `val`, **Qwen de base fait mieux que Phi** : macro F1 de 0,309 contre 0,207, et 100 % de JSON strict contre 0 %. Les deux restent sous la règle simple du détecteur (0,652).

## Protocole

- Modèle : `Qwen/Qwen2.5-3B-Instruct`, version `aa8e72537993ba99e69dfaafa59ed015b17504d1`, sans fine-tuning. C'est la version que MA a fine-tunée.
- Même protocole que [Phi](03-phi-benchmark.md) : `val`, prompt `triage_v1`, FP16, SDPA, un incident à la fois, sans échantillonnage, 32 tokens maximum, Tesla T4.
- Python 3.13.16, PyTorch 2.11.0, Transformers 5.20.2, accelerate 1.15.0. Exécution du 25 décembre 2026.
- **Pénalité de répétition :** Qwen applique par défaut une pénalité de 1,05, même sans échantillonnage. Phi n'en a pas. La mesure principale la désactive. Une seconde exécution avec 1,05 donne la même matrice de confusion : ce réglage n'influence pas la comparaison.

## Résultats

| Mesure | Phi-3.5-mini | Qwen2.5-3B | Règle du détecteur |
|---|---:|---:|---:|
| Accuracy | 26,2 % | 43,6 % | 67,8 % |
| Macro F1 | 0,207 | 0,309 | 0,652 |
| F1 BenignPositive | 0,192 | 0,659 | 0,736 |
| F1 FalsePositive | 0,073 | 0,000 | 0,700 |
| F1 TruePositive | 0,357 | 0,268 | 0,520 |
| JSON strict | 0 % | 100 % | sans objet |
| Latence moyenne | 1,41 s | 0,48 s | sans objet |
| Premier token | 0,15 s | 0,10 s | sans objet |
| Tokens/s | 22,8 | 19,9 | sans objet |
| Mémoire GPU maximale | 7,32 Gio | 5,92 Gio | sans objet |

![Matrices de confusion de Phi et de Qwen](../images/05-phi-qwen-val.png)

La seule réponse illisible, donnée par Phi sur un incident `BenignPositive`, compte comme une erreur et n'apparaît pas dans la figure.

Le contrôle automatique des faits ne s'applique pas à Qwen : ses réponses contiennent seulement le JSON, donc aucun fait à vérifier. **Ce n'est pas un taux d'hallucination de 0 %.**

## Comparaison incident par incident

| Incidents | Nombre |
|---|---:|
| Bien classés par les deux | 67 |
| Bien classés par Phi seulement | 64 |
| Bien classés par Qwen seulement | 151 |
| Mal classés par les deux | 218 |

L'écart d'accuracy est de 17,4 points. Le test exact de McNemar donne p ≈ 3 × 10⁻⁹, **une valeur à lire avec prudence** : ce test suppose des observations indépendantes. Or les 500 incidents n'ont que 292 résumés distincts, un même résumé revient jusqu'à 60 fois, et chaque modèle donne toujours la même réponse à un même résumé.

Nous avons donc refait la comparaison avec **un seul vote par résumé distinct** :

| Résumés distincts | Nombre |
|---|---:|
| Phi a plus de bonnes réponses | 43 |
| Qwen a plus de bonnes réponses | 97 |
| Égalité | 152 |

Le test du signe exact donne p ≈ 6 × 10⁻⁶. L'avantage de Qwen se maintient donc sur `val`. La taille de l'écart dépend en revanche de la fréquence des résumés répétés, et rien ne garantit la même différence sur d'autres données.

## Analyse

- Qwen répond `BenignPositive` 291 fois, `TruePositive` 206 fois et `FalsePositive` 3 fois. **Il ne retrouve aucun des 150 `FalsePositive`.**
- Phi retrouve plus de `TruePositive` (97 sur 107, contre 42 pour Qwen), mais parce qu'il donne cette réponse presque partout.
- Qwen est environ 3 fois plus rapide par incident, surtout parce qu'il s'arrête après le JSON : 9 ou 10 tokens, contre 32 pour Phi. Son débit en tokens/s est un peu plus faible.

**Portée du choix :** Qwen est retenu comme **modèle de base pour poursuivre les essais de triage**. Il a le meilleur macro F1 sur `val`, respecte le format demandé et utilise moins de mémoire. Il n'est pas utilisable tel quel, puisqu'il ne retrouve aucun `FalsePositive`. Ses capacités d'investigation, pour l'agent Y6, ne sont pas mesurées ici et restent à évaluer séparément.

## Limites

- Une seule exécution par réglage et un seul prompt.
- Les résumés répétés limitent l'indépendance des observations. Le test par résumé distinct réduit ce problème, sans le supprimer si des résumés différents se ressemblent.
- Qwen2.5-3B est distribué sous licence `qwen-research`, à respecter avant toute publication du modèle.

## Reproduire

Notebook : `models/benchmark/qwen/qwen_benchmark.ipynb`, avec un GPU T4, Internet et le secret `HF_TOKEN` (lecture). Les réponses brutes déjà mesurées sont sur Hugging Face : [emplacement et empreintes](../protocole-comparaison-modeles.md#prédictions-de-référence). Placer `qwen_val.jsonl` dans `outputs/qwen/`, puis :

```bash
python models/benchmark/evaluate.py --gold datasets/processed/guide_v1/val.jsonl \
  --pred outputs/qwen/qwen_val.jsonl --vram-peak-gib 5.92 --out experiments/results/qwen_val.json
python models/benchmark/compare.py --gold datasets/processed/guide_v1/val.jsonl \
  --a outputs/phi/phi_val.jsonl --b outputs/qwen/qwen_val.jsonl --names phi qwen \
  --out experiments/results/phi_vs_qwen_val.json
python scripts/plot_confusion.py
```
