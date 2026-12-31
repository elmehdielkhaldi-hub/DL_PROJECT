# Y8 — Du graphe GUIDE à la décision humaine

L’analyste part d’une alerte, explore ses relations puis examine les faits, les sources et l’hypothèse du modèle. Le parcours conserve l’identifiant de l’alerte entre les pages React. FastAPI interroge Neo4j et orchestre les agents avec LangGraph. La décision humaine est une étape distincte de l’analyse.

## Parcours vérifié dans le navigateur

1. Ouvrir `#graphe/14-21517:670874` avec la limite de 40 nœuds. Le graphe affiche 12 nœuds et 14 relations, dont 5 relations directes. La technique T1595 est reliée à la tactique TA0043 et à la mesure M1056.
2. Cliquer sur **Ouvrir l’investigation**. Contrôler l’incident 14-21517, l’organisation 14 et les trois alertes corrélées retenues. Le graphe montre quatre alertes voisines. La chronologie se limite aux corrélations retenues et à l’alerte initiale.
3. Choisir **Hybrid RAG** et lancer les six agents. Triage, Knowledge Graph, Threat Intelligence, RAG, Investigation et Response participent au parcours. La chronologie et les preuves permettent de vérifier les affirmations. A8 a accepté la citation de T1595. Ce contrôle ne garantit pas l’exactitude de l’interprétation.
4. Sur l’instance isolée, les deux avis concordent sur BenignPositive. Response ne propose aucune action pour cette analyse. Pour tester la validation indépendamment du verdict, une proposition fictive d’ouverture de ticket avait été ajoutée au journal temporaire pour la même alerte.
5. Rejeter ce ticket avec la clé de test et recharger la page. Le journal conserve la proposition et son rejet avec le même identifiant. Aucune demande ne reste en attente. Aucun ticket externe n’est créé.

![Graphe GUIDE](../images/16-graphe.jpg)

![Investigation hybride avec réponses simulées](../images/16-investigation.jpg)

![Journal de test après rechargement](../images/16-audit.jpg)

## Résultats de validation

| Vérification | Résultat | Portée |
| --- | --- | --- |
| Suite pytest par défaut | 471 réussites | Ensemble du projet, dont API et validation humaine |
| Services locaux | 9 réussites | 2 tests GUIDE, 3 Investigation et 4 modes de recherche |
| Client Node | 12 réussites | Placement des nœuds, appels HTTP simulés, citations et décisions |
| Ruff, TypeScript et Vite | Réussite | Analyse, formatage et compilation |
| Navigateur | Parcours manuel réussi | Une alerte GUIDE, recherche hybride et rejet fictif |

Les tests de recherche utilisent Neo4j et les index locaux. Sans RAG, l’agent RAG renvoie zéro passage. Les trois autres modes en renvoient cinq chacun pour cette alerte. Le mode hybride contient des preuves du graphe et des documents. Au maximum deux passages documentaires sont transmis à Investigation.

Les tests API couvrent séparément l’approbation et le rejet, la clé incorrecte, une autre alerte, la répétition d’une décision, un journal tronqué et la perte des demandes en attente après redémarrage.

## Reproduire les contrôles

Préparer [Neo4j](../guide-api.md), les [index locaux](../investigation-search.md) et les variables de connexion. Depuis la racine du dépôt, utiliser PowerShell avec Node 24 et l’environnement Python du projet.

```powershell
$env:PYTHONPATH = "backend;."
$env:HF_HUB_OFFLINE = "1"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q backend/tests/guide_api_live.py backend/tests/investigation_live.py backend/tests/search_live.py
.\.venv\Scripts\ruff.exe check backend/app backend/tests scripts
.\.venv\Scripts\ruff.exe format --check backend/app backend/tests scripts
Push-Location frontend
node --test tests/*.test.mjs
npm.cmd run build
Pop-Location
```

Pour une démonstration avec Ollama, suivre le [guide de l’interface](../investigation-ui.md). Le plan dépend du verdict. Réserver les essais de décision à des propositions de test dans un environnement isolé.

## Limites

Le test navigateur Y8.9 utilisait des réponses simulées pour les deux appels au modèle, une clé factice et un journal séparé. Il vérifie les échanges entre composants sans mesurer la qualité ou la latence de Qwen. L’approbation a été vérifiée au niveau API. Aucun essai multi-utilisateur ni aucune action opérationnelle n’a été réalisé. La clé locale est partagée et les demandes en mémoire expirent au redémarrage. Le contrôle du journal ne détecte pas à lui seul une suppression de fin de fichier antérieure au redémarrage.
