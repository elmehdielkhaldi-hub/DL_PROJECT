# Y1 — Schéma Neo4j du graphe de connaissances

**Branche** `feature/ha-graph-schema` · **Version** `guide_v1` · **Statut** proposé pour relecture par Amine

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

**À relire avec Amine avant Y2** — confirmer les clés des alertes, la couverture de `AccountSid` et `DeviceId` après nettoyage, ainsi que la disponibilité du CSV et du manifeste pour la même version.
