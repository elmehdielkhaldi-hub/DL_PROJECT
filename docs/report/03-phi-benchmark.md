## 3. Benchmark de Phi-3.5-mini (modèle de base)

### 3.1. Protocole
- Modèle : `microsoft/Phi-3.5-mini-instruct`, version `2fe192450127e6a83f7441aef6e3ca586c338b77`, sans fine-tuning.
- Données : les 500 incidents de `val` (guide_v1). `test` n'a pas été ouvert.
- Révision du dataset : `d8fa231cf1f0ac40230582742d737c03956efb91`, seul envoi de données de l'historique Hugging Face, antérieur à l'exécution.
- Prompt : `configs/prompts/triage_v1.json`, sans modification.
- Génération : sans échantillonnage, 32 tokens maximum, un incident à la fois, un appel de chauffe.
- Matériel : Tesla T4 (Kaggle), FP16, attention SDPA. Versions des bibliothèques non relevées pendant l'exécution :
  elles ne sont pas connues avec certitude. Le notebook les affiche désormais.
- Prérequis Kaggle : GPU T4, accès Internet, secret `HF_TOKEN` (jeton de lecture).

### 3.2. Résultats

| Mesure | Phi-3.5-mini | Toujours BenignPositive | Règle détecteur |
|---|---:|---:|---:|
| Accuracy | 26,2 % | 48,6 % | 67,8 % |
| Macro F1 | 0,207 | 0,218 | 0,652 |

| Classe | Précision | Rappel | F1 |
|---|---:|---:|---:|
| BenignPositive | 0,583 | 0,115 | 0,192 |
| FalsePositive | 0,400 | 0,040 | 0,073 |
| TruePositive | 0,222 | 0,907 | 0,357 |

Latence moyenne 1,41 s (médiane 1,39 s), premier token 0,15 s, 22,8 tokens/s, mémoire GPU maximale 7,32 Gio.
La mémoire GPU a été mesurée dans le notebook avec `torch.cuda.max_memory_allocated`.

![Matrice de confusion de Phi sur la validation](../images/03-phi-val.png)

### 3.3. Hallucination

Une réponse est comptée si elle cite un fait **absent de son incident** : technique MITRE, CVE, nombre ou nom technique. Le script `evaluate.py` fait cette vérification sans modèle de langage. Les chiffres d'un code MITRE ou CVE ne comptent pas comme une quantité. Un code complet est vérifié même en fin de réponse, alors qu'un mot coupé par la limite de tokens est ignoré.

| Mesure | Phi-3.5-mini |
|---|---:|
| Réponses contenant au moins un fait vérifiable | 151 sur 500 |
| Réponses avec un fait absent de l'incident | 0 |

**Contrôle de la mesure :** en comparant chaque réponse à un autre incident tiré au hasard, le script signale en moyenne 112 des 151 réponses (de 103 à 117 sur 20 tirages). Il détecte donc bien les faits qui ne correspondent pas.

Ce zéro ne veut pas dire que Phi raisonne bien. Ses réponses sont coupées à 32 tokens et citent surtout une catégorie recopiée de l'incident. Une mauvaise conclusion tirée de faits exacts n'est pas détectée : elle apparaît dans l'accuracy.

### 3.4. Analyse
Le modèle de base prédit `TruePositive` pour 436 incidents sur 500, alors que 107 le sont réellement.
Il reste sous les deux références simples. Aucune réponse n'est un JSON strict (0 %), mais un label
reste lisible dans 499 cas sur 500. Sur les exemples de contrôle examinés, le modèle ajoute une
explication après l'objet JSON.

### 3.5. Limites
Une seule exécution et un seul prompt, sur la validation. Ces résultats ne permettent pas de comparer
Phi à Qwen tant que Qwen n'est pas mesuré avec le même protocole.
