# Y4.6 — Proposition de comparaison hybride pour les binômes HA et MA

## Préparer le même jeu de questions

Les 15 cas GUIDE de HA ciblent des sources du graphe. Avant de les réunir aux 15 cas de MA, vérifier quelles questions ont des réponses pertinentes dans les deux corpus. Conserver pour chaque question les identifiants des sources acceptables et leur provenance. Les deux binômes doivent valider les équivalences entre une preuve du graphe et un passage documentaire avant le calcul des scores.

Distinguer les questions où les deux moteurs ont accès à la réponse de celles qui dépendent d’un seul corpus. Pour chaque groupe, comparer les mêmes questions avec la même limite finale K = 5. Documenter la profondeur de recherche de chaque moteur et conserver les classements initiaux. Une erreur de service doit interrompre le calcul.

## Fusion proposée

Utiliser Reciprocal Rank Fusion avec un paramètre initial de 60 à discuter. Pour chaque source canonique, additionner les contributions `1 / (60 + rang)` des listes qui la contiennent. Le premier rang vaut 1. Une source absente contribue zéro. Dans chaque liste, compter uniquement la première apparition d’une même source canonique.

Trier par somme décroissante puis par identifiant canonique croissant. Garder les cinq premières sources et conserver les identifiants et types d’origine pour les citations. Sans correspondance validée, garder les sources distinctes. Si aucun identifiant n’est partagé, la fusion à poids égaux alterne essentiellement les deux listes, avec départage des égalités par identifiant.

## Mesures à fournir

Pour chaque moteur et la fusion, publier Recall@5 et MRR@5 par groupe ainsi que le nombre de cas. Calculer aussi le MRR complet uniquement si la profondeur permet de déterminer le premier rang pertinent ou l’épuisement de la liste. Le cas sans recherche ne fournit pas de classement à évaluer.

Cette proposition ne contient aucun résultat du moteur vectoriel ou de la fusion. Les cas MA, le moteur vectoriel et les correspondances de sources restent à intégrer.
