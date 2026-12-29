# Y4.2 — Les 15 questions de référence du Graph RAG

[Jeu JSONL](../experiments/evaluation/guide_graph_v1.jsonl) · [Générateur](../scripts/graph_references.py) · [Protocole](graph-evaluation.md)

Chaque question porte sur l’alerte de sa ligne. Le périmètre est la partition `train` de GUIDE v1, telle qu’indexée en Y2. Pour les voisins, les parenthèses indiquent les identifiants anonymisés communs. Pour les autres cas, la réponse indique la technique GUIDE puis les tactiques ou mesures du catalogue ATT&CK Enterprise 20.1.

## Comptes

| Cas et alerte | Question | Réponse attendue |
|---|---|---|
| user-01 · `36-939:614798` | Quelles autres alertes partagent un compte avec cette alerte ? | 36-939:733670 (36:9656) |
| user-02 · `263-16268:512096` | Retrouve les alertes liées au même utilisateur. | 263-26697:165029 (263:87)<br>263-95174:522015 (263:87) |
| user-03 · `1-481:107458` | Quelles autres alertes ont au moins un compte en commun avec celle-ci ? | 1-481:108426 (1:594)<br>1-481:160323 (1:594)<br>1-481:164025 (1:594)<br>1-481:183402 (1:594) |

## Adresses IP

| Cas et alerte | Question | Réponse attendue |
|---|---|---|
| ip-01 · `1652-66747:1633344` | Quelle autre alerte partage une adresse IP avec cette alerte ? | 1652-66747:1158429 (1652:53601) |
| ip-02 · `11-427174:1000741` | Quelles alertes retrouve-t-on autour des mêmes adresses IP ? | 11-427092:1016729 (11:2210)<br>11-427368:811280 (11:2210) |
| ip-03 · `32-829:472643` | Liste les autres alertes associées à au moins une IP commune. | 32-216878:55100 (32:5029)<br>32-829:200335 (32:102368)<br>32-829:38536 (32:5029)<br>32-829:55773 (32:5029) |

## Machines

| Cas et alerte | Question | Réponse attendue |
|---|---|---|
| host-01 · `834-1907:426803` | Quelle autre alerte concerne la même machine ? | 834-1907:700703 (834:54473) |
| host-02 · `507-58263:599600` | Quelles autres alertes concernent un appareil commun ? | 507-58263:599564 (507:107)<br>507-58263:634006 (507:107) |
| host-03 · `580-14075:1101134` | Retrouve les alertes qui partagent au moins une machine avec cette alerte. | 580-14075:1436454 (580:23870)<br>580-14075:152751 (580:23870)<br>580-14075:19474 (580:23870)<br>580-14075:418377 (580:23870) |

## Tactiques

| Cas et alerte | Question | Réponse attendue |
|---|---|---|
| tactic-01 · `45-30285:60242` | À quelle tactique MITRE est associée la technique de cette alerte ? | T1566 (Phishing) — TA0001 (Initial Access) |
| tactic-02 · `321-12064:216402` | Quels objectifs ATT&CK sont associés à la technique signalée ? | T1497.002 (User Activity Based Checks) — TA0005 (Stealth)<br>TA0007 (Discovery) |
| tactic-03 · `5-278:227170` | Quelles tactiques correspondent à la technique annotée dans GUIDE ? | T1078.004 (Cloud Accounts) — TA0001 (Initial Access)<br>TA0003 (Persistence)<br>TA0004 (Privilege Escalation)<br>TA0005 (Stealth) |

## Mesures de protection

| Cas et alerte | Question | Réponse attendue |
|---|---|---|
| mitigation-01 · `29-162893:1083920` | Quelle mesure MITRE est associée à la technique de cette alerte ? | T1218.011 (Rundll32) — M1050 (Exploit Protection) |
| mitigation-02 · `238-1095:1593244` | Quelles protections ATT&CK répertorie-t-il pour la technique observée ? | T1071 (Application Layer Protocol) — M1031 (Network Intrusion Prevention)<br>M1037 (Filter Network Traffic) |
| mitigation-03 · `1063-75298:669646` | Liste les mesures de protection associées à cette technique dans ATT&CK. | T1539 (Steal Web Session Cookie) — M1017 (User Training)<br>M1021 (Restrict Web-Based Content)<br>M1032 (Multi-factor Authentication)<br>M1047 (Audit)<br>M1051 (Update Software)<br>M1054 (Software Configuration) |

## Comment refaire le contrôle

1. Depuis la racine du dépôt, exécuter `.venv\Scripts\python.exe -m scripts.graph_references`. Le script vérifie les empreintes du CSV et du catalogue, recalcule les références puis compare les 15 lignes au fichier existant. L’option `--write` est réservée à la création initiale d’un fichier absent.
2. Pour les neuf questions GUIDE, rechercher les autres alertes de la même organisation avec au moins une valeur commune non vide de `AccountSid`, `IpAddress` ou `DeviceId`. Chaque alerte voisine produit une seule source `guide:alert:<uid>:<AlertId>`.
3. Pour les six questions MITRE, partir de l’unique technique annotée sur l’alerte. Relever toutes les relations de la famille demandée dans le catalogue. Une source identifie une paire technique-tactique ou technique-mesure.
4. Faire relire les questions et réponses avant le calcul des scores. Seuls `alert_id` et `query` servent à la recherche. Réserver `expected_source_ids` au calcul des métriques et `expected_answer` à la relecture.

La sélection est déterministe. Elle parcourt les identifiants dans l’ordre de leur empreinte SHA-256 préfixée par `Y4-v1:` avant hachage. Elle exclut les organisations 0 et 14 des démonstrations et les 51 alertes de l’échantillon Y3 comme points de départ. Elle retient une organisation différente par question, des techniques distinctes pour les questions MITRE et exclut les cas de voisinage où un même AlertId réapparaît dans plusieurs incidents de la réponse avec l’identifiant de départ.

Les tailles visées sont 1, 2 et 4 sources par famille, sauf les mesures avec 1, 2 et 6. Les 37 sources ont été recoupées par des requêtes Neo4j sans classement ni limite. Aucun score du moteur n’a servi à sélectionner les cas. Les formulations incluent des synonymes pour tester la recherche au-delà des mots-clés exacts.

Le cas `mitigation-03` plafonne à 5/6 au Recall@5. Avec 15 questions de même poids, le plafond moyen vaut (14 + 5/6) / 15, soit **98,89 %**. Garder les six sources dans le dénominateur. Ces cas ciblés évaluent la recherche dans le corpus indexé. Ils ne mesurent ni la généralisation aux incidents de test ni la qualité des réponses générées.
