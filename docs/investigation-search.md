# Y8.7 — Choisir la recherche dans Investigation

## 1. Préparer les données locales

Depuis la racine du projet, utiliser Python 3.12 et suivre les prérequis
[GUIDE, Neo4j et Ollama](investigation-ui.md). Pour les modes documentaire et
hybride, placer les trois fichiers officiels du [manifeste](../datasets/rag/sources-v1.json)
dans `datasets/raw/rag` en gardant les noms exacts. Le [guide Vector RAG](vector-rag.md)
décrit les éditions attendues. La préparation vérifie les empreintes des fichiers bruts
et des documents extraits. Ne pas versionner les corpus, les modèles ou les index locaux.

Dans PowerShell, avec uv installé, exécuter les commandes suivantes.

```powershell
uv pip install --python .venv/Scripts/python.exe -r backend/requirements-vector.txt
$env:PYTHONPATH = "backend;."
.\.venv\Scripts\python.exe -m scripts.vector_rag prepare
docker compose -f compose.yaml -f infrastructure/chromadb/official.yaml --profile rag up -d --no-build --wait chromadb
Invoke-RestMethod http://127.0.0.1:8001/api/v2/heartbeat
.\.venv\Scripts\python.exe -m scripts.vector_rag index --strategy rrf
```

Le fichier Compose supplémentaire utilise l’image officielle ChromaDB 1.0.20
épinglée par empreinte et teste la réponse HTTP avec Bash. Il évite l’étape
d’installation de curl par apt. Si le service Chroma du projet est déjà actif
et compatible, conserver le service existant. Utiliser le même projet Compose
pour retrouver le volume de données.

La première indexation télécharge BGE sur Hugging Face et calcule les vecteurs
sur CPU. Attendre la fin du processus pour disposer des deux index. Chroma
doit contenir 3 231 passages pour les 785 documents de cette version. SQLite
FTS5 stocke l’index BM25 sous `.local/indexes/vector`. Le modèle est lu depuis
`.local/models/vector` pendant les recherches, sans téléchargement à la demande.
La variable serveur `CHROMA_URL` permet de changer l’adresse locale par défaut.

## 2. Examiner une alerte

1. Démarrer [FastAPI](guide-api.md) depuis la racine et Vite depuis `frontend`
   avec `npm run dev`. Ouvrir [l’alerte de référence](http://127.0.0.1:5173/#investigation/14-21517:670874).
2. Choisir **Mode de recherche**. La lecture initiale des faits et le bouton
   de génération simple utilisent toujours le parcours court.
3. Cliquer sur **Lancer les six agents**. Après une analyse, changer de mode
   puis cliquer sur **Relancer les six agents**. La sélection ne modifie pas
   le résultat précédent. Chaque exécution peut créer de nouvelles propositions
   dans le journal local. La [validation humaine](investigation-ui.md) est distincte de la recherche et ne déclenche aucune exécution.
4. Lire **Dernière recherche**, la requête documentaire éventuelle et le classement.
   Cliquer sur le numéro d’une preuve pour consulter son contenu, son identifiant
   et le lien officiel quand il existe. Les numéros sont locaux au résultat.
   Pour comparer deux essais, utiliser les identifiants de source.

| Choix | Paramètre rag_mode | Travail de l’agent RAG |
| --- | --- | --- |
| Graph RAG | graph | Recherche dans Neo4j, mode par défaut |
| Vector RAG | vector | Fusion RRF de la recherche dense BGE/Chroma et de BM25 |
| Hybrid RAG | hybrid | Fusion RRF du classement documentaire et du graphe |
| Sans RAG | no_rag | Aucun résultat supplémentaire de l’agent RAG |

Le réglage concerne uniquement l’agent RAG. Les agents Knowledge Graph et Threat
Intelligence continuent de fournir leurs propres faits dans les quatre modes.
Ces essais ne constituent donc pas une comparaison avec un modèle sans aucun contexte.
Qwen intervient dans Triage et Investigation. BGE calcule les embeddings.

Le moteur utilise les indicateurs connus et enrichit les identifiants MITRE
avec les titres du corpus approuvé. Sans indicateur, il utilise la recherche
générique `incident response investigation`. Le mode hybride considère 25 candidats
par moteur et regroupe les passages du même document. La fusion classe les
sources selon leurs rangs. La répartition graphe/document n’est pas fixe.

L’agent RAG renvoie au plus cinq preuves. Investigation utilise jusqu’à deux
passages documentaires en plus des faits déjà disponibles. Response peut citer
les autres résultats. Ces derniers sont consultables séparément et ne peuvent
pas justifier une citation de Qwen. A8 contrôle le format et les références,
l’interprétation reste à vérifier.

## 3. Tester et diagnostiquer

```powershell
$url = "http://127.0.0.1:8000/api/guide/alerts/14-21517:670874/investigation"
$r = Invoke-RestMethod -Method Post -Uri "${url}?mode=soc&rag_mode=hybrid" -TimeoutSec 720
$r.soc | Select-Object requested_rag, rag_mode, document_query, failures
$r.soc.rag_evidence | Select-Object kind, source_id
```

Si la recherche échoue, `rag_mode` vaut null, `requested_rag` conserve le choix
et `failures.rag` indique l’échec. Les autres agents peuvent terminer sur leurs
propres preuves. Vérifier le heartbeat, les empreintes, le cache BGE et les deux
index. Une collection incomplète est refusée. Aucun basculement implicite vers Graph.

Pour vérifier l’API avec les vrais index et un modèle simulé, charger les variables
Neo4j dans le terminal selon le guide API, puis exécuter la commande suivante.

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests/search_live.py
```

Ce test utilise un journal temporaire. Il ne nécessite pas Ollama.
