# Workflow des six agents

**Une alerte traverse les six agents en un seul lancement, puis s'arrête avant toute décision humaine.** Si un service tombe, les résultats des autres agents sont gardés et l'échec est écrit.

## Parcours

```mermaid
flowchart LR
    A[Alerte] --> T[Triage] --> K[Knowledge Graph] --> TI[Threat Intelligence] --> R[RAG]
    R --> C[Chronologie] --> I[Investigation] --> E[Entités partagées] --> P[Response] --> F[Conclusion]
    F --> H{Accord humain}
```

| Étape | Lit | Ajoute |
|---|---|---|
| Triage | `incident_summary` | `triage` |
| Knowledge Graph | `alert` | `graph_evidence` |
| Threat Intelligence | techniques et CVE connues | `threat_evidence` |
| RAG | techniques trouvées par les deux agents précédents | `retrieval` |
| Chronologie | alertes liées | `first_seen`, `last_seen`, `shared_links` |
| Investigation | toutes les preuves, plus 2 passages du RAG au maximum | `investigation` |
| Entités partagées | alertes liées | `shared_entities` |
| Response | triage, preuves et entités | `response` |
| Conclusion | tout le reste, sans modèle | `assessment` |

Le RAG passe après le graphe : il cherche ainsi les techniques déjà trouvées, pas seulement le titre. L'état commun est `SocState` ([code](../../backend/app/agents/workflow.py)).

## Essai avec Neo4j et ChromaDB

![Les six agents sur une alerte GUIDE](../images/16-workflow-demo.png)

Essai du 30 décembre 2026 sur l'alerte `507-58263:599600`, avec l'index de 3 231 passages. Les neuf étapes réussissent.

- Le RAG hybride renvoie trois preuves du graphe et deux passages MITRE.
- La fiche `T1059.001` (PowerShell) est bien la technique de l'alerte. **La fiche `T1027.001` (Binary Padding) n'est pas associée à cette alerte dans GUIDE** : un passage proche n'est pas toujours pertinent.
- Trois actions sont proposées, puis approuvées et simulées par la démonstration.

**L'avis du modèle et l'hypothèse sont simulés**, et l'alerte vient de `train`. Cet essai montre que le parcours fonctionne, pas la qualité des réponses ni la durée avec un vrai modèle.

## En cas de panne

| Étape en échec | Ce qui se passe |
|---|---|
| Triage ou Response | Le parcours s'arrête. Sans classe, sans contrôle ou sans journal, aucune action ne doit être proposée |
| Investigation (réponse refusée par A8, délai dépassé ou modèle en panne) | Les faits et la chronologie sont gardés, seule l'hypothèse est perdue |
| Knowledge Graph ou entités partagées | Aucun blocage proposé, un ticket reste possible |
| Autre étape | Les agents suivants continuent avec les preuves disponibles |

Chaque échec est ajouté à `failures` avec l'étape et le type d'erreur, sans son message, qui pourrait citer l'alerte. La conclusion indique alors que l'analyse est incomplète.

## Sécurité

- Le titre de l'alerte sert à la recherche documentaire, mais n'est envoyé à aucun modèle.
- L'agent Response ne reçoit que `gate.propose`. L'approbation se fait hors du workflow.
- Avec Langfuse, les traces contiennent les étapes, les durées et des nombres, jamais les preuves.

## Utiliser

Neo4j doit contenir GUIDE. Pour `vector` et `hybrid`, préparer d'abord l'index avec le [guide Vector RAG](../vector-rag.md) (`index --strategy rrf`).

```bash
# Modèle simulé, RAG hybride
python backend/demo_soc.py --approve "Amine"
# Neo4j seulement
python backend/demo_soc.py --rag graph
# Qwen avec Ollama, et traces Langfuse
python backend/demo_soc.py --mode ollama --langfuse
```

Dans une API, garder un seul `AuditedGate` pour toute l'application :

```python
workflow = build_soc_workflow(
    triage=..., knowledge_graph=..., threat_intelligence=..., rag=...,
    investigation=..., response=ResponseAgent(gate.propose), driver=driver,
)
state = await workflow.ainvoke({"alert": alert, "incident_summary": summary})
state["assessment"], state["response"].pending_actions, state["failures"]
```

## Limites

- Les tests automatiques remplacent Neo4j, ChromaDB et le modèle par des simulations.
- **Aucune mesure de qualité ici.** Voir la comparaison [un ou six agents](23-un-ou-six-agents.md) et celle des [quatre modes de RAG](18-comparaison-rag.md).
- Les 15 cas de l'[agent Investigation](11-investigation.md) ont été mesurés sans passage du RAG. Leurs résultats ne s'appliquent pas à ce parcours.
- Les passages du RAG allongent le prompt. Avec llama.cpp, le contexte par défaut de 2 048 tokens peut être trop court : augmenter `MODEL_CONTEXT_SIZE`.
- Le corpus documentaire est en anglais.
- Dans Langfuse, les générations de ce parcours s'ajoutent aux compteurs de tokens du tableau de bord Investigation.
- Les étapes s'exécutent l'une après l'autre. Rien n'est repris après un arrêt.

## Tester

```bash
python -m pytest -q backend/tests/test_soc_workflow.py
```
