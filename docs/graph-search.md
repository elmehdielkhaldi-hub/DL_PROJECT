# Y3.2 — Rechercher des preuves dans Neo4j Browser

## 1. Choisir une alerte

Ouvrir [Neo4j Browser](http://localhost:7474/browser/) sur la base `neo4j` après [l’import Y2](graph-schema.md). Exécuter chaque commande séparément avec Ctrl + Entrée.

```text
:param alert_id => '14-21517:670874'
```

```text
:param top_k => 5
```

Vérifier la sélection en vue Table. `uid` désigne l’incident et `id` identifie une alerte dans cet incident.

```cypher
MATCH (i:Incident {split:'train'})-[:CONTAINS]->(a:Alert {id:$alert_id})
RETURN i.id AS incident, a.id AS alerte, a.org_id AS organisation
```

## 2. Exécuter les cinq recherches

Ouvrir chaque fichier, copier tout son contenu dans Browser et exécuter. Garder les mêmes paramètres. Les résultats ci-dessous proviennent de GUIDE v1 et ATT&CK Enterprise 20.1.

| Recherche | Résultat attendu |
|---|---|
| [Utilisateur](../backend/app/rag/cypher/user.cypher) | 4 autres alertes, dont une via le compte `14:36` |
| [IP](../backend/app/rag/cypher/ip.cypher) | 2 autres alertes, dont une via l’IP anonymisée `14:345` |
| [Machine](../backend/app/rag/cypher/host.cypher) | 1 autre alerte `14-1799:1158867` via la machine `14:53` |
| [Technique et tactique](../backend/app/rag/cypher/technique.cypher) | `T1595` Active Scanning → `TA0043` Reconnaissance |
| [Mesure de protection](../backend/app/rag/cypher/mitigation.cypher) | `M1056` Pre-compromise associée à `T1595` |

Pour les trois premières recherches, on part de l’alerte, on suit `INVOLVES` vers une entité puis on remonte vers les autres alertes de la même organisation dans `train`. Chaque alerte voisine apparaît une fois par recherche. `shared_count` compte les entités communes du type demandé. `example_id` donne un exemple choisi par ordre lexical. Les alertes ayant le plus d’entités communes arrivent en premier, puis leur identifiant départage les égalités.

Pour MITRE, `USES` mène à la technique. `PART_OF` indique sa tactique et `MITIGATES` part de la mesure vers la technique. Chaque ligne représente une paire distincte, triée par identifiants. Une technique sans tactique reste visible grâce à `OPTIONAL MATCH`. Une mesure référencée ne prouve pas son déploiement.

## 3. Visualiser les liens communs

Passer en vue Graph après cette requête. Les deux alertes appartiennent à des incidents différents et partagent un compte et une IP. Ce rapprochement mérite examen sans suffire à conclure à une compromission.

```cypher
MATCH p = (a:Alert {id:$alert_id})-[:INVOLVES]->(e)<-[:INVOLVES]-(b:Alert {id:'14-106875:671277'})
WHERE (e:User OR e:IP) AND a.org_id = b.org_id AND e.org_id = a.org_id
RETURN p ORDER BY e.id LIMIT $top_k
```

## 4. Vérifier les limites

Exécuter `:param top_k => 1`, puis rejouer la recherche par utilisateur. Une seule ligne doit rester. Rétablir `:param top_k => 5`. Avec `:param alert_id => 'absent'`, chaque recherche renvoie zéro ligne. Reprendre ensuite les paramètres de départ.

La limite porte ici sur chaque requête. Une alerte peut figurer dans plusieurs recherches pour des raisons différentes.

## 5. Exécuter GraphRetriever en Python

Depuis la racine du dépôt, avec Neo4j démarré et le fichier local `.env` utilisé pour Y2, lancer la [démonstration](../backend/demo_graph.py).

```powershell
.venv\Scripts\python.exe backend/demo_graph.py --alert-id 14-21517:670874 --top-k 5
.venv\Scripts\python.exe backend/demo_graph.py --alert-id absent --top-k 5
```

1. La démonstration ouvre le pilote asynchrone local et lui confie la connexion. Seul l’identifiant GUIDE de l’alerte sert à la recherche. Les autres champs de démonstration sont fictifs.
2. [GraphRetriever](../backend/app/rag/graph.py) exécute trois requêtes en lecture seule. [neighbors.cypher](../backend/app/rag/cypher/neighbors.cypher) regroupe les liens User, IP et Host avant de limiter les alertes. Les trois recherches individuelles de la section 2 restent utiles pour examiner chaque type séparément.
3. Les deux recherches MITRE conservent les paires distinctes technique-tactique et technique-mesure. Une panne remonte à l’appelant.
4. Le classement de la section 7 conserve au plus `top_k` preuves. Le premier exemple en donne cinq et le second renvoie une liste vide.

Pour lancer uniquement les [tests unitaires](../backend/tests/test_graph_retriever.py) sans Neo4j, exécuter `.venv\Scripts\python.exe -m pytest backend/tests/test_graph_retriever.py -q`.

## 6. Préparer les preuves pour le modèle (Y3.4)

1. Depuis la racine du dépôt, comparer la sortie complète et les données destinées au modèle.

   ```powershell
   .venv\Scripts\python.exe backend/demo_graph.py --top-k 3
   .venv\Scripts\python.exe backend/demo_graph.py --top-k 3 --context
   ```

2. Examiner [graph_evidence.py](../backend/app/rag/graph_evidence.py). Pour une alerte voisine, `shared_entity` décrit le type de lien. Si la requête renvoie plusieurs entités, la phrase donne leur nombre et un exemple. `neighbor_evidence` regroupe les liens dans une phrase qui nomme les deux alertes.
3. Vérifier les références ATT&CK. `attack_evidence` distingue l’annotation de GUIDE, la tactique et la mesure répertoriée. Une tactique absente est omise. Une mesure citée ne prouve pas son déploiement.
4. Appeler `graph_context(result)` sur le résultat de `retrieve`. La chaîne JSON conserve l’ordre, les identifiants de source et les phrases. Par exemple, `guide:alert:14-106875:671277` identifie l’alerte voisine dans GUIDE. L’identifiant reste stable même si la formulation change.
5. Pour une intégration ultérieure, joindre cette chaîne au prompt d’entrée comme données externes. Garder les instructions de confiance dans `system_prompt`. La démo ne contacte aucun modèle. Avec `--alert-id absent --context`, elle affiche `[]`.

## 7. Classer les preuves et vérifier le Top K (Y3.5)

Depuis la racine du dépôt, comparer ces commandes sur la même alerte GUIDE.

```powershell
.venv\Scripts\python.exe backend/demo_graph.py --top-k 5
.venv\Scripts\python.exe backend/demo_graph.py --query "Quelle machine est commune ?" --top-k 1
.venv\Scripts\python.exe backend/demo_graph.py --query "Quelles mesures de protection ?" --top-k 1
.venv\Scripts\python.exe backend/demo_graph.py --query "Quelle tactique ?" --top-k 3 --context
```

1. [Le code de classement](../backend/app/rag/graph_ranking.py) repère des mots entiers français ou anglais. Par exemple, « machine » donne la priorité aux liens Host. Le texte libre ne devient jamais du Cypher. Pour tester la requête des voisins dans Browser, définir aussi `:param preferred => ['host']` ou `:param preferred => []`.
2. Neo4j trie les voisins selon le nombre de types demandés présents, puis le nombre de types partagés, puis le total d’entités communes, par ordre décroissant. L’identifiant croissant départage les égalités. Pour MITRE, les identifiants donnent un ordre reproductible dans chaque famille.
3. Chaque famille fournit au plus K résultats après ce tri. Pour chaque preuve, le score vaut le poids divisé par le rang dans sa famille, à partir de 1. Le poids vaut 2 pour un lien demandé et présent, sinon 1. Sans mot reconnu, les trois familles ont le même poids.
4. Le programme trie les scores décroissants et garde les K premières preuves au total. À égalité, les voisins passent avant les techniques, puis les mesures. Le score figure dans la sortie complète. Avec `--context`, le programme conserve les sources et les textes dans leur ordre de classement.

Sur `14-21517:670874`, « machine » place `guide:alert:14-1799:1158867` en tête et « mesures de protection » place `attack:T1595:M1056` en tête. La priorité ne filtre pas les autres preuves. Le score est une règle de tri locale, sans interprétation probabiliste. La qualité du classement reste à mesurer en Y4.

## 8. Rejouer la validation Y3.6

Depuis PowerShell à la racine de `DL_PROJECT`, utiliser l’environnement virtuel du projet. Les commandes de test désactivent le cache Pytest pour éviter les erreurs de droits sur Windows.

1. Exécuter la suite générale et vérifier la qualité du code.

   ```powershell
   .venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
   .venv\Scripts\ruff.exe check .
   .venv\Scripts\ruff.exe format --check .
   ```

2. Vérifier avec `docker ps` que la base locale chargée en Y2 fonctionne. Les [tests d’intégration](../backend/tests/neo4j_live.py) utilisent le même fichier `.env` que la démonstration. Ils ciblent la version des données du rapport et doivent être lancés explicitement.

   ```powershell
   .venv\Scripts\python.exe -m pytest -q -s -p no:cacheprovider backend/tests/neo4j_live.py
   ```

3. Vérifier le bilan de référence de 10 tests réussis, 51 alertes échantillonnées, 195 résultats vérifiés et 8 listes vides. Si les totaux divergent, comparer la partition et les versions des catalogues avec [Y2](graph-schema.md) avant d’interpréter l’écart.
4. Afficher la première preuve de référence puis tester une recherche sans résultat.

   ```powershell
   .venv\Scripts\python.exe backend/demo_graph.py --top-k 1 --context
   .venv\Scripts\python.exe backend/demo_graph.py --alert-id absent --context
   ```

La première commande doit retourner la source `guide:alert:14-106875:671277` et la seconde une liste vide. Le [rapport Y3](report/03-graph-rag.md) détaille le périmètre et les limites.
