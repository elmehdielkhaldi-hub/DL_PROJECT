# Page de triage et d'approbation

**L'analyste choisit une alerte, lit l'avis des agents et ses preuves, puis approuve ou rejette chaque action proposée.** Rien n'est exécuté sans son accord, et l'exécution est toujours simulée.

![Trois actions proposées : une approuvée, une rejetée, une en attente](../images/21-page-triage.png)

## Parcours

```mermaid
flowchart LR
    A[Choisir une alerte] --> W[Workflow des six agents] --> P[Triage, preuves et actions en attente]
    P --> D{Décision de l'analyste}
    D -->|Approuver| S[Exécution simulée]
    D -->|Rejeter| R[Action fermée]
    S --> J[Journal d'audit]
    R --> J
```

La page appelle le [workflow des six agents](16-workflow-soc.md) sans le modifier. La file contient cinq alertes GUIDE de `train` et un exemple synthétique. Leurs titres sont écrits par l'équipe, car GUIDE n'en fournit pas.

| Route | Rôle |
|---|---|
| `GET /api/triage/queue` | Alertes à trier et type de modèle utilisé |
| `POST /api/triage/runs` | Lance l'analyse, ou renvoie celle qui existe déjà |
| `POST /api/triage/actions/{request_id}` | Enregistre une décision avec le nom de l'analyste |
| `GET /api/triage/audit` | Vérifie le journal, puis montre les lignes d'une alerte |

## Avis du modèle

Le réglage `SOC_MODEL` choisit qui donne l'avis du modèle. La page l'affiche toujours.

| Valeur | Effet |
|---|---|
| `none` (par défaut) | La règle du détecteur décide seule. Seul un ticket peut être proposé |
| `simulated` | Le modèle répond toujours `TruePositive`. **Pour la démonstration seulement** |
| `local` | Le modèle servi par llama.cpp (`make start-inference`) donne son avis et une hypothèse |

Une action de blocage demande toujours deux avis `TruePositive` : celui du modèle et celui de la règle ([agent Response](14-agent-response.md)).

## Sécurité

- Une action reçoit une seule décision. Une deuxième demande est refusée.
- Une décision est écrite dans le journal avant de prendre effet. Si l'écriture échoue, l'action reste en attente et l'analyste peut réessayer.
- Si le journal tombe en panne juste après l'approbation, la page affiche « Approuvée » et propose de terminer l'exécution. L'action n'est jamais simulée deux fois.
- Si une ligne du journal a été modifiée, la page refuse de l'afficher.
- Relancer une analyse annule ses actions en attente. C'est impossible dès qu'une décision existe.
- Les erreurs affichées ne citent ni l'alerte ni la cause technique.

## Essai

Essai du 30 décembre 2026 dans Docker, avec Neo4j et le modèle simulé, sur l'alerte `507-58263:599600` : trois actions proposées, une approuvée, une rejetée, et sept lignes dans le journal vérifié. Avec Neo4j arrêté, la page indique les étapes en échec et ne propose qu'un ticket.

## Utiliser

```bash
make setup
SOC_MODEL=simulated make start-rag start
```

Ouvrir http://127.0.0.1:3000/#triage. Pour les alertes GUIDE, il faut aussi le graphe dans Neo4j ([guide](../graph-schema.md)) et `train.jsonl` dans `datasets/processed/guide_v1`. Sans eux, l'exemple synthétique fonctionne : seules les étapes du graphe échouent.

Pour ajouter une page, compléter `pages` dans `frontend/src/main.tsx`.

## Limites

- **L'analyste n'est pas authentifié** : le nom saisi n'est pas vérifié. La page doit rester en local.
- Les analyses et les actions en attente sont en mémoire. Un redémarrage de l'API les efface, mais le journal reste.
- Le conteneur utilise la recherche Graph. La recherche documentaire demande des dépendances absentes de son image.
- Le mode `local` est couvert par des tests, mais n'a pas été essayé avec un vrai modèle dans cette page.
- Les alertes viennent de `train` : la page montre le parcours, pas la qualité du modèle.

## Tester

```bash
python -m pytest -q backend/tests/test_triage_desk.py
```
