# Y4.1 — Définir les références de recherche

Les [15 questions et réponses de Y4.2](graph-reference-cases.md) sont disponibles pour relecture.

L’objectif est de retrouver les sources qui répondent à une question. Les étiquettes de classification des incidents ne servent pas à cette mesure.

## 1. Annoter avant de classer

Préparer 15 cas GUIDE v1 pour le graphe. Pour chaque cas, choisir une alerte, formuler une question précise, puis relever tous les identifiants pertinents dans les données ou par une requête indépendante sans limite. Faire relire les références avant de lancer le classement. Varier les comptes, les IP, les machines, les tactiques et les mesures. Traiter séparément les questions sans source attendue.

## 2. Reproduire un exemple hors évaluation

Cette alerte a servi au développement de Y3. Elle sert uniquement à vérifier le protocole.

```json
{
  "case_id": "demo-ip",
  "alert_id": "14-21517:670874",
  "query": "Quelles autres alertes partagent la même IP ?",
  "expected_source_ids": ["guide:alert:14-106875:671277", "guide:alert:14-56624:672750"]
}
```

Dans Neo4j Browser, vérifier les deux voisins de l’IP anonymisée `14:345`.

```cypher
MATCH (:Incident {split:'train'})-[:CONTAINS]->(a:Alert {id:'14-21517:670874'})
      -[:INVOLVES]->(ip:IP)<-[:INVOLVES]-(b:Alert)<-[:CONTAINS]-(:Incident {split:'train'})
WHERE a <> b AND b.org_id = a.org_id AND ip.org_id = a.org_id
RETURN DISTINCT b.id, ip.id ORDER BY b.id
```

Depuis la racine du dépôt dans PowerShell, lancer la recherche.

```powershell
.venv\Scripts\python.exe backend/demo_graph.py --alert-id 14-21517:670874 --query "Quelles autres alertes partagent la même IP ?" --top-k 5 --context
```

## 3. Mesurer

- **Recall@5** par question = nombre de sources attendues distinctes dans les cinq premiers résultats divisé par le nombre total de sources attendues. Calculer ensuite la moyenne des rappels par question.
- **Rang réciproque** = 1 divisé par le rang du premier résultat pertinent, ou 0 en l’absence de résultat pertinent. La moyenne donne le MRR. Si la recherche est limitée à cinq résultats, nommer la mesure MRR@5.

Sur le cas de démonstration, les deux sources figurent aux rangs 1 et 2. Le rappel vaut 2/2 et le rang réciproque vaut 1/1. Ces valeurs ne constituent pas une évaluation des 15 cas.

## 4. Reproduire les calculs Y4.3

Depuis la racine du dépôt dans PowerShell, utiliser la base Neo4j de Y2 et les paramètres locaux de la démo Y3.

```powershell
.venv\Scripts\python.exe -m scripts.graph_references
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests/test_evaluate_graph.py
.venv\Scripts\python.exe backend/evaluate_graph.py
```

Le [script](../backend/evaluate_graph.py) vérifie la présence des alertes, puis fournit au moteur une alerte et le texte de sa question. Les identifiants attendus servent uniquement à la notation. Un résultat vide vaut zéro. Une erreur de connexion interrompt le calcul.

Pour chaque question, la première requête demande cinq preuves. Si ces cinq preuves sont hors cible, la profondeur double jusqu’au premier résultat pertinent ou à l’épuisement du classement. Le script contrôle la stabilité des positions déjà observées. Une première réponse au rang 6 donne un rang réciproque de 1/6 et un rang réciproque à 5 de zéro.

Le [rapport JSON](../experiments/results/graph_y4.json) est remplacé à chaque exécution réussie. Utiliser `--out .local/second-run.json` pour conserver une deuxième exécution. Les clés `summary`, `by_category` et `cases` donnent respectivement la moyenne des 15 questions, les moyennes par famille et le détail des classements. Les scores utilisent les identifiants de source, sans comparer le texte des réponses.

Pour vérifier un cas dans PowerShell, exécuter les deux lignes suivantes.

```powershell
$report = Get-Content -Raw -Encoding UTF8 experiments/results/graph_y4.json | ConvertFrom-Json
$report.cases | Where-Object case_id -eq 'mitigation-03' | Format-List
```

Sur cette exécution, trois des six mesures attendues figurent dans le top 5 et la première arrive au rang 2. Le rappel et le rang réciproque valent donc chacun 0,5 pour cette question. La moyenne des rappels accorde le même poids à chaque question, quelle que soit la taille de sa liste de référence.
