# Vector RAG sur les sources approuvées

Le [manifeste du corpus](../datasets/rag/sources-v1.json) identifie les fichiers approuvés par le projet, leurs versions, leurs URL d’origine et leurs empreintes SHA-256. Les originaux restent séparés dans `datasets/raw/rag/`. Les fichiers préparés restent séparés par source dans `datasets/processed/rag/soc-official-v1/`. Ces deux emplacements sont ignorés par Git.

| Fichier original | Fichier préparé | Contenu indexé |
|---|---|---|
| `enterprise-attack-20.1.json` | `mitre.json` | Techniques actives, tactiques, plateformes et descriptions des détections et atténuations associées. Les fiches conservent leur identifiant ATT&CK et leur URL. |
| `NIST.SP.800-61r3.pdf` | `nist.json` | Texte de réponse aux incidents, extrait page par page. |
| `StopRansomware-Guide 508.pdf` | `cisa.json` | Texte du guide de prévention et de réponse aux rançongiciels, extrait page par page. |

[MITRE ATT&CK Enterprise v20.1](https://github.com/mitre-attack/attack-stix-data/blob/master/index.md) · [NIST SP 800-61 rév. 3](https://csrc.nist.gov/pubs/sp/800/61/r3/final) · [CISA StopRansomware](https://www.cisa.gov/sites/default/files/2025-03/StopRansomware-Guide%20508.pdf)

L’import vérifie l’empreinte des originaux avant de les lire, puis celle des fichiers préparés. En cas d’écart, vérifier l’édition du document et la version des dépendances. Une nouvelle édition ou une modification de l’extraction doit passer par une revue du manifeste. Vérifier les conditions d’utilisation propres à la publication avant de redistribuer des copies des sources. Le corpus reste distinct de GUIDE et des annotations du benchmark.

## Exécution locale

Placer les trois fichiers originaux sous `datasets/raw/rag/` en gardant les noms indiqués dans le tableau. Depuis la racine du dépôt, avec Python 3.12 et un environnement virtuel actif, lancer les commandes suivantes dans Bash ou WSL.

```bash
python -m pip install -r backend/requirements-vector.txt
export PYTHONPATH=backend
python -m scripts.vector_rag prepare
docker compose --profile rag up -d --wait chromadb
python -m scripts.vector_rag index
python -m scripts.vector_rag query --query "How should an incident response team preserve evidence?" --top-k 5
```

Dans PowerShell, utiliser `$env:PYTHONPATH = 'backend'`. Les dépendances de cette tâche incluent FastEmbed pour le modèle retenu et pypdf pour l’extraction. Le premier chargement de l’encodeur CPU nécessite Internet pour télécharger sa révision ONNX épinglée. Les paramètres `--raw`, `--processed` et `--manifest` permettent d’indiquer d’autres chemins. `--url` ou `CHROMA_URL` permettent d’utiliser un autre port ChromaDB, `--threads` configure le nombre de threads CPU et `--cache-dir` définit le cache local du modèle. [BGE Small ONNX](https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/tree/aa8f8b060edb00e03bfdd08813a2949946c8ba55)

## Responsabilités des modules

- `scripts/vector_sources.py` vérifie les sources, appelle le parseur adapté et écrit un fichier préparé par source.
- `scripts/vector_mitre.py` extrait les métadonnées et les références défensives du JSON. `scripts/vector_pdf.py` extrait le texte avec le numéro physique de page.
- `backend/app/rag/vector/corpus.py` découpe le texte en fenêtres de 180 mots avec 30 mots de recouvrement. Pour les PDF, chaque fenêtre reste dans sa page. `embeddings.py` encode les passages et les requêtes avec la même révision de BGE.
- `backend/app/rag/vector/chroma.py` stocke les vecteurs par lots dans une collection nommée d’après le corpus et la configuration. Les identifiants stables permettent de relancer une indexation interrompue. Une collection complète est réutilisée.
- `backend/app/rag/vector/retriever.py` implémente le protocole partagé `Retriever`. La réponse conserve le texte, le score cosinus, la version et la citation avec numéro de page pour un PDF. Les passages restent des données non fiables pour les futurs agents.

## Évaluation

Le premier jeu de questions est dans [vector-rag-cases-v1.json](../datasets/evaluation/vector-rag-cases-v1.json). Il couvre trois questions MITRE, quatre questions NIST et cinq questions CISA, avec des formulations exactes et sémantiques adaptées au travail d’un SOC. Il s’agit d’un jeu de départ à relire par l’équipe. Une question ne doit être conservée que si les documents indiqués dans `relevant` sont réellement les preuves attendues après lecture des sources originales.

Lancer `python -m scripts.vector_rag evaluate --cases datasets/evaluation/vector-rag-cases-v1.json --top-k 5` avec Chroma démarré. Chaque entrée contient `id`, `query` et `relevant` (les identifiants des documents attendus, par exemple `mitre-t1078` ou `nist-p010`). Le script vérifie les identifiants contre le corpus et produit le Recall@k, le MRR@k et le détail par cas.

Comparer les stratégies avec les mêmes questions et le même matériel :

```bash
for strategy in dense bm25 rrf rerank; do
  python -m scripts.vector_rag evaluate \
    --strategy "$strategy" \
    --cases datasets/evaluation/vector-rag-cases-v1.json \
    --top-k 5 --candidates 25 > ".local/evaluation-$strategy.json"
done
```

Le protocole mesure séparément la qualité du retrieval et la qualité de la réponse générée. Pour la recherche, Recall@5 mesure les preuves attendues récupérées, MRR@5 favorise les preuves placées tôt et p95 mesure la latence. Pour une future évaluation avec Qwen, ajoutera également la fidélité au contexte, la pertinence de la réponse et la présence de citations. Les résultats doivent conserver la version du corpus, le modèle d’embedding, la stratégie, les paramètres et le matériel utilisé.

Le contrôle d’intégration vérifie que les trois sources sont récupérables et que les citations PDF conservent leur page. La mesure comparative entre les quatre modes RAG attend un ensemble commun de questions et de preuves annotées.

Le contrôle local avec ChromaDB 1.0.20 a indexé 785 documents en 3 231 passages. Une seconde exécution a réutilisé la collection complète. Pour les trois requêtes ciblées, le premier résultat était respectivement la fiche MITRE T1078, la page physique 11 du PDF NIST et la page physique 4 du PDF CISA. Ces requêtes valident le chemin de recherche et les citations.

Le [pilote sur les 12 questions relues](../experiments/results/vector_rag_pilot_v1.json) conserve, pour chaque stratégie et chaque question, les documents attendus, les passages retrouvés dans l’ordre et la latence. Les références CISA correspondent aux pages physiques du PDF. Les pages 21 et 25 apportent des éléments complémentaires sur la conservation des preuves. Le Recall@5 est la moyenne des rappels par question, le MRR@5 la moyenne des inverses du rang du premier passage pertinent, et le p95 la latence au rang supérieur de 95 % après tri. Les mesures ont été obtenues avec Chroma natif et deux threads CPU sur une seule exécution.

À chaque recherche, les deux moteurs comparent l’identifiant, le titre, le texte, l’URL, l’édition et la page de chaque résultat aux passages reconstruits à partir du corpus approuvé. Une divergence interrompt la recherche, même si l’index conserve le bon nombre de passages. Les classements et scores restent calculés par les moteurs.

## Recherche documentaire dense, lexicale et reclassement

Ces variantes utilisent les mêmes passages et renvoient le contrat `RetrievalResult` en mode `vector`. Le Hybrid RAG du projet désigne la combinaison ultérieure de preuves documentaires avec les relations de Neo4j. Les quatre stratégies ci-dessous permettent au binôme MA de mesurer la contribution de chaque étape documentaire.

| `--strategy` | Calcul du classement | Quand l'utiliser |
|---|---|---|
| `dense` (défaut) | Similarité cosinus dans Chroma avec BGE | Référence pour les questions reformulées |
| `bm25` | Recherche SQLite FTS5 par termes, avec poids 3 pour le titre et 1 pour le passage | Références précises comme `T1078.001`, ou vérification locale sans modèle ni Chroma |
| `rrf` | Recherche dense et BM25 en parallèle, puis somme de `1 / (60 + rang)` pour chaque classement où le passage apparaît | Combiner les résultats sans comparer leurs échelles de score |
| `rerank` | Fusion RRF, puis lecture conjointe de la question et de chaque passage candidat par MiniLM | Vérifier si la précision des premiers résultats justifie le coût CPU |

`lexical.py` construit l’index FTS5 dans une transaction et conserve le texte original pour les citations. Les points et tirets internes aux identifiants sont conservés. `ranking.py` déduplique par identifiant de passage, conserve au plus `--candidates` passages fusionnés (25 par défaut) et retourne les `--top-k` premiers (5 par défaut). Un passage absent des deux listes ne peut pas être récupéré par le reclasseur. Plusieurs passages distincts d’une même page peuvent apparaître. Les scores indiquent le classement propre à la stratégie et ne sont pas des probabilités. `citations.py` conserve le titre, l’URL, l’édition et la page pendant ces étapes.

### Reproduire la recherche

Après la préparation des trois sources et le démarrage de Chroma décrits plus haut, exécuter depuis la racine du dépôt avec le même environnement Python.

```bash
python -m scripts.vector_rag index --strategy rrf
python -m scripts.vector_rag query --strategy rerank --query "T1078.001 default accounts" --candidates 25 --top-k 5
```

L’indexation `rrf` prépare les deux index pour les quatre stratégies. Pour travailler uniquement en lexical, utiliser `index --strategy bm25` puis `query --strategy bm25`. SQLite doit inclure FTS5. Le fichier local se trouve sous `.local/indexes/vector/` (modifiable avec `--lexical-dir`). Son nom dépend du corpus, du découpage et de la version du schéma lexical. Une nouvelle version dispose de son propre fichier.

Le reclasseur anglais utilise FastEmbed déjà présent dans les dépendances et fonctionne sur CPU. Sa première utilisation télécharge les poids publics dans `--cache-dir`. Après mise en cache des deux modèles, `HF_HUB_OFFLINE=1` permet de reproduire une recherche hors ligne. [Révision du cross-encoder](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2/tree/a09144355adeed5f58c8ed011d209bf8ee5a1fec)

### Comparer les variantes sur des questions validées

Depuis Bash ou WSL, renseigner le chemin du fichier annoté par les évaluateurs et conserver les rapports localement.

```bash
cases="chemin/vers/cas-valides.json"
mkdir -p .local/evaluation
for strategy in dense bm25 rrf rerank; do
  python -m scripts.vector_rag evaluate --strategy "$strategy" --cases "$cases" --top-k 5 --candidates 25 --threads 2 > ".local/evaluation/$strategy.json" || break
done
```

Conserver le même corpus, les mêmes questions et le même matériel. Inclure des identifiants exacts, des reformulations et des questions dont la preuve est dans un PDF. Annoter les documents pertinents avant de consulter les réponses. Le Recall@5 mesure la fraction de documents attendus présents dans les cinq passages, le MRR@5 tient compte du rang du premier passage pertinent. Le p95 en millisecondes mesure le temps de recherche de bout en bout après chargement des modèles, en incluant le reclassement lorsqu’il est activé. Documenter le CPU, le nombre de questions et les répétitions avec les résultats. La fidélité des réponses générées par le SLM relève d’une évaluation ultérieure.

Les trois sources approuvées sont publiques et partagent le même périmètre de lecture. L’ajout de sources privées exigera un filtrage des droits dans les deux recherches avant fusion. Les résultats livrés ici sont des passages cités destinés au futur consommateur RAG.

### Principes d’évaluation retenus

Le jeu de test suit les recommandations de conception RAG de Microsoft. Les questions représentent le domaine, les références attendues sont annotées avant l’exécution et les résultats sont conservés avec les paramètres de l’expérience. [Guide Microsoft de conception et d’évaluation RAG](https://learn.microsoft.com/azure/architecture/ai-ml/guide/rag/rag-solution-design-and-evaluation-guide)

BM25 reste le baseline lexical. BEIR montre qu’il constitue une référence robuste et que les reclasseurs peuvent améliorer la qualité au prix d’un coût de calcul supérieur. C’est la raison pour laquelle le projet compare d’abord BM25, la recherche dense et RRF, puis mesure séparément le reclassement. [BEIR](https://arxiv.org/abs/2104.08663)

Pour la recherche, les annotations servent à calculer le rappel du contexte et le rang des preuves. Pour une future évaluation de la génération, il faudra ajouter la fidélité au contexte, la pertinence de la réponse et les citations vérifiables. Ces dimensions sont distinctes de la qualité du retriever. [Ragas — Context Recall](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_recall/) · [Microsoft — évaluateurs RAG](https://learn.microsoft.com/en-us/azure/foundry/concepts/evaluation-evaluators/rag-evaluators)
