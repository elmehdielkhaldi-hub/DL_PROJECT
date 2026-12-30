# Agent Response

**L'agent prépare des recommandations sourcées et propose des actions, mais ne peut ni les approuver ni les exécuter.** Il reçoit seulement la fonction `propose`. L'exécution reste simulée, après l'accord d'un humain.

Réalisé par HA (Amine), alors qu'il était prévu côté MA.

## Fonctionnement

**Aucun modèle ne choisit une action.** Les règles sont fixes (`response_policy_v1`), donc un texte hostile qui trompe Qwen ne peut pas créer une nouvelle action.

| Situation | Actions proposées |
|---|---|
| Priorité `low` | Aucune |
| Priorité `medium` ou `high` | `open_ticket` |
| Modèle **et** règle du détecteur d'accord sur `TruePositive` | Ticket, plus `disable_account`, `isolate_host` ou `block_ip` |

- Un blocage vise seulement un compte, une machine ou une IP **partagé avec une autre alerte**, et cite cette alerte. Un seul par type : celui qui relie le plus d'alertes, compté sur **toutes** les entités partagées, lues dans Neo4j. Sans cette lecture, aucun blocage n'est proposé.
- Les deux avis sont relus : un statut `agreement` avec un avis absent ou différent ne permet aucun blocage. L'alerte ne peut pas se citer elle-même.
- Le ticket désigne l'incident (`7-42`). Le journal garde l'alerte complète (`7-42:101`).
- Les recommandations viennent des preuves reçues : failles CISA KEV, alertes liées et mesures MITRE ATT&CK. Chacune cite sa source, sauf la raison du triage et le rappel de vérifier les journaux.
- Chaque proposition passe par `AuditedGate` : identifiants contrôlés, journal vérifiable, accord valable une seule fois.

## Exemple avec Neo4j

![Plan de réponse sur une alerte GUIDE, avec Neo4j](../images/14-response-demo.png)

Cinq agents s'enchaînent sur l'alerte `507-58263:599600`, dans le script de démonstration : Triage, Knowledge Graph, Threat Intelligence, Investigation et Response. Le compte `507:702` et la machine `507:107` sont partagés avec deux autres alertes. **L'avis du modèle est simulé**, et l'alerte vient de `train` : cet exemple montre le parcours, pas la qualité du triage.

## Résultats sur `val`

500 incidents, avec les réponses enregistrées de **Qwen de base**. Les liens entre alertes n'existent que pour `train` : nous comptons donc les incidents qui remplissent le critère de triage préalable au blocage. **Le nombre de blocages réellement proposés reste inconnu.**

| Étape | Incidents | Vrais `TruePositive` |
|---|---:|---:|
| Ticket | 334 | 84 |
| Critère de blocage : deux avis d'accord (règle choisie) | 38 | 20 (53 %) |
| Critère de blocage : classe proposée seule (règle écartée) | 131 | 58 (44 %) |

- Sur la validation, exiger les deux avis réduit de 73 à 18 le nombre d'incidents sans attaque réelle qui satisfont le critère de triage préalable au blocage. En contrepartie, seulement 20 des 107 vrais incidents le remplissent.
- **Près de la moitié des incidents qui remplissent ce critère (18 sur 38) ne sont pas de vraies attaques.** L'accord humain est donc indispensable.
- 23 vrais incidents ne reçoivent aucun ticket, car leur priorité est `low`.

## Limites

- Réponses de Qwen de base. Avec le [modèle fine-tuné](17-modele-finetune.md), 80 incidents remplissent le critère de blocage, dont 39 vrais.
- Les règles ont été choisies en regardant `val`. Leur effet sur un vrai SOC n'est pas mesuré.
- Une entité partagée n'est pas forcément l'entité compromise.
- Les demandes sont gardées en mémoire et l'analyste n'est pas authentifié ([rapport sécurité](04-securite.md)).
- Lancer l'agent deux fois sur la même alerte crée deux séries de demandes.

## Utiliser

```bash
# Sans Neo4j : liens des cas de référence
python backend/demo_response.py --offline
python backend/demo_response.py --offline --approve "Amine"
# Désaccord : le blocage disparaît
python backend/demo_response.py --offline --fake-grade BenignPositive
# Avec Neo4j : Triage, Knowledge Graph, Threat Intelligence, Investigation, Response
python backend/demo_response.py --approve "Amine"
```

L'avis du modèle est simulé par défaut. `--mode local` utilise un serveur llama.cpp.

Dans le workflow commun, placer Response après Triage et Investigation. Il lit `triage`, `graph_evidence` et `threat_evidence`, puis écrit `response`. Avec `driver`, le workflow lit d'abord les entités partagées dans Neo4j (`shared_entities`) :

```python
gate = AuditedGate(ActionGate(), AuditLog(path))   # gardé par l'API
agent = ResponseAgent(gate.propose)
plan = (await build_response(agent, driver=driver).ainvoke(state))["response"]
gate.approve(plan.pending_actions[0].request_id, "analyste")   # route humaine uniquement
```

## Reproduire

```bash
PYTHONPATH=backend:. python -m scripts.evaluate_response --val datasets/processed/guide_v1/val.jsonl \
  --pred outputs/qwen/qwen_val.jsonl --out experiments/results/response_policy_val.json
python -m pytest -q backend/tests/test_response_agent.py
```
