# Y5 — Agent Knowledge Graph

L’agent enrichit une alerte GUIDE avec des relations observées dans Neo4j. Sur les 15 questions de [Y4](06-graph-evaluation.md), il conserve tous les classements et cite au moins une source attendue dans chaque résumé. **Huit références retrouvées ne figurent pas dans les résumés.** Pour poursuivre une investigation, il faut donc consulter la liste des preuves.

## De l’alerte aux preuves

Le [workflow LangGraph](../../backend/app/agents/knowledge_graph/workflow.py) exécute un seul nœud entre le départ et la fin. Celui-ci valide l’alerte, puis appelle une fois `GraphRetriever` avec la question et la limite choisie. Le moteur utilise les requêtes Cypher paramétrées de [Y3](03-graph-rag.md). L’agent ne génère aucune requête.

Par défaut, `graph_evidence` conserve jusqu’à cinq preuves classées. Chaque preuve contient un identifiant de source, un texte et un score. Le champ `graph_summary` reprend le texte des trois premières preuves disponibles avec leur identifiant. LangGraph fusionne ces deux champs avec l’état d’entrée. Une panne interrompt l’exécution. Une recherche sans résultat produit une liste vide et un message sans citation.

Par exemple, pour l’alerte `14-21517:670874`, la source `guide:alert:14-1799:1158867` indique que les deux alertes partagent le compte `14:36` et la machine `14:53`. Cette relation fournit une piste à examiner. Elle ne suffit pas à conclure à une compromission.

## Validation sur Neo4j

Le [test d’intégration](../../backend/tests/knowledge_graph_live.py) rejoue sur la partition d’entraînement de GUIDE les 15 questions du [fichier Y4](../../experiments/results/graph_y4.json). Pour chaque question, il compare les identifiants dans l’ordre, puis vérifie le texte exact et les citations du résumé. Il compte chaque référence attendue une fois par question. Un second test interroge un identifiant absent.

| Famille (3 questions chacune) | Références attendues | Retrouvées dans les 5 premières | Citées dans le résumé |
|---|---:|---:|---:|
| Utilisateur | 7 | 7 | 6 |
| Adresse IP | 7 | 7 | 6 |
| Machine | 7 | 6 | 4 |
| Tactique MITRE | 7 | 6 | 5 |
| Mesure de protection | 9 | 6 | 3 |
| **Total** | **37** | **32** | **24** |

Les classements identiques conservent les métriques de Y4, soit un Recall@5 moyen de 93,33 % et un MRR de 0,90. Le rapport global de 32/37 (86,49 %) donne davantage de poids aux questions ayant plusieurs références. Les résumés citent 24/37 références (64,86 %). Cinq références manquent dès la recherche et huit autres occupent les rangs 4 ou 5.

Le cas `mitigation-03` illustre cette différence. Les mesures attendues occupent les rangs 2, 4, 5, 7, 8 et 10. Le résumé cite uniquement celle du rang 2. L’agent Investigation devra lire `graph_evidence` pour exploiter aussi les rangs 4 et 5 et conserver les identifiants des faits retenus.

## Portée et reproduction

Cette validation vérifie la fidélité du transfert des preuves sur un jeu connu et restreint. Les cas de voisinage comportent au plus quatre voisins attendus. Les résultats ne permettent pas de prévoir la couverture sur des alertes très connectées. Le résumé par défaut est déterministe. Seul un client simulé a testé la sélection facultative par modèle. L’orchestration commune avec les autres agents reste à valider avec Dev_MA.

Le [guide de reproduction](../knowledge-graph-agent.md#4-tester) distingue les tests hors ligne et les deux tests sur Neo4j. La validation locale a utilisé Python 3.12.16 et LangGraph 1.3.6.
