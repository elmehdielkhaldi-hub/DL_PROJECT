# Un seul agent ou six agents

**Avec le même Qwen et les mêmes preuves, un agent seul répond `FalsePositive` aux 15 alertes et ne propose aucune action, alors que 7 sont de vraies attaques.** Les six agents proposent une action pour ces 7 attaques et citent plus de sources utiles. En contrepartie, ils proposent aussi un ticket pour 7 des 8 autres alertes et demandent deux appels au modèle.

## Méthode

Les 15 alertes sont celles de l'[évaluation Investigation](11-investigation.md) (GUIDE `train`, 43 sources attendues). Le modèle est toujours Qwen2.5-3B-Instruct de base, en FP16 et sans hasard.

| Version | Appels au modèle | Ce que le modèle reçoit |
|---|---:|---|
| Agent seul | 1 | L'alerte : son résumé, ses techniques et ses entités |
| Agent informé | 1 | L'alerte et **toutes les preuves** des six agents |
| Six agents | 2 | Le [workflow](16-workflow-soc.md) : un appel pour le triage, un pour l'hypothèse |

L'agent unique doit tout faire dans une réponse : triage, hypothèse et actions. Son [prompt](../../configs/prompts/single_agent_v1.json) reprend les règles de l'agent Investigation et la liste des actions autorisées. La version « informé » sépare deux effets : celui des preuves et celui du partage du travail.

Le workflow réel a collecté les preuves avec Neo4j et ChromaDB (RAG hybride). Qwen a ensuite répondu aux 60 demandes sur Kaggle (Tesla T4). Les réponses ont été rejouées dans le vrai code des agents, avec le contrôle A8 et `ActionGate`.

## Résultats

| Mesure, sur 15 alertes | Agent seul | Agent informé | Six agents |
|---|---:|---:|---:|
| JSON lisible | 15 | 15 | 15 |
| Hypothèses acceptées par A8 | 15 | 12 | 14 |
| Citations inventées | 0 sur 15 | 3 sur 93 | 1 sur 103 |
| Sources attendues citées, sur 43 | 0 | 25 | **31** |
| Vraies attaques avec une action, sur 7 | 0 | 0 | **7** |
| Autres alertes avec une action, sur 8 | **0** | **0** | 7 |
| Actions refusées ou visant une mauvaise cible | aucune action | aucune action | 0 sur 17 |

| Coût par alerte | Agent seul | Agent informé | Six agents |
|---|---:|---:|---:|
| Tokens lus (moyenne) | 740 | 2 125 | 1 877 |
| Tokens générés (moyenne) | 114 | 203 | 266 |
| Temps du modèle (médiane) | 5,4 s | 12,1 s | 13,9 s |
| Temps des outils (médiane) | 0 s | 0,12 s | 0,12 s |

## Ce qu'il faut retenir

- **Les preuves ne suffisent pas.** Avec les mêmes informations que les six agents, l'agent informé donne toujours la même classe et n'ouvre aucun ticket.
- **Partager le travail aide à citer.** 33 des 43 sources attendues sont disponibles. Les six agents en citent 31, l'agent informé 25.
- **Le gain sur les attaques vient de la prudence, pas d'une meilleure précision.** Un ticket est ouvert dès que le modèle et la règle du détecteur ne sont pas d'accord. Le modèle seul répond `TruePositive` pour 5 attaques sur 7, mais aussi pour 6 des 8 autres alertes.
- **Les trois blocages proposés visent de vraies attaques**, et une entité partagée avec une autre alerte. Ce nombre est trop petit pour conclure.
- **Les 15 hypothèses acceptées de l'agent seul sont peu utiles** : il cite seulement l'alerte elle-même. Ses 0 sources attendues étaient prévisibles, car il ne les reçoit pas.

## Limites

- 15 alertes, une seule exécution, un seul prompt pour l'agent unique. Un autre prompt pourrait donner un meilleur résultat.
- **Les alertes viennent de `train`, et la règle du détecteur a été construite sur `train`.** Le triage des six agents est donc avantagé. Sur `val`, l'agent Triage ne classe pas mieux que la règle seule ([rapport 13](13-agent-triage.md)).
- Le contrôle A8 vérifie le format et les citations, pas la justesse de l'hypothèse. Aucune relecture humaine n'a été faite ici.
- Le temps du modèle vient d'un GPU T4, celui des outils d'un PC portable. Ils ne s'additionnent pas exactement.
- Le modèle fine-tuné n'a pas été testé dans cette comparaison.

## Reproduire

Neo4j doit contenir GUIDE, et l'index documentaire doit être prêt ([guide Vector RAG](../vector-rag.md)).

```bash
export PYTHONPATH=backend:.
python -m scripts.compare_agents export
# Déposer outputs/agents/requests.jsonl sur Hugging Face (agents/requests.jsonl), puis lancer sur Kaggle :
# models/benchmark/agents/agents_benchmark.ipynb (GPU T4, secret HF_TOKEN, 9 minutes)
python -m scripts.compare_agents score --answers outputs/agents/answers.jsonl \
  --out experiments/results/agents_v1.json
```

| Fichier | SHA-256 |
|---|---|
| `requests.jsonl` | `d1db3824b27a93b92ed83e77f60ea4015acbcc1bc2cfa323bfa045ec3de58bad` |
| `answers.jsonl` | `9ccb841ddb08c1bb2af16538997b61e2d7ee74809606112c45418d8d01a0884f` |

Résultats par alerte : [`agents_v1.json`](../../experiments/results/agents_v1.json).
