# Comparaison des quatre modes de RAG

**Sur 39 questions, Hybrid RAG retrouve en moyenne 74,8 % des sources attendues dans les cinq premiers résultats, contre 54,4 % pour Graph RAG et 34,4 % pour Vector RAG.** Il n'est pas le meilleur partout : quand une seule source contient la réponse, le mode spécialisé fait mieux.

## Questions

Le [jeu commun](../../experiments/evaluation/rag_comparison_v1.jsonl) contient trois groupes. Chaque question porte sur une alerte GUIDE de la partition `train`, avec une organisation différente à chaque fois.

| Groupe | Questions | Origine | Sources attendues |
|---|---:|---|---|
| Graphe | 15 | [Questions de HA](../graph-reference-cases.md), sans changement | Alertes liées, tactiques et mesures |
| Documents | 12 | [Questions du pilote Vector RAG](../../datasets/evaluation/vector-rag-cases-v1.json), posées pendant une alerte | Pages MITRE, NIST et CISA |
| Deux sources | 12 | Nouvelles : 6 sur les mesures, 6 sur les tactiques | Liens du graphe et fiche MITRE de la même technique |

Pour le dernier groupe, un [script](../../scripts/rag_comparison_cases.py) choisit les alertes dans un ordre fixé par une empreinte SHA-256. Les réponses viennent du catalogue ATT&CK 20.1. Les questions ont été enregistrées dans Git avant l'enregistrement des scores.

## Résultats

Recall@5 est la part des sources attendues présentes dans les cinq premiers résultats. MRR@5 est plus élevé quand la première bonne source arrive tôt.

| Mode | Mesure | Graphe | Documents | Deux sources | Ensemble |
|---|---|---:|---:|---:|---:|
| Vector | Recall@5 | 0 % | **75,0 %** | 36,7 % | 34,4 % |
| Graph | Recall@5 | **93,3 %** | 0 % | 60,0 % | 54,4 % |
| Hybrid | Recall@5 | 77,8 % | 62,5 % | **83,3 %** | **74,8 %** |
| Vector | MRR@5 | 0 | **0,60** | 1 | 0,49 |
| Graph | MRR@5 | **0,90** | 0 | 1 | 0,65 |
| Hybrid | MRR@5 | 0,87 | 0,29 | 1 | **0,73** |

Sans RAG, la recherche renvoie une liste vide pour les 39 questions. Il n'y a donc pas de classement à noter.

## Ce qu'il faut retenir

- **Hybrid est le seul mode qui réunit les deux sources.** Il trouve au moins une bonne preuve dans chacune pour les 12 questions du troisième groupe. Vector et Graph seuls n'y arrivent jamais.
- **Cette polyvalence a un coût.** Les deux listes n'ont aucun identifiant commun : la fusion alterne leurs résultats et chaque source n'occupe que deux ou trois places. Hybrid perd ainsi 15,6 points sur les questions du graphe et 12,5 points sur les documents.
- **Le graphe passe en premier en cas d'égalité.** Sur les questions documentaires, le premier résultat de Hybrid vient toujours du graphe, ce qui explique son MRR de 0,29.
- **Trois questions documentaires échouent avec Vector et Hybrid** : la définition d'un incident (NIST), la sensibilisation au phishing et les indicateurs de compromission (CISA). Hybrid manque aussi la question sur les fonctions du CSF 2.0 (NIST).

Une piste à tester sur de nouvelles questions : choisir le mode selon la question, ou donner plus de poids à la source la plus adaptée. Rien n'a été réglé sur ces 39 questions.

## Limites

- **Les zéros sont attendus.** Le graphe ne contient pas les pages NIST et CISA, et les documents ne contiennent pas les alertes GUIDE.
- Pour la même raison, un seul mode ne peut pas dépasser 36,7 % (Vector) ou 63,3 % (Graph) sur le groupe « deux sources ». Ce groupe favorise donc Hybrid.
- Le score d'ensemble dépend de la taille des groupes. Lire d'abord les résultats par groupe.
- Les 12 nouvelles questions citent la technique en clair, ce qui facilite la recherche documentaire. Leurs réponses n'ont pas encore été relues par HA.
- Une page est comptée comme trouvée dès qu'un de ses passages apparaît, même si la réponse exacte se trouve dans un autre passage.
- Vector peut afficher plusieurs passages d'une même page, alors que Hybrid garde un passage par page.
- Le corpus est en anglais et les 15 questions du graphe sont en français.
- **La qualité des réponses d'un modèle n'est pas mesurée**, et 39 questions restent un petit échantillon.

## Reproduire

Préparer l'index avec `--strategy rrf` ([guide Vector RAG](../vector-rag.md)) et importer GUIDE dans Neo4j ([guide du graphe](../graph-schema.md)). Depuis la racine, dans PowerShell :

```powershell
$env:PYTHONPATH = 'backend'
python -m scripts.rag_comparison_cases
python -m scripts.compare_rag
```

La première commande vérifie que les questions correspondent aux données. La seconde écrit les [résultats détaillés](../../experiments/results/rag_comparison_v1.json). Deux exécutions ont donné des fichiers identiques. Réglages : cinq résultats, 25 candidats par source et recherche documentaire `rrf`.
