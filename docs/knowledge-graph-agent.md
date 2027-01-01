# Y5 — Agent Knowledge Graph

## Y5.5 — Parcours LangGraph

```mermaid
flowchart LR
    START --> knowledge_graph --> END
```

Pour préparer un environnement de développement existant, lancer `uv pip install --python .venv\Scripts\python.exe -r backend/requirements-dev.txt` à la racine.

1. La [démo](../backend/demo_knowledge_graph.py) ouvre la connexion Neo4j et fournit le retriever à l’agent avec la question et la limite choisies.
2. [build_knowledge_graph](../backend/app/agents/knowledge_graph/workflow.py) compile un `StateGraph(KnowledgeGraphState)` avec un seul nœud asynchrone.
3. `result = await workflow.ainvoke({"alert": alert})` lance la recherche. LangGraph conserve les champs d’entrée déclarés et applique les deux champs renvoyés par le nœud. La démo JSON affiche seulement ces deux champs.
4. Le graphe se termine après une seule recherche. Chaque appel est indépendant, sans sauvegarde d’état. La démo ferme ensuite la connexion. Une panne interrompt le parcours.

## 1. Reproduire la démo

Avec le graphe local de Y2 démarré, depuis la racine du dépôt sous PowerShell, lancer les commandes séparément. La connexion utilise les mêmes paramètres locaux que la démo Y3.

```powershell
.venv\Scripts\python.exe backend/demo_knowledge_graph.py
.venv\Scripts\python.exe backend/demo_knowledge_graph.py --query "Quelle machine est commune ?" --top-k 1 --json
.venv\Scripts\python.exe backend/demo_knowledge_graph.py --alert-id absent --json
```

L’alerte par défaut est `14-21517:670874`. Seul son identifiant sert à la recherche. Les autres champs de la démo sont fictifs. La deuxième commande retrouve le compte `14:36` et la machine `14:53` en commun avec `14-1799:1158867`.

## 2. Lire la transition d’état

Le [nœud asynchrone](../backend/app/agents/knowledge_graph/agent.py) reçoit un état contenant une alerte. Dans une fonction asynchrone avec un pilote Neo4j déjà ouvert, l’appel se fait ainsi.

```python
from app.agents.knowledge_graph import KnowledgeGraphAgent, KnowledgeGraphState
from app.rag.graph import GraphRetriever

from app.agents.knowledge_graph.workflow import build_knowledge_graph

state: KnowledgeGraphState = {"alert": alert}
node = KnowledgeGraphAgent(GraphRetriever(driver), query="Quelle machine est commune ?")
workflow = build_knowledge_graph(node)
result = await workflow.ainvoke(state)
print(result["graph_summary"])
```

Le nœud renvoie seulement les champs à remplacer. Le futur orchestrateur devra conserver les autres champs de l’état.

| Champ | Contenu |
|---|---|
| `graph_evidence` | Liste ordonnée des preuves avec leurs identifiants, textes et scores |
| `graph_summary` | Jusqu’à trois observations citées, ou un message indiquant l’absence de relation |

Les deux champs sont facultatifs dans l’extension locale `KnowledgeGraphState`. Le [workflow des six agents](report/16-workflow-soc.md) transmet `graph_evidence` aux agents suivants. Aucun client ni mot de passe ne circule dans l’état.

## 3. Comprendre les limites

Un seul appel au [GraphRetriever](graph-search.md) utilise les requêtes fixes de Y3. La limite par défaut vaut cinq preuves, avec un maximum de vingt. Le délai de quinze secondes couvre la recherche et l’éventuelle sélection. En cas de panne ou de délai dépassé, l’erreur remonte. Une recherche réussie sans correspondance renvoie une liste vide.

La démo reprend les trois premières phrases disponibles. Un client facultatif conforme à `InferenceClient` peut sélectionner jusqu’à trois identifiants parmi les sources fournies. Un choix invalide déclenche le retour au classement initial. Le texte cité provient toujours des preuves. Les tests de sélection utilisent un client simulé. Les journaux de l’agent indiquent le début, le nombre de preuves ou le type d’erreur.

## 4. Tester

```powershell
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider backend/tests/test_knowledge_graph_agent.py backend/tests/test_knowledge_graph_workflow.py
.venv\Scripts\python.exe -m pytest -q -s -p no:cacheprovider backend/tests/knowledge_graph_live.py
```

La première commande lance les tests isolés. La seconde nécessite Neo4j avec les données de Y2. Le premier test compare les 15 classements au [résultat Y4](../experiments/results/graph_y4.json) et vérifie les citations du résumé par défaut. Le second vérifie que l’alerte absente ne produit aucune citation.

```text
Y5: 15 rankings matched, 32/37 retrieved, 24/37 cited
2 passed
```

En cas de refus de connexion, vérifier que Neo4j est démarré et que la démo Y3 fonctionne. Si un classement diffère, relever le cas indiqué par le test et comparer la partition GUIDE et la version ATT&CK à celles de Y4 avant de modifier la référence.

## 5. Préparer l’investigation

Pour Y6, lire les objets de `result["graph_evidence"]` et conserver leurs `source_id` pour citer les faits. Le résumé seul omet huit références pourtant disponibles. Le [rapport Y5](report/07-knowledge-graph-agent.md) détaille ces écarts par famille.
