# CyberSOC AI

Socle de développement local du prototype SOC de Mehdi, Ayoub, Hammam et Amine. La version 0.1 affiche deux alertes synthétiques de PostgreSQL dans React via FastAPI. Elle fournit les services et contrats de départ pour développer le benchmark Qwen/Phi, le RAG et les agents défensifs de triage et d’investigation. Les décisions de réponse du futur prototype passent par une approbation humaine et une simulation journalisée.

## Démarrage après clonage

Installer Git, GNU Make et Docker avec Compose v2. Sur Windows, utiliser WSL2 avec Docker Desktop démarré et l’intégration activée dans la distribution WSL. Pour travailler sous WSL, cloner de préférence dans le dossier Linux de la distribution. Sur macOS ou Linux, exécuter les mêmes commandes depuis le terminal. Vérifier l’accès au moteur avec `docker info`.

```bash
git clone https://github.com/elmehdielkhaldi-hub/DL_PROJECT.git
cd DL_PROJECT
make setup
```

Ouvrir [le tableau de bord](http://127.0.0.1:3000) pour voir les deux alertes. La [page de triage](docs/report/21-page-triage.md) lance les agents et demande votre accord avant toute action. L’[API OpenAPI](http://127.0.0.1:8000/docs) expose `/health`, `/ready` et `/api/alerts`. Le premier lancement télécharge les images et dépendances. Un GPU, un modèle ou un dataset externe est facultatif pour ce parcours.

`make setup` crée `.env` à partir de `.env.example` au premier lancement. Adapter les ports hôtes dans `.env` s’ils sont déjà occupés. Par exemple, définir `POSTGRES_PORT=15432` si PostgreSQL est déjà présent sur la machine. Les services écoutent sur `127.0.0.1` côté hôte. Les volumes Docker et `.local/` appartiennent à la machine de chaque membre. `make stop` arrête les conteneurs en conservant les données. Les mots de passe de `.env.example` servent à un environnement de développement personnel.

## Services et commandes

| Service | Port hôte | Démarrage |
| --- | --- | --- |
| React et proxy HTTP | 3000 | `make start` |
| FastAPI | 8000 | `make start` |
| PostgreSQL | 5432 | `make start` |
| ChromaDB | 8001 | `make start-rag` |
| Neo4j | 7474 et 7687 | `make start-rag` |
| llama.cpp CPU | 8081 | `make download-model start-inference` |
| MLflow | 5000 | `make start-llmops` |

Le socle démarre sans profil. `rag`, `inference` et `llmops` permettent d’ajouter les services par tâche. Le profil `tools` héberge les scripts ponctuels appelés par Make. Le traçage Langfuse peut être lancé dans un projet Compose séparé avec sa [distribution officielle](https://langfuse.com/self-hosting/deployment/docker-compose) lorsque l’équipe commence l’intégration des agents. [Documentation des profils Docker Compose](https://docs.docker.com/compose/how-tos/profiles/)

| Commande | Effet |
| --- | --- |
| `make check` | Vérifie PostgreSQL via FastAPI et la route API via le proxy React |
| `make init-db` | Rejoue les fixtures synthétiques dans PostgreSQL, ChromaDB et Neo4j |
| `make init-vector-db` | Crée la collection `demo_smoke`, avec un vecteur fixe de test |
| `make init-graph-db` | Charge les alertes et leur relation avec un poste fictif |
| `make status` / `make logs` | Affiche l’état ou suit les journaux des services |
| `make stop` | Arrête les services du projet |
| `make update` | Reconstruit et redémarre PostgreSQL, FastAPI et React après un `git pull` séparé |
| `make demo` | Lance la démonstration des alertes synthétiques |
| `make test` / `make lint` / `make format` | Teste, vérifie ou formate le code Python avec Pytest et Ruff |

Les commandes de qualité utilisent Python 3.12 et installent les dépendances de développement dans `.local/quality-venv`. Sous Windows, lancer ces commandes depuis WSL2, comme les autres commandes Make.

Pour les processus dans Docker, utiliser les noms de service `postgres`, `chromadb`, `neo4j`, `inference` et `mlflow` avec leurs ports internes. Depuis le poste hôte, utiliser `127.0.0.1` et les ports du tableau. Les traces et métriques du modèle seront produites par les futurs composants. Les données de démonstration servent à vérifier que les services communiquent.

FastAPI et les outils reçoivent les mêmes paramètres de connexion Neo4j. ChromaDB vérifie `/api/v2/heartbeat` avant l’initialisation et llama.cpp vérifie `/health` avant que `make start-inference` se termine. `MODEL_CONTEXT_SIZE` configure le contexte passé à llama.cpp dans `.env`.

## Modèle et données

**Modèle.** Dans `.env`, renseigner `HF_MODEL_REPO`, `HF_MODEL_REVISION` avec le commit complet et `HF_MODEL_FILENAME` avec le fichier GGUF. Ajouter `HF_TOKEN` pour un dépôt privé. Après `make download-model` et `make start-inference`, vérifier `http://127.0.0.1:8081/health`. L’API compatible OpenAI est accessible sous `/v1`. `LLAMA_IMAGE` permet de fixer une image par digest pour reproduire les mesures. Le choix du SLM final reste lié au benchmark Qwen/Phi. [Documentation llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

**Microsoft GUIDE.** Lancer `make env`, récupérer l’archive sur Kaggle selon les conditions d’accès du dataset, puis la placer dans `.local/data/guide.zip`. Pour une archive autorisée accessible en HTTPS, renseigner `GUIDE_URL` et `GUIDE_SHA256` puis lancer `make download-data`. Un hash renseigné permet aussi de vérifier l’archive déposée manuellement. Le nettoyage et la construction des splits par incident relèvent de la phase données. [Microsoft GUIDE sur Kaggle](https://www.kaggle.com/datasets/Microsoft/microsoft-security-incident-prediction)

Le téléchargement du modèle génère `.local/models/model-manifest.json` avec le dépôt, le commit, le nom du GGUF, son SHA-256 et sa taille. Comparer ces valeurs entre les postes avant un benchmark. Pour les expériences avec GUIDE, fixer également un `GUIDE_SHA256` commun.

## Points d’entrée de l’équipe

- Le [guide Vector RAG](docs/vector-rag.md) présente le corpus défensif, l’index ChromaDB et l’évaluation de la recherche.
- Le [guide Hybrid RAG](docs/hybrid-rag.md) décrit la fusion des deux recherches et l’agent RAG.
- Le [suivi MLflow](docs/report/20-mlflow.md) réunit les résultats des expériences dans une seule page.
- Le [guide QLoRA](docs/qlora-guide.md) décrit le contrôle de GUIDE et le lancement de l’entraînement sur Kaggle.

- `frontend/src/` contient l’interface de départ.
- Le [guide des interfaces communes](docs/shared-interfaces.md) décrit les contrats d’alerte, de recherche et d’analyse, l’inférence simulée et l’état partagé. Placer les modules utilisés par FastAPI sous `backend/app/` dans `rag/`, `agents/`, `inference/`, `security/` et `llmops/`. Le Dockerfile inclut déjà cette arborescence. Les scripts et résultats d’expérience versionnés et les notebooks d’entraînement se développent à la racine dans `models/`, `experiments/` et `notebooks/`. Toute évolution consommée par l’interface passe avec une mise à jour du contrat et des consommateurs.
- `datasets/demo/` et `scripts/` contiennent les fixtures et l’automatisation locale.
- `.github/` contient la CI et les modèles GitHub. Le [guide de collaboration](docs/collaboration.md) détaille la publication, les invitations, les branches et les premières tâches.

Le cahier des charges fixe une remise au **1er janvier 2027**. Le rapport final devra documenter les expériences comparatives et accompagner la démonstration de cinq minutes maximum.
