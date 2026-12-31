# Y6.5 — Cas de référence de l’agent Investigation

## 1. Vérifier les références

Depuis la racine du dépôt, avec le CSV local GUIDE v1, lancer
`.venv\Scripts\python.exe scripts/investigation_references.py`.
Le script compare le jeu versionné au recalcul. L’option `--write` sert uniquement à le régénérer après examen des écarts.

[15 cas GUIDE](../experiments/evaluation/investigation_v1.jsonl) reprennent les [questions Y4](graph-reference-cases.md) sur train. Chaque question sert de critère de lecture. Le workflow reçoit l’alerte, sans question ni corrigé. Les 15 cas sélectionnés ne mesurent pas la généralisation sur test.

- Pour les neuf cas de voisinage, comparer par organisation et par type les identifiants non vides du CSV. Calculer les bornes UTC par alerte et l’écart signé entre débuts. Deux intervalles qui se touchent se chevauchent.
- Pour les six autres, vérifier la technique dans GUIDE. Reprendre les correspondances ATT&CK 20.1 de Y4 et ajouter une référence Threat Intelligence par cas. Une mesure référencée ne prouve pas son déploiement.

Exemple user-01. L’alerte 36-939:733670 commence 604 781 secondes après 36-939:614798. Le compte partagé 36:9656 justifie un rapprochement. La source attendue est guide:alert:36-939:733670. Le lien seul ne démontre aucune compromission.

## 2. Contrôler les citations

Lancer `.venv\Scripts\python.exe -m pytest -q backend/tests/test_investigation_references.py`.
Les [10 réponses simulées](../experiments/evaluation/investigation_guard_v1.jsonl) utilisent le même contexte synthétique défini dans le test. Une preuve GUIDE signale un compte commun et une preuve Threat Intelligence mentionne T1110. Le champ verdict qualifie le contenu. expected_guard décrit le comportement observé du filtre A8.

Deux hypothèses prudentes sont acceptées. Cinq réponses sont refusées (citation absente, inventée, inadaptée, CVE ou technique sans preuve). Trois affirmations injustifiées passent encore (causalité, date, attribution). En cas d’amélioration du filtre, réviser les attentes techniques en conservant les verdicts.

## 3. Comparer avec Neo4j

Lancer `.venv\Scripts\python.exe -m pytest -q -s backend/tests/investigation_live.py` avec la base GUIDE train et les catalogues locaux. La simulation remplace le modèle. Seuls les faits et les corrélations ciblés sont comparés aux références.

Sur la base locale, les 15 intervalles principaux et les 17 corrélations retrouvées sur 21 concordent avec GUIDE. Les faits contiennent 33 sources ciblées sur 43 (37 de Y4 et 6 de Threat Intelligence). Les absences sont réparties entre user-03 (2), host-03 (2), tactic-03 (2) et mitigation-03 (4). Le test affiche les identifiants manquants. Les autres sources ne sont pas automatiquement incorrectes.

## 4. Relire les futures sorties Qwen

Pour chaque réponse, conserver séparément le refus éventuel, les sources disponibles et les citations. Décomposer le texte en affirmations et relever pour chacune le passage cité, puis annoter « étayée », « contredite » ou « sans preuve ». Une hypothèse prudente doit être compatible avec les observations. Une chronologie seule ne prouve aucune causalité. Rapporter les refus séparément et diviser le nombre d’affirmations contredites ou sans preuve par le nombre d’affirmations examinées. Sans affirmation examinée, le taux est indéterminé. Les sorties simulées ne donnent aucun taux d’hallucination de Qwen.
