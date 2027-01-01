# Triage MA en local

## Tableau de bord SOC

Après le démarrage de l’application, ouvrir [le tableau de bord](http://127.0.0.1:3000/#dashboard).
La page lit `GET /api/triage/dashboard` et `GET /api/triage/services` toutes les
30 secondes lorsqu’elle est visible. Les cartes filtrent la file. Le titre d’une
alerte ouvre son triage et les icônes GUIDE donnent accès au graphe et à l’investigation.

Les indicateurs couvrent le dernier rapport par alerte conservé en mémoire par
le serveur Triage. Après un redémarrage, la file reste disponible et les rapports
sont à recréer. La médiane mesure le parcours complet, rapports partiels compris,
par mode demandé. La disponibilité des services mesure la connectivité.
Le journal des actions peut couvrir plusieurs sessions. Les résultats d’évaluation
sont ceux de la révision `23fe85b`. Les exemples PostgreSQL restent consultables à part.

Pour vérifier le parcours, ouvrir une alerte GUIDE, lancer une analyse, puis revenir
au tableau de bord. Le nombre de rapports, les preuves et les actions doivent
correspondre à l’analyse. Une relance remplace le rapport de la même alerte.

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

La section **Synthèse des preuves RAG** présente les résultats dans l'ordre du
classement. Elle sélectionne des extraits du texte source en fonction du titre
de l'alerte. Chaque citation ouvre la preuve complète et, pour un document,
le lien d'origine avec sa page si elle est disponible. Le classifieur QLoRA
reste réservé au verdict. Pour comparer deux modes sur une même alerte,
relancer l'analyse avant de statuer sur les actions proposées.

Depuis le rapport Triage, **Voir le graphe** et **Ouvrir l’investigation**
conservent l’identifiant GUIDE dans l’adresse. Le retour via l’onglet **Triage**
ouvre le rapport et ses actions en attente si le serveur les a encore en
mémoire. Une alerte absente de la file est signalée. Pour une alerte connue
sans rapport, **Lancer l’analyse** déclenche le parcours explicitement.
La consultation seule ne crée ni analyse ni action.

Avec `INVESTIGATION_MA_INFERENCE=1` et `SOC_MODEL=local`, les hypothèses
d’Investigation utilisent le modèle de base via le même serveur llama.cpp.
Chaque requête de génération met le LoRA à zéro pour cette requête uniquement.
La classification conserve l’adaptateur. En dehors de cette configuration,
Investigation garde son accès Ollama local sur le port 11434.

L'API `POST /api/triage/runs` accepte `rag_mode` parmi `graph` (défaut),
`no_rag`, `vector` et `hybrid`. Une consultation renvoie l'analyse existante.
Une relance explicite avec `restart=true` annule les propositions en attente et
reste interdite après une décision. `requested_rag` décrit la demande initiale,
`rag_mode` vaut null si la recherche a échoué. `rag_sources` suit le classement
des preuves. `duration_ms` mesure le traitement après acquisition du verrou.

Le contrôle de bout en bout utilise une instance isolée et un journal temporaire.
Il vérifie le verdict réel et la provenance des preuves de l'alerte
`507-58263:599600` dans les quatre modes. Il ne valide aucune action.

Le 1er janvier 2027, sur cette alerte du jeu d'entraînement, les quatre essais
CPU ont donné le second avis `BenignPositive` sans échec d'étape. La recherche
intervient après la classification. Ces essais vérifient le raccordement des
composants et ne mesurent pas la précision du modèle.

| Mode | Preuves de l'agent RAG | Durée du parcours (ms) |
|---|---|---:|
| No-RAG | 0 | 18 700 |
| Vector | 5 documentaires | 3 619 |
| Graph | 5 du graphe | 2 629 |
| Hybrid | 5 issues des deux sources | 2 637 |

Le premier essai inclut le démarrage à froid. Les durées ne permettent
donc pas de classer les modes par rapidité.

## Pilote de génération avec Qwen Instruct

Effectuer ce contrôle après indexation et **avant de démarrer le service
inference**. Le serveur temporaire utilise le nom réseau `inference`, sans
adaptateur de classification. Il faut une seule instance à cette adresse.
Avec Neo4j et ChromaDB prêts, dans Bash :

```bash
ma() { docker compose -f compose.yaml -f compose.ma.yaml --profile rag --profile inference "$@"; }
ma build backend
mkdir -p outputs
ma run --rm --no-deps -d --use-aliases --name cybersoc-ma-base-pilot inference --model /ma/base.gguf --alias qwen-base --host 0.0.0.0 --port 8080 --ctx-size 2048 --parallel 1 --n-gpu-layers 0 --threads 2
docker inspect -f '{{.State.Health.Status}}' cybersoc-ma-base-pilot
# Wait for "healthy" before running the benchmark.
ma run --rm --no-deps -T -v ./backend/demo_graph.py:/workspace/backend/demo_graph.py:ro -v ./experiments/evaluation:/cases:ro -v ./outputs:/results backend python -m scripts.ma_answer_pilot /cases/rag_comparison_v1.jsonl /results/ma-pilot-v1.jsonl
docker stop cybersoc-ma-base-pilot
```

Le script crée un nouveau fichier et refuse d'écraser une exécution antérieure.
Il prend la première question de chaque groupe et interroge les quatre moteurs
avec la question originale. Pour inclure les 39 questions, ajouter
`--per-group 15`. Les cinq premières preuves sont bornées à 450 caractères
chacune. La température vaut zéro et la limite de génération 96 tokens.
Le temps chronométré couvre l'appel au modèle après recherche.

Pour chaque réponse, confronter les affirmations à la question et au contexte
enregistré, puis vérifier les numéros de citation. Distinguer l'exactitude,
l'appui par les preuves, l'abstention et l'échec technique. Les références du
jeu initial évaluent la recherche et ne constituent pas un corrigé textuel.
Conserver les prompts et réponses brutes en local.

### Résultats du pilote du 1er janvier 2027

Exécution locale sous Docker Desktop avec Qwen2.5-3B-Instruct Q4_K_M sans
adaptateur, llama.cpp sur CPU (2 threads, contexte 2 048), BGE et BM25
fusionnés par RRF, Neo4j GUIDE train. Le tableau donne le jugement manuel sur
le contenu puis le temps de génération en secondes, en suivant l'ordre du
[jeu figé](../experiments/evaluation/rag_comparison_v1.jsonl).

| Question | Sans RAG | Vector | Graph | Hybrid |
|---|---|---|---|---|
| graph-user-01 | Abstention (4,677) | Incorrect (10,789) | Réponse rejetée (19,993) | Correct (31,355) |
| documents-mitre-valid-accounts | Incorrect (8,491) | Correct (44,880) | Correct (20,651) | Correct (20,090) |
| both-mitigation-01 | Incorrect (7,329) | Partiel, 1/3 (32,856) | Partiel, 2/3 (25,445) | Partiel, 2/3 (29,924) |

Le premier passage Hybrid confirme le compte partagé et l'alerte attendue.
Vector a utilisé des codes de techniques à la place des alertes. Sur la deuxième
question, les trois modes avec recherche ont identifié T1078. Pour T1485, les
trois mesures attendues sont M1018, M1032 et M1053. Graph omet M1053 et Hybrid
omet M1032. Aucune des huit réponses acceptées avec recherche ne donne les
numéros de citation demandés. Une réponse Graph a été refusée par le client.

Ce relevé concerne la seule exécution complète, après un premier essai arrêté
sur une réponse incomplète. Une question par groupe, une seule exécution complète
et des caches partagés limitent les conclusions sur la qualité et les temps.
Le triage QLoRA est testé séparément car sa sortie attendue est une classe.
