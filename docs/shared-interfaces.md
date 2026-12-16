# Interfaces communes des binômes

Les interfaces sont importables sous `app` avec le dossier `backend` sur le chemin Python, comme dans l’image FastAPI et la configuration Pytest. Les appels de recherche et de génération sont asynchrones.

## Alertes et preuves

`Alert`, `Evidence` et `Assessment` conservent leurs champs et leurs valeurs par défaut dans [contracts.py](../backend/app/contracts.py). Le frontend lit toujours la liste d’alertes JSON de `GET /api/alerts`. `Evidence.source_id` identifie une source. Les champs facultatifs gardent les mêmes valeurs par défaut, dont `score=None` et une liste `evidence_ids` vide.

## Recherche

Depuis une fonction asynchrone, les quatre configurations s’utilisent via le même protocole [Retriever](../backend/app/rag/base.py).

```python
result = await retriever.retrieve(alert, query="Review login events", top_k=5)
```

Le graphe peut exploiter l’objet `Alert` et la recherche documentaire peut utiliser la requête textuelle. `top_k` est un entier strictement positif qui limite le résultat final après classement ou fusion. `RetrievalResult.evidence` conserve l’ordre du résultat. Une recherche réussie sans preuve renvoie une liste vide. Les erreurs de service remontent à l’appelant.

| Mode | Preuves acceptées |
| --- | --- |
| `no_rag` | Liste vide |
| `vector` | Preuves de type `vector` |
| `graph` | Preuves de type `graph` |
| `hybrid` | Preuves de l’une ou des deux sources, chacune avec son type d’origine |

Un score est facultatif. La fusion devra définir sa propre manière de comparer les scores des deux sources.

## Inférence et tests

[InferenceClient](../backend/app/inference/client.py) reçoit un prompt et renvoie le texte généré. Le modèle, sa révision, l’adresse du service et le délai d’attente seront configurés par l’adaptateur. `system_prompt` est réservé aux consignes de confiance. Les alertes et preuves externes restent dans le prompt d’entrée en tant que données. Un résultat destiné à devenir un `Assessment` doit être validé avant utilisation.

Le client simulé renvoie le texte fourni à sa construction. L’équipe peut développer ses tests avec ce résultat déterministe en local.

```python
import asyncio

from app.inference.client import InferenceClient
from app.inference.fake import FakeInferenceClient

client: InferenceClient = FakeInferenceClient("Synthetic analysis")
text = asyncio.run(
    client.generate(
        "Summarize the demo alert",
        system_prompt="Answer with one sentence.",
        max_tokens=64,
        temperature=0.0,
    )
)
```

## État du futur graphe

[AgentState](../backend/app/agents/state.py) est un `TypedDict`. Seul `alert` est requis à l’initialisation. Les étapes de recherche et d’analyse pourront renseigner respectivement `retrieval` et `assessment`. Lire les champs facultatifs avec `state.get(...)` tant que leur étape n’a pas été exécutée. Les clients, connexions et secrets restent dans la configuration d’exécution. Chaque champ utilise une mise à jour par remplacement. Si des nœuds sont exécutés en parallèle, prévoir un seul nœud d’écriture par champ dans une même étape ou définir une fusion explicite lors de l’intégration. [Documentation LangGraph sur le schéma et les réducteurs](https://docs.langchain.com/oss/python/langgraph/graph-api#state)

## Vérifications

Lancer `make test` et `make lint` depuis la racine. La suite vérifie les règles des quatre modes, le client simulé et le JSON de la route réellement consommée par React. Depuis `frontend/`, lancer `npm ci` puis `npm run build` pour vérifier TypeScript et compiler l’interface.
