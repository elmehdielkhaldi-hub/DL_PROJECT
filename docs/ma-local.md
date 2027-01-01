# Triage MA en local

Utiliser Python 3.12 et Docker Compose depuis la racine. Les commandes Bash
fonctionnent sous WSL2. Les poids, les index et GUIDE restent hors de Git.

## Qwen sur CPU

Le serveur charge la base officielle Q4_K_M et applique le LoRA à l'inférence.
Les poids restent séparés. Cette configuration doit être mesurée indépendamment
du benchmark NF4 sur T4. Le classifieur est réservé au triage.

Créer un environnement Python dédié à la conversion. Les téléchargements sont
épinglés et la conversion vérifie les empreintes du benchmark et les valeurs
des 504 tenseurs. Conserver les conditions de licence de Qwen et les droits
d'accès aux artefacts de l'équipe.

```bash
python -m venv .local/convert
source .local/convert/bin/activate
python -m pip install -r scripts/requirements-ma-gguf.txt
mkdir -p .local/models/ma
curl -fL --retry 3 -C - -o .local/models/ma/base.gguf https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/7dabda4d13d513e3e842b20f0d435c732f172cbe/qwen2.5-3b-instruct-q4_k_m.gguf
python scripts/prepare_ma_model.py outputs/qwen-full-20261225-010724-157784
deactivate
```

Remplacer le dernier argument par le dossier de l'adaptateur disponible sur la
machine. Pour le récupérer avec la CLI Hugging Face dans l'environnement du projet,
utiliser la commande suivante puis passer `.local/guide-adapter` au convertisseur.

```bash
hf download project1deeplearning/cybersoc-qwen2.5-3b-guide-qlora adapter_config.json adapter_model.safetensors --revision c22f4de655b6f4be1a2f1bdfaa2f96fda9e80548 --local-dir .local/guide-adapter
```

## Activer les quatre modes

Après [l'import GUIDE dans Neo4j](graph-schema.md), placer aussi le fichier
`train.jsonl` vérifié dans `datasets/processed/guide_v1/`. Il fournit le résumé
nécessaire au classifieur. Préparer les [trois sources officielles](vector-rag.md).
Avec Python 3.12 dans un environnement dédié au projet, depuis la racine :

```bash
python -m pip install -r backend/requirements-vector.txt
export PYTHONPATH=backend
docker compose --profile rag up -d --wait neo4j chromadb
python -m scripts.vector_rag prepare
python -m scripts.vector_rag index --strategy rrf
export SOC_MODEL=local
docker compose -f compose.yaml -f compose.ma.yaml --profile inference --profile rag up -d --build --wait inference neo4j chromadb frontend
docker compose -f compose.yaml -f compose.ma.yaml exec backend python -m scripts.check_ma_triage
```

Dans PowerShell, remplacer les deux exports par `$env:PYTHONPATH='backend'` et
`$env:SOC_MODEL='local'`. Le fichier additionnel monte les index en lecture seule
et configure `SOC_TRIAGE_ONLY=1`. Le classifieur fournit le second avis après la
règle du détecteur. Investigation conserve ses observations factuelles. La page
Investigation indépendante garde son propre parcours. Sans le fichier additionnel,
les paramètres de la pile standard s'appliquent.

Dans [Triage](http://127.0.0.1:3000/#triage), sélectionner la recherche avant
de choisir une alerte. Le réglage porte uniquement sur l'agent RAG. Knowledge
Graph et Threat Intelligence restent actifs dans les quatre modes. Vector combine
BGE et BM25 par RRF. Hybrid combine ce classement et les résultats Neo4j.

L'API `POST /api/triage/runs` accepte `rag_mode` parmi `graph` (défaut),
`no_rag`, `vector` et `hybrid`. Une consultation renvoie l'analyse existante.
Une relance explicite avec `restart=true` annule les propositions en attente et
reste interdite après une décision. `requested_rag` décrit la demande initiale,
`rag_mode` vaut null si la recherche a échoué. `rag_sources` suit le classement
des preuves. `duration_ms` mesure le traitement après acquisition du verrou.

Le contrôle de bout en bout utilise une instance isolée et un journal temporaire.
Il vérifie le verdict réel et la provenance des preuves de l'alerte
`507-58263:599600` dans les quatre modes. Il ne valide aucune action.
