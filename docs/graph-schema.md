# Y1 — Schéma Neo4j du graphe de connaissances

**Version** `guide_v1` · **Schéma Y1** approuvé par Amine dans la [PR nº 3](https://github.com/elmehdielkhaldi-hub/DL_PROJECT/pull/3)

Le graphe doit permettre de répondre à deux questions. Quelles alertes concernent la même machine dans une organisation ? Quelles mesures sont associées aux techniques signalées par une alerte ?

## 1. Partir des preuves

Le [script d’Amine](../scripts/prepare_guide.py) produit `datasets/processed/guide_v1/graph_evidence.csv` dans `write_outputs`. Une ligne décrit une preuve. Plusieurs lignes peuvent donc décrire la même alerte. Les [fichiers JSONL](dataset.md) servent au triage et contiennent la réponse attendue. Le graphe ne lit que le CSV et son manifeste.

Exemple fictif, limité aux colonnes utiles pour le dessin. Une case vide représente une valeur absente.

| uid | split | OrgId | AlertId | AccountSid | DeviceId | IpAddress | MitreTechniques |
|---|---|---|---|---|---|---|---|
| 7-42 | train | 7 | 101 | 12 | | | T1078;T1110 |
| 7-42 | train | 7 | 101 | | 34 | | T1078;T1110 |
| 7-42 | train | 7 | 102 | | 34 | | |
| 7-42 | train | 7 | 102 | | | 56 | |

## 2. Dessiner un incident

Lire les lignes de haut en bas. La première crée une alerte liée au compte 12 et à deux techniques. La deuxième ajoute la machine 34 à cette même alerte. La troisième relie une autre alerte à la machine existante. La quatrième ajoute le code IP 56 à la seconde alerte.

~~~mermaid
flowchart LR
    I["Incident 7-42"] -->|CONTAINS| A["Alert 101"]
    I -->|CONTAINS| B["Alert 102"]
    A -->|INVOLVES| U["User 7:12"]
    A -->|INVOLVES| H["Host 7:34"]
    B -->|INVOLVES| H
    B -->|INVOLVES| P["IP 7:56"]
    A -->|USES| T["Technique T1078"]
    A -->|USES| S["Technique T1110"]
~~~

Résultat attendu pour ces quatre lignes seules, avant enrichissement externe **8 nœuds et 8 relations**. Le chemin `Alert 101 → Host 7:34 ← Alert 102` montre un point commun. Il ne prouve pas que la machine est compromise.

## 3. Choisir les identifiants

Chaque type possède une propriété texte `id` unique pour ce type. Les codes GUIDE sont anonymisés. Conserver leur représentation entière, sans suffixe décimal. Dans les clés ci-dessous, les deux-points séparent les composantes.

| Nœud | Construction de `id` | Exemple | Propriétés complémentaires |
|---|---|---|---|
| `Incident` | `uid` fourni par Amine, déjà composé de `OrgId` et `IncidentId` | `7-42` | `org_id`, `split` |
| `Alert` | `uid:AlertId` | `7-42:101` | `alert_id`, `first_seen`, `last_seen` |
| `User` | `OrgId:AccountSid` | `7:12` | `org_id`, `account_sid` |
| `Host` | `OrgId:DeviceId` | `7:34` | `org_id`, `device_id` |
| `IP` | `OrgId:IpAddress` | `7:56` | `org_id`, `ip_code` |
| `Technique` | un identifiant par élément de `MitreTechniques` | `T1078` | `name` après enrichissement |

- Réutiliser le même nœud pour chaque paire (type, id). Deux organisations qui partagent le code 34 ont deux machines distinctes, par exemple `7:34` et `8:34`.
- Le CSV ne contient plus `IncidentId`. Utiliser directement `uid`. Rejeter et compter les lignes sans `uid`, `OrgId`, `AlertId` ou `split`, et signaler les incohérences entre `uid`, organisation et partition.
- Pour chaque alerte, prendre le minimum et le maximum des `Timestamp` valides en UTC. Garder les valeurs distinctes de `Category`, `DetectorId` et `AlertTitle` dans des listes. Le titre est un code.
- Ignorer les cellules vides et les codes d’absence du manifeste, notamment `441377` pour le compte, `98799` pour la machine et `360606` pour l’IP. Garder l’alerte même si aucune entité n’est connue. Ne pas remplacer automatiquement un SID absent par un nom de compte ou un DeviceId par un nom de machine. Mesurer la couverture sur le vrai CSV avant de décider d’une autre règle.
- Séparer les techniques sur `;`, retirer les espaces, conserver les sous-techniques et dédupliquer les identifiants par alerte. Une technique signalée reste une indication.

## 4. Ajouter les connaissances externes en Y2

~~~mermaid
flowchart LR
    I[Incident] -->|CONTAINS| A[Alert]
    A -->|INVOLVES| U[User]
    A -->|INVOLVES| H[Host]
    A -->|INVOLVES| P[IP]
    A -->|USES| T[Technique]
    T -->|PART_OF| TA[Tactic]
    M[Mitigation] -->|MITIGATES| T
    MW[Malware] -->|USES| T
    V[CVE] -->|HAS_WEAKNESS| W[CWE]
~~~

| Source | Nœuds et clés | Règle |
|---|---|---|
| GUIDE | Les six types de la section 3 | Un incident contient une ou plusieurs alertes. Chaque alerte appartient à un incident et peut avoir zéro ou plusieurs entités et techniques. |
| MITRE ATT&CK Enterprise | `Technique`, `Tactic`, `Mitigation`, `Malware` identifiés par leur identifiant externe ATT&CK | Réutiliser les techniques GUIDE par identifiant. Ajouter uniquement les associations attestées par la source. |
| CISA KEV et CWE | `CVE` et `CWE` identifiés par leurs codes officiels | Conserver ce sous-graphe séparé tant qu’aucune source ne relie une alerte à une vulnérabilité précise. |

Une relation est unique par nœud de départ, type et nœud d’arrivée. Sur `INVOLVES`, conserver les rôles distincts de `EvidenceRole`. Associer à chaque relation sa source et sa version. Un chemin peut alors fournir un `source_id` stable, par exemple `guide_v1/alert/7-42:101/INVOLVES/Host/7:34`.

## 5. Vérifier le schéma

Pour Y2, créer une contrainte d’unicité sur `id` par type puis importer par lots avec des requêtes paramétrées et `MERGE`. Garder les nœuds de démonstration `DemoAlert` et `DemoAsset` séparés. Exclure `IncidentGrade`, `label`, `ActionGrouped`, `ActionGranular` et `Usage`. Pour le premier index de référence, utiliser uniquement `train`. Réserver les autres partitions à leurs usages respectifs.

Après import de l’exemple, chercher les autres alertes de la même organisation sur la même machine. Fournir `$alert_id` avec la valeur texte `7-42:101`.

~~~cypher
MATCH (i:Incident)-[:CONTAINS]->(a:Alert {id: $alert_id})
MATCH (a)-[:INVOLVES]->(h:Host)<-[:INVOLVES]-(b:Alert)<-[:CONTAINS]-(j:Incident)
WHERE a <> b AND i.org_id = j.org_id AND j.split = 'train'
RETURN DISTINCT h.id AS host, b.id AS other_alert
ORDER BY host, other_alert
~~~

Avec l’exemple seul, la requête doit retourner `7:34` et `7-42:102`. Réimporter les quatre lignes doit conserver les mêmes nombres de nœuds et de relations. Ajouter une alerte de l’organisation 8 sur la machine 34 ne doit pas modifier le résultat.

## 6. Y2 — Contrôler les fichiers avant import

Placer `graph_evidence.csv` et `manifest.json` de la même version dans `datasets/processed/guide_v1/`. Depuis la racine du dépôt, avec Python 3.12, lancer la commande suivante.

~~~sh
python scripts/check_graph_evidence.py
~~~

Le script accepte aussi le chemin du dossier en argument. Il contrôle la version, le SHA-256, les colonnes, les clés, les partitions et le nombre de lignes. Il analyse toutes les partitions sans écrire dans Neo4j. La couverture compte chaque paire `uid:AlertId` une seule fois, même si ses preuves occupent plusieurs lignes.

Dans la PR nº 3, Amine rapporte 108 727 lignes, 7 020 incidents et 22 244 alertes. Les 709 couples `OrgId:AlertId` présents dans plusieurs incidents gardent un nœud par incident. Privilégier les liens par compte (91,6 %) et IP (77,1 %), puis par machine (16,3 %). Conserver les 3,4 % d’alertes sans ces entités.

Comparer `coverage_pct.DeviceName` et `device_name_without_id` (nombre d’alertes avec un nom mais sans identifiant de machine) avant toute décision de repli. Un nom seul ne crée pas de lien dans le schéma actuel.

## 7. Y2 — Préparer Neo4j avant le chargement

Depuis la racine du projet, dans PowerShell, démarrer Neo4j et appliquer les onze contraintes du [script Cypher](../scripts/graph_constraints.cypher). Ces commandes peuvent être relancées.

~~~powershell
docker compose --profile rag up -d --wait neo4j
Get-Content -Raw scripts/graph_constraints.cypher | docker compose --profile rag exec -T neo4j sh -c 'cypher-shell -d neo4j -u neo4j -p "${NEO4J_AUTH#*/}" --fail-fast'
~~~

Dans Neo4j Browser, vérifier les onze lignes avec la requête suivante.

~~~cypher
SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties
WHERE name STARTS WITH 'graph_'
RETURN name, type, labelsOrTypes, properties ORDER BY name;
~~~

Deux nœuds `Host` ne peuvent pas porter le même `id`. Un `Host` et un `User` peuvent partager la valeur `7:34`. Ces contraintes autorisent un identifiant absent, donc le contrôle des clés avant import reste nécessaire. Utiliser `MERGE` pour réutiliser les nœuds et les relations à chaque passage.

## 8. Y2 — Importer MITRE ATT&CK Enterprise 20.1

Cette étape peut précéder GUIDE. Exécuter depuis la racine du dépôt avec Python 3.12, les dépendances du backend et les contraintes de la section 7.

~~~powershell
.venv\Scripts\python.exe scripts/import_graph.py
.venv\Scripts\python.exe scripts/import_graph.py --apply
~~~

La première commande télécharge le [fichier STIX officiel](https://github.com/mitre-attack/attack-stix-data/tree/master/enterprise-attack) dans `.local/data/` si nécessaire et compare son SHA-256 à la valeur enregistrée dans le script. Elle affiche les totaux sans écrire en base. Le script ignore les objets révoqués ou obsolètes et garde les sous-techniques sous le label `Technique`.

La seconde commande utilise le port Bolt local et les paramètres du fichier `.env`. Elle écrit les noms, identifiants et liens vers la source par lots de 500 dans une transaction. Elle ne supprime aucun ancien objet. Le chargement d’une autre version nécessitera une stratégie de mise à jour.

Résultat vérifié pour la version 20.1 sur la base contenant uniquement la démo Y2 avant import. On obtient 706 techniques, 15 tactiques, 44 mesures et 747 logiciels malveillants. Les 881 liens `PART_OF` proviennent des phases des techniques. Les 1 477 liens `MITIGATES` et 10 739 liens `USES` relient les mesures et les logiciels aux techniques. Un deuxième passage doit afficher zéro création.

Pour examiner les quatre tactiques et huit mesures de T1078 dans Neo4j Browser, choisir Graph après cette requête.

~~~cypher
MATCH p = (:Mitigation)-[:MITIGATES]->(:Technique {id:'T1078'})-[:PART_OF]->(:Tactic)
RETURN p;
~~~

Le nœud de démonstration `Y2Technique` garde son identité séparée. L’import GUIDE devra référencer `Technique` par son identifiant externe.

## 9. Y2 — Importer les CVE de CISA KEV et les CWE associées

Depuis la racine du dépôt, après la section 7, lancer la simulation puis l’écriture.

~~~powershell
.venv\Scripts\python.exe scripts/import_graph.py --catalog kev
.venv\Scripts\python.exe scripts/import_graph.py --catalog kev --apply
~~~

La première commande vérifie les empreintes des fichiers conservés dans `.local/data` et télécharge les fichiers absents. Les sources sont le [catalogue CISA KEV du 18 décembre 2026](https://github.com/cisagov/kev-data/tree/b1ef00331a9d0310564b42d15796615e02b73a28) et le [dictionnaire MITRE CWE 5.1](https://cwe.mitre.org/data/xml/cwec_v5.1.xml.zip). Les versions sont fixes pour reproduire les résultats. Il faudra actualiser les sources et leurs empreintes pour une autre version.

La seconde commande utilise les contraintes de la section 7 et des lots de 500 dans une transaction. Chaque entrée KEV devient un nœud `CVE`. Seuls les codes du champ `cwes` donnent des liens `HAS_WEAKNESS`. Le champ `kind` distingue les 200 faiblesses des 8 regroupements. Une référence inconnue interrompt la préparation. Les CVE sans code restent disponibles. Aucun lien vers une alerte GUIDE ou une technique ATT&CK n’est déduit.

Dans Neo4j Browser, compter les nœuds et les liens en incluant les CVE sans correspondance.

~~~cypher
MATCH (v:CVE)
OPTIONAL MATCH (v)-[r:HAS_WEAKNESS]->(w:CWE)
RETURN count(DISTINCT v) AS cve, count(DISTINCT w) AS cwe,
       count(r) AS liens, count(*) - count(r) AS sans_cwe;
~~~

Résultats vérifiés sur cette version : 1 861 CVE, 208 CWE, 1 827 liens et 175 CVE sans code. Un deuxième passage a créé zéro nœud et zéro relation.

~~~cypher
MATCH p = (:CVE {id:'CVE-2021-44228'})-[:HAS_WEAKNESS]->(:CWE)
RETURN p;
~~~

Cet exemple donne trois codes distincts, CWE-20, CWE-400 et CWE-502.

## 10. Y2 — Relier les incidents GUIDE à ATT&CK

Après les sections 7 et 8, récupérer uniquement `graph_evidence.csv` et `manifest.json` de la [révision privée d8fa231](https://huggingface.co/datasets/project1deeplearning/cybersoc-guide-triage/tree/d8fa231cf1f0ac40230582742d737c03956efb91) dans `datasets/processed/guide_v1/`, ignoré par Git. Les fichiers JSONL de classification ne sont pas requis. Depuis la racine du dépôt, exécuter la simulation puis le chargement.

~~~powershell
.venv\Scripts\python.exe scripts/import_graph.py --catalog guide
.venv\Scripts\python.exe scripts/import_graph.py --catalog guide --apply
~~~

Le contrôle vérifie le SHA-256 du CSV contre le manifeste et examine les quatre partitions (108 727 lignes, 7 020 incidents et 22 244 alertes). Sur ce périmètre, DeviceName est renseigné pour 18,25 % des alertes et DeviceId pour 16,31 %. Les 430 alertes avec un nom seul ne justifient pas une fusion de machines sur ce critère. Seul DeviceId établit le lien Host.

Le graphe utilise uniquement les 96 745 lignes de train. Les lots de 500 sont validés séparément. En cas d’interruption, relancer la même commande avec les mêmes fichiers. Le script ne supprime pas les anciennes données lors d’un changement de version.

| Nœuds GUIDE | Nombre |
|---|---:|
| Incident | 6 000 |
| Alert | 20 159 |
| User | 8 435 |
| IP | 10 859 |
| Host | 1 675 |

Les 86 743 relations comprennent 20 159 CONTAINS, 48 298 INVOLVES et 18 286 USES. Parmi les alertes, 9 452 rejoignent au moins une des 172 techniques reconnues. Les 27 autres codes distincts de train restent dans `Alert.technique_ids` sans création de technique dans ATT&CK Enterprise 20.1. Un deuxième import a créé zéro nœud et zéro relation.

Dans Neo4j Browser, afficher les quatre tactiques de T1078 pour une seule alerte GUIDE.

~~~cypher
MATCH (i:Incident {split:'train'})-[:CONTAINS]->(a:Alert)-[:USES]->(t:Technique {id:'T1078'})
WITH i, a, t ORDER BY a.id LIMIT 1
MATCH p=(i)-[:CONTAINS]->(a)-[:USES]->(t)-[:PART_OF]->(:Tactic)
RETURN p;
~~~

Les liens USES proviennent des annotations GUIDE. Ils ne confirment pas une compromission.
