# Agent Threat Intelligence : utilisation

Résultats et limites : [rapport A5](report/08-threat-intelligence.md). Commandes à lancer depuis la racine du dépôt, sous Linux ou WSL.

## Démonstration

```bash
# Sans aucun service
python backend/demo_threat_intel.py T1595 CVE-2021-44228 T9999

# Avec une alerte GUIDE, Neo4j démarré et chargé
python backend/demo_threat_intel.py --alert-id 1016-155011:756513
```

### Première installation de Neo4j sous WSL

À faire une seule fois, avec `graph_evidence.csv` et `manifest.json` dans `datasets/processed/guide_v1/`. Créer `.env` **avant** le premier démarrage : il fixe le nom du projet Docker.

```bash
cp -n .env.example .env && sed -i 's/\r$//' .env
docker compose --profile rag up -d --wait neo4j
docker compose --profile rag exec -T neo4j sh -c 'cypher-shell -d neo4j -u neo4j -p "${NEO4J_AUTH#*/}" --fail-fast' < scripts/graph_constraints.cypher
python scripts/import_graph.py --apply
python scripts/import_graph.py --catalog guide --apply
```

Si le port 7474 est déjà pris, un ancien conteneur tourne encore. `docker ps` donne son nom, par exemple `dl_project-neo4j-1`. L'arrêter avec `docker compose -p dl_project --profile rag down`.

## Appel dans le code

```python
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.threat_intelligence.workflow import build_threat_intelligence
from app.threat_intel import ThreatCatalog

agent = ThreatIntelligenceAgent(ThreatCatalog.load())
workflow = build_threat_intelligence(agent)
result = await workflow.ainvoke({"alert": alert, "threat_indicators": ["T1595"]})
```

- Charger `ThreatCatalog` une seule fois au démarrage.
- Pour enchaîner les deux agents : `build_threat_intelligence(agent, graph_agent=...)`.
- Pour une alerte GUIDE, remplir `threat_indicators` avec `await alert_techniques(driver, alert.id)` (`app/threat_intel/guide.py`).
- Pour l'agent Investigation, lire `threat_evidence` et garder les `source_id` : `ti:attack:T1595` ou `kev:CVE-2021-44228`.

## Tests et évaluation

```bash
python -m pytest -q backend/tests/test_threat_intel_catalog.py backend/tests/test_threat_intelligence_agent.py
PYTHONPATH=backend:. python -m scripts.evaluate_threat_intel
```

La seconde commande demande `graph_evidence.csv` et écrit `experiments/results/threat_intel_a5.json`.

## Mettre à jour les sources

```bash
PYTHONPATH=backend:. python -m scripts.build_threat_intel
```

Le script vérifie l'empreinte des fichiers officiels, puis crée `attack.json`, `kev.json` et `manifest.json` dans `backend/app/threat_intel/data/`. Ne pas modifier ces fichiers à la main : le chargement serait refusé. Pour une nouvelle version, changer les versions et les empreintes dans les scripts, puis faire relire la différence en pull request.
