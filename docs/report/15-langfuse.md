# Y7 — Suivi des investigations dans Langfuse

## Objectif et protocole

Le 28 décembre 2026, nous avons vérifié le suivi de la démo LangGraph sous Windows avec Docker Desktop, Langfuse local 4.106.0, Neo4j (GUIDE v1, partition train) et Ollama sur CPU. Le modèle de base était Qwen2.5-3B-Instruct, quantifié en Q4_K_M. Les quatre appels réels répètent la même alerte de démonstration pendant la mise en place progressive des mesures. Ils servent à vérifier l'instrumentation. Ils ne permettent pas de comparer des modèles ou de prédire la latence sur un autre poste.

La [démo](../../backend/demo_investigation.py) exporte un lot OpenTelemetry après le parcours. La durée de la racine exclut cet export. Elle inclut la recherche, la chronologie et l'investigation. La génération est une opération interne de l'agent Investigation.

## Mesures locales

Sur les sept traces et 34 observations du projet, quatre parcours utilisent Qwen, deux simulent la réponse et une trace sert au contrôle initial. Les totaux du tableau de bord excluent les simulations et le contrôle initial. Les heures UTC permettent de retrouver les quatre parcours dans Tracing.

| Début UTC | Durée du parcours | Tokens en entrée | Tokens en sortie | Version liée dans Langfuse |
|---|---:|---:|---:|---|
| 18 h 00 min 57 s | 106,358 s | n.d. | n.d. | non liée |
| 20 h 58 min 48 s | 109,816 s | 1 399 | 122 | non liée |
| 21 h 03 min 57 s | 50,924 s | 1 399 | 199 | v2 |
| 21 h 08 min 39 s | 42,531 s | 1 399 | 199 | v2 |

La moyenne des quatre durées atteint **77,41 s**. Les compteurs disponibles depuis Y7.3 donnent **4 717 tokens sur trois générations** (4 197 en entrée et 520 en sortie). La consommation du premier appel reste inconnue. Le niveau technique DEFAULT des quatre parcours ne mesure ni l'exactitude des faits ni la qualité des citations.

![Tableau Langfuse local avec quatre investigations et trois générations](../images/15-langfuse-dashboard.png)

L’interface arrondit les valeurs affichées. Les calculs utilisent les valeurs de l’API. Sur la même alerte, avec une température de zéro et 1 399 tokens d’entrée, la longueur de sortie varie de 122 à 199 tokens. Ces paramètres ne suffisent donc pas à reproduire la réponse à l’identique. Les traces ne permettent pas d’en établir la cause.

Pour préserver les deux générations historiques sans mode, le tableau sélectionne les générations par nom et type. Le module de traçage réserve désormais leur export au mode `qwen`, même si un client local est branché en simulation. Ce contrôle ne corrige pas rétroactivement les traces et suppose que les autres producteurs respectent la même convention.

## Où passe le temps ?

Seule la dernière exécution réelle porte le champ de mode sur toutes les étapes depuis Y7.5. Les graphiques par agent reposent donc sur un seul parcours.

| Étape | Durée observée |
|---|---:|
| Knowledge Graph | 22 ms |
| Threat Intelligence | 0 ms à la résolution affichée |
| Timeline | 9 ms |
| Investigation | 42,439 s |
| dont appel Qwen | 42,435 s |

L'appel Qwen occupe environ 99,8 % des 42,531 s du parcours. Additionner les deux dernières lignes compterait deux fois la génération. Le client attend la réponse entière, chargement éventuel du modèle compris. On ne peut en déduire ni le délai du premier token ni la vitesse de décodage. Aucune mesure de mémoire ou de coût n'est fournie par cette expérience.

## Versionnement et confidentialité

Le [registre](../../configs/prompts/investigation.json) conserve la v1 historique de Y6 et la v2 marquée production. La v2 retire le titre libre de l'alerte. Le code local choisit la version. Deux générations portent explicitement le lien vers la v2. Ce relevé ne compare pas les performances des deux prompts.

Les champs d'entrée et de sortie étaient nuls sur les 34 observations consultées. Le registre contient des modèles de messages avec une variable, sans le dossier d'investigation. Cette vérification porte sur les champs consultés. Les résultats JSON de la démo et les clés locales restent privés. Une erreur d'export peut laisser une trace manquante. Un refus du filtre A8 interrompt encore le workflow et doit être distingué d'une panne de télémétrie.

## Reproduction

Suivre le [guide local](../langfuse-local.md#validation-finale-y76). Le 28 décembre, les 295 tests automatisés, les trois tests Neo4j et les trois [contrôles Langfuse](../../backend/tests/langfuse_live.py) ont réussi. Les dix requêtes du tableau ont renvoyé des résultats. La fenêtre glissante et les exécutions ultérieures font évoluer les valeurs. Pour reproduire les calculs, conserver le même périmètre et séparer les parcours des générations disposant de compteurs.
