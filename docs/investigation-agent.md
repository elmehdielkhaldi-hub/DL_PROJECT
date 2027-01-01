# Y6 — Investigation locale

Depuis la racine du dépôt, démarrer le conteneur Neo4j qui contient GUIDE train, puis lancer la [démo](../backend/demo_investigation.py) avec la configuration locale de Y5.

```powershell
.venv\Scripts\python.exe backend/demo_investigation.py --alert-id 14-21517:670874
.venv\Scripts\python.exe -m pytest -q backend/tests/test_investigation.py
```

1. La démo lit la première observation GUIDE et les techniques de l’alerte. Les autres métadonnées de démonstration restent fictives.
2. LangGraph enchaîne Knowledge Graph, Threat Intelligence, la collecte des dates et des liens des voisins cités, puis Investigation. La recherche reste dans la même organisation et sur train.
3. Le [nœud Investigation](../backend/app/agents/investigation/agent.py) reçoit cet état enrichi de `first_seen`, un dictionnaire associant chaque identifiant d’alerte à un horodatage avec fuseau. Il renvoie uniquement le champ `investigation`, une chaîne JSON à lire avec `Investigation.model_validate_json`.
4. `timeline` trie les observations en UTC. Une preuve sans date reste dans `facts` avec ses `evidence_ids`. Les dates indiquent les premières observations de chaque alerte. Elles ne démontrent aucun lien causal.
5. Si des preuves et un client sont disponibles, un seul appel propose une hypothèse. Le délai est de 15 secondes par défaut et de 120 secondes pour la démo CPU en mode Qwen. Le contrôle A8 valide le format et les références avant de conserver le résumé dans `hypotheses`. Toute réponse refusée interrompt le nœud. Aucune action n’est exécutée.

Sur l’exemple, la démo donne quatre événements et six faits. Le client simulé fournit une phrase prédéfinie sur la première alerte voisine. Sans voisin, la démo ne propose aucune hypothèse. La validation des références ne prouve pas le bien-fondé de l’hypothèse.

Le parcours Y6.4 couvre les trois agents Y5, A5 et Y6. L’agent fait aussi partie du [workflow des six agents](report/16-workflow-soc.md). L’[évaluation Y6.6](report/11-investigation.md) a porté sur 15 cas GUIDE train avec Qwen2.5-3B-Instruct et le prompt `investigation_v1`. A8 a accepté 13 réponses et en a refusé deux. Ces mesures précèdent la suppression du titre.

## Y6.2 — Lire les corrélations

La [requête de voisinage](../backend/app/agents/investigation/timeline.py) vérifie les liens directs des seules alertes retenues par Y5. Les deux alertes et chaque entité commune appartiennent à la même organisation. Pour chaque type de lien, elle compte les nœuds distincts et fournit un exemple anonymisé. Le nombre de liens ne mesure pas la probabilité d’une attaque.

Dans `timeline`, `observed_at` et `last_seen` délimitent les observations en UTC. Le tri utilise la première observation puis l’identifiant. Dans `correlations`, chaque voisin conserve sa référence Y5. `start_offset_s` donne le début du voisin moins celui de l’alerte étudiée, en secondes. Le signe seul ne suffit pas à établir un chevauchement.

| Relation | Lecture |
|---|---|
| `before` | La dernière observation du voisin précède le début de l’alerte étudiée. |
| `after` | Le voisin commence après la dernière observation de l’alerte étudiée. |
| `overlap` | Les intervalles ont au moins un instant en commun, bornes comprises. |
| `unknown` | Les dates disponibles ne suffisent pas à conclure. |

Pour afficher les résultats dans PowerShell, puis les vérifier avec le CSV local de GUIDE v1 :

```powershell
$rapport = .venv\Scripts\python.exe backend/demo_investigation.py | ConvertFrom-Json
$rapport.timeline | Format-Table
$rapport.correlations | ConvertTo-Json -Depth 6
.venv\Scripts\python.exe -m pytest -q backend/tests/investigation_live.py
```

Le test compare les bornes et les entités partagées des trois voisins de `14-21517:670874` aux lignes d’entraînement du CSV. Ce parcours est rétrospectif. Il inclut deux alertes postérieures au 6 juin, à exclure pour une évaluation en temps réel à cette date.

## Y6.3 — Préparer Qwen

Le [prompt investigation_v2](../backend/app/agents/investigation/prompt.py) sépare les consignes système des données utilisateur. Le second message contient uniquement la version, l’identifiant de l’alerte, la chronologie, les corrélations et les faits cités. A5 peut extraire les identifiants MITRE et CVE du titre en amont. Le texte libre du titre et les hypothèses précédentes sont exclus du prompt. Les données restent sensibles même après masquage.

```powershell
.venv\Scripts\python.exe backend/demo_investigation.py --mode preview
.venv\Scripts\python.exe backend/demo_investigation.py --mode fake
.venv\Scripts\python.exe -m pytest -q backend/tests/test_investigation_prompt.py
```

Le premier mode affiche les messages sous forme lisible sans inférence. Le second utilise une réponse simulée. Le modèle devra produire un objet Assessment avec summary, severity, evidence_ids et recommendation. Seuls le résumé et les références validés sont conservés comme hypothèse. Les contrôles ne garantissent pas la justesse du raisonnement.

### Essai avec un serveur déjà configuré

La cible est Qwen/Qwen2.5-3B-Instruct sans adaptateur de triage. La référence du benchmark est aa8e72537993ba99e69dfaafa59ed015b17504d1. Pour comparer les essais, consigner aussi la provenance du GGUF, sa quantification, son empreinte et la taille du contexte. Le service Compose attend `.local/models/model.gguf`. Vérifier le modèle réellement chargé sur le serveur avant utilisation, car le nom envoyé par le client ne garantit pas l’identité des poids.

```powershell
.venv\Scripts\python.exe backend/demo_investigation.py --mode qwen --port 8081
```

Le [client local](../backend/app/inference/local_chat.py) contacte uniquement le serveur de la machine via /v1/chat/completions. Température 0 et maximum de 384 tokens générés. Vérifier que le contexte du serveur peut contenir les deux messages et la réponse. Les erreurs et les réponses tronquées interrompent la démo sans basculer sur la simulation.

## Y6.4 — Suivre les trois agents dans LangGraph

Le [workflow](../backend/app/agents/investigation/workflow.py) utilise `InvestigationState`, une extension locale de l’état partagé. La démo lit l’alerte GUIDE de départ avant d’appeler le graphe. Le pilote Neo4j et le client d’inférence restent hors de l’état.

```mermaid
flowchart LR
    START --> knowledge_graph --> threat_intelligence --> timeline --> investigate --> END
```

1. `knowledge_graph` récupère les preuves classées et leur résumé.
2. `threat_intelligence` ajoute les preuves des catalogues locaux, les identifiants inconnus et le résumé. Les identifiants inconnus restent disponibles dans l’état.
3. `timeline` vérifie les voisins cités et ajoute les dates et liens. Sans voisin, il conserve la dernière observation de l’alerte initiale et évite une requête inutile.
4. `investigate` construit le rapport. La clé `investigation` contient le JSON final. Les autres champs restent disponibles dans l’état complet renvoyé par `await workflow.ainvoke(initial)`.

Le parcours est linéaire, sans mémoire entre les appels. Une lecture impossible, un voisin disparu ou une sortie refusée par A8 interrompt le parcours. En l’absence de preuves, le rapport contient l’événement initial et aucune hypothèse.

```powershell
$rapport = .venv\Scripts\python.exe backend/demo_investigation.py --mode fake --trace | ConvertFrom-Json
$rapport.timeline | Format-Table
$rapport.facts | Format-Table -Wrap
$rapport.hypotheses | Format-List
.venv\Scripts\python.exe -m pytest -q backend/tests/test_investigation_workflow.py
.venv\Scripts\python.exe -m pytest -q backend/tests/investigation_live.py
```

Avec `--trace`, LangGraph exécute le parcours une seule fois en flux. Les noms des étapes terminées et des champs modifiés sont envoyés sur la sortie d’erreur pour garder le JSON lisible par PowerShell. Aucun contenu de preuve ne figure dans cette trace. Les deux derniers tests d’intégration nécessitent Neo4j et le CSV GUIDE.
