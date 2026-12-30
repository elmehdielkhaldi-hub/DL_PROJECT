# Hybrid RAG et agent RAG

Le Hybrid RAG réunit les passages du [Vector RAG](vector-rag.md) et les relations du [Graph RAG](graph-search.md) dans un seul classement. L’agent RAG lance cette recherche depuis LangGraph et ajoute les preuves citées à l’état de l’investigation.

```mermaid
flowchart LR
    A[Alerte et question] --> V[Vector RAG]
    A --> G[Graph RAG]
    V --> F[Fusion RRF]
    G --> F
    F --> R[Agent RAG]
```

## Fusion

[HybridRetriever](../backend/app/rag/hybrid.py) implémente le protocole commun `Retriever`. Il suit la [proposition de fusion](hybrid-evaluation.md) des deux binômes.

1. Les deux moteurs reçoivent la même alerte et la même question. Chacun renvoie jusqu’à 25 candidats (`candidates`).
2. Les passages d’un même document comptent une seule fois, à leur meilleur rang. Les identifiants du graphe restent inchangés.
3. Chaque source reçoit `1 / (60 + rang)`. La similarité cosinus et les priorités du graphe n’ont pas la même échelle, donc seuls les rangs sont comparés.
4. Le résultat garde les `top_k` premières preuves, avec leur identifiant et leur type d’origine. Une égalité est départagée par l’ordre alphabétique des identifiants.

Une source sans résultat est acceptée. Une panne de ChromaDB ou de Neo4j interrompt la recherche : un résultat partiel ne doit pas passer pour un résultat hybride.

## Agent RAG

[RagAgent](../backend/app/agents/rag/agent.py) accepte les quatre modes de recherche. Il suffit de changer de retriever pour les comparer.

```python
from app.agents.rag import RagAgent
from app.agents.rag.workflow import build_rag
from app.rag.hybrid import HybridRetriever

retriever = HybridRetriever(document_retriever, graph_retriever)
result = await build_rag(RagAgent(retriever)).ainvoke({"alert": alert})
result["retrieval"].evidence
```

| Champ ajouté | Contenu |
|---|---|
| `retrieval` | Le `RetrievalResult` complet, dans l’ordre du classement |
| `rag_summary` | La première ligne des trois premières preuves, avec leur source |

Sans question explicite, l’agent cherche les identifiants ATT&CK et CVE déjà connus, puis le titre de l’alerte. L’agent n’appelle aucun modèle. Les passages restent des données non fiables pour les agents suivants.

## Essayer en local

Préparer les documents et les deux index avec le [guide Vector RAG](vector-rag.md), puis importer le graphe avec le [guide du graphe](graph-schema.md). L’index doit être construit avec `--strategy rrf`. Depuis la racine, dans PowerShell :

```powershell
$env:PYTHONPATH = 'backend'
python -m scripts.hybrid_rag --query "Which mitigations apply to valid accounts?"
python -m scripts.hybrid_rag --query "Which mitigations apply to valid accounts?" --mode graph --json
```

Les modes disponibles sont `no_rag`, `vector`, `graph` et `hybrid`. Le mode `no_rag` sert de référence : il renvoie une liste de preuves vide sans ouvrir ChromaDB, Neo4j ni modèle.

Neo4j lit `NEO4J_PASSWORD` dans `.env` ou dans l’environnement. Sous Windows, si le premier téléchargement du modèle échoue sur un lien symbolique (`WinError 1314`), relancer la même commande.

## Essai réel du 29 décembre 2026

L’alerte GUIDE `1063-75298:669646` est associée à la technique T1539. La question a été fixée avant de lire les résultats.

```powershell
python -m scripts.hybrid_rag --alert-id 1063-75298:669646 --query "Which mitigations apply to T1539 Steal Web Session Cookie?" --mode hybrid --json
```

| Rang | Source | Preuve |
|---:|---|---|
| 1 | Graphe | `attack:T1539:M1017` |
| 2 | Corpus | `vector:mitre-t1539:001650` |
| 3 | Graphe | `guide:alert:1063-75298:1536315` |
| 4 | Corpus | `vector:mitre-t1550-004:000000` |
| 5 | Graphe | `attack:T1539:TA0006` |

- Le passage de rang 2 figure mot pour mot dans la fiche MITRE T1539, sous la mesure User Training. Son lien mène à cette fiche.
- Le CSV GUIDE associe bien l’alerte à T1539. Il confirme aussi le compte et l’IP partagés avec l’alerte de rang 3.
- La fiche T1550.004 de rang 4 est une technique voisine. Elle n’est pas associée à l’alerte dans GUIDE.
- Le graphe relie six mesures à T1539. Une seule apparaît dans ce top 5.

Un deuxième passage a donné le même résultat. Cet essai vérifie le fonctionnement sur un seul cas et ne mesure pas la pertinence.

## Tester

```powershell
python -m pytest -q backend/tests/test_hybrid_retriever.py backend/tests/test_rag_agent.py backend/tests/test_hybrid_rag_command.py
```

Ces tests n’utilisent ni ChromaDB, ni Neo4j, ni modèle.

## Limites

- Un seul cas a été essayé avec ChromaDB et Neo4j réels. Aucun score Hybrid RAG n’est publié.
- Les deux moteurs n’ont aujourd’hui aucun identifiant commun. La fusion alterne donc leurs résultats, le graphe en premier en cas d’égalité. Une correspondance entre une technique du graphe et sa fiche MITRE reste à valider par les deux binômes.
- Le corpus documentaire est en anglais. Une question en français peut donner de moins bons passages, alors que le graphe reconnaît les deux langues.
- La comparaison sans RAG, Vector, Graph et Hybrid attend un jeu de questions commun.
- Dans le [workflow des six agents](report/16-workflow-soc.md), l’agent Investigation lit au plus deux passages documentaires.
