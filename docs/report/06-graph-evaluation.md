# Y4 — Évaluation de la recherche dans le graphe

Sur 15 questions, le Graph RAG obtient **93,33 % de Recall@5 moyen** et un **MRR de 0,90**. La première source pertinente apparaît au premier rang pour 12 questions et au deuxième pour les trois questions sur les mesures de protection.

![Recall@5 et MRR sur les cinq familles de questions](../images/y4-scores.svg)

## Protocole et reproductibilité

Le [jeu de référence](../graph-reference-cases.md) couvre 15 organisations et cinq familles de trois questions. Les 37 sources attendues ont été établies à partir de GUIDE v1 et d’ATT&CK Enterprise 20.1 avant la recherche. Le graphe contient la partition d’entraînement. Le moteur reçoit une alerte et une question. La notation compare les identifiants de source sans appeler de modèle génératif.

Deux exécutions sur la même base ont produit des [résultats JSON](../../experiments/results/graph_y4.json) identiques octet par octet. Pour reproduire la comparaison depuis la racine du dépôt, suivre le [guide de calcul](../graph-evaluation.md), puis exécuter ces commandes dans PowerShell.

```powershell
.venv\Scripts\python.exe backend/evaluate_graph.py --out .local/y4-repeat.json
(Get-FileHash experiments/results/graph_y4.json).Hash -eq (Get-FileHash .local/y4-repeat.json).Hash
.venv\Scripts\python.exe scripts/plot_graph_results.py
```

## Analyse des erreurs

![Positions des sources attendues pour chaque question](../images/y4-ranks.svg)

Douze questions retrouvent toutes leurs références. Les cinq sources absentes du top 5 apparaissent plus loin dans le classement, comme le montre une recherche complémentaire à K = 30.

| Cas | Rangs des sources pertinentes | Rappel à 5 |
|---|---|---:|
| host-03 | 1, 2, 5, 6 | 3/4 |
| tactic-03 | 1, 3, 5, 7 | 3/4 |
| mitigation-03 | 2, 4, 5, 7, 8, 10 | 3/6 |

Le rappel moyen donne le même poids à chaque question. Le rapport global de 32 sources retrouvées sur 37 attendues vaut 86,49 % et pondère davantage les questions qui ont de nombreuses réponses. La présence de six références pour `mitigation-03` limite le rappel moyen maximal à 98,89 %. Le MRR et le MRR@5 coïncident puisque toutes les questions ont une première réponse pertinente avant le sixième rang.

### Pourquoi les mesures arrivent-elles au deuxième rang ?

Dans les trois questions, le mot « technique » active la même priorité que « mesure » ou « protections ». La première tactique et la première mesure obtiennent chacune 2 points. Le [classement](../../backend/app/rag/graph_ranking.py) conserve alors l’ordre des familles et place la tactique en premier.

Dans un essai exploratoire distinct, remplacer « technique » par « activité » fait passer la première mesure du rang 2 au rang 1 dans les trois cas. Le nombre de mesures retrouvées dans le top 5 reste identique. Les questions originales et le classement de référence ont été conservés. Une amélioration à tester sur de nouvelles questions serait de distinguer l’objet demandé de son contexte.

## Portée

Ces résultats décrivent la récupération de preuves sur un petit échantillon ciblé du corpus indexé. Ils ne permettent pas de conclure sur les incidents de test, la qualité d’une réponse générée ou la supériorité du graphe sur la recherche vectorielle. La [préparation de la comparaison hybride](../hybrid-evaluation.md) reste à valider avec le binôme MA.
