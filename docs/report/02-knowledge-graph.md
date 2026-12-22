## 2. Graphe de connaissances Neo4j

L’objectif est de retrouver, à partir d’un incident GUIDE, les entités communes à plusieurs alertes, les tactiques MITRE ATT&CK associées et les mesures de protection à examiner. Sur les 6 000 incidents d’entraînement, **2 209** ont au moins un chemin vers une mesure de protection.

### 2.1. Périmètre et import

Le fichier `graph_evidence.csv` de GUIDE v1 (révision `d8fa231`) contient 108 727 lignes, 7 020 incidents et 22 244 alertes. Après vérification du SHA-256 avec le manifeste, nous avons chargé uniquement les 96 745 lignes de la partition `train`. Les partitions de validation, de test et de contrôle restent à l’écart du graphe. Les étiquettes de classification sont exclues.

| Source | Nœuds | Relations |
|---|---:|---:|
| GUIDE v1, entraînement | 47 128 | 86 743 |
| MITRE ATT&CK Enterprise 20.1 | 1 512 | 13 097 |
| CISA KEV du 18 décembre 2026 et CWE 5.1 | 2 069 | 1 827 |
| **Total hors démonstration** | **50 709** | **101 667** |

Neo4j Community 5.26.12 tourne sous Docker avec WSL2. Les contraintes d’unicité portent sur la propriété `id` de chaque type de nœud. L’import utilise `MERGE` par lots de 500. Un second passage sur les mêmes fichiers n’a créé aucun nœud ni aucune relation.

Les [sections 7 à 10 du schéma](../graph-schema.md) détaillent la configuration et le chargement des catalogues. Une fois les contraintes et ATT&CK en place, la première commande simule l’import GUIDE et la seconde écrit dans Neo4j.

```powershell
.venv\Scripts\python.exe scripts/import_graph.py --catalog guide
.venv\Scripts\python.exe scripts/import_graph.py --catalog guide --apply
```

### 2.2. Retrouver les alertes liées à un compte

Les 6 000 incidents contiennent 20 159 alertes. Les 48 298 relations `INVOLVES` relient les alertes à 8 435 comptes, 10 859 adresses IP et 1 675 machines. Les identifiants de ces entités incluent l’organisation pour éviter de rapprocher des données de clients différents. Seul `DeviceId` sert à identifier une machine.

Sur les 8 435 comptes, **2 590** apparaissent dans plusieurs alertes et **824** dans plusieurs incidents. Un compte commun constitue une piste d’analyse. Il ne suffit pas à établir une compromission.

![Dix alertes GUIDE reliées à un même compte](../images/02-shared-user.png)

Dans cet exemple, le texte répété `0-130` correspond à l’incident. Cet incident regroupe 2 915 alertes. La clé `Alert.id` combine `uid` et `AlertId` pour distinguer les alertes au sein de chaque incident. Le contrôle sur tout le graphe GUIDE donne 20 159 valeurs distinctes de `Alert.id`. La requête suivante permet de comparer les clés en vue tableau.

```cypher
MATCH (a:Alert {uid:'0-130'})-[:INVOLVES]->(u:User)
RETURN a.uid AS incident, a.id AS alerte, u.id AS compte
ORDER BY compte, alerte LIMIT 15
```

### 2.3. Des alertes aux tactiques et aux mesures de protection

Les annotations GUIDE produisent 18 286 liens `USES`. Parmi les 20 159 alertes, 9 452 (46,89 %) rejoignent au moins une technique ATT&CK. Sur 199 codes distincts, 172 correspondent au catalogue chargé. Les 27 autres restent dans `Alert.technique_ids` pour permettre une vérification ultérieure.

![Chemins des incidents aux tactiques via CONTAINS, USES et PART_OF](../images/02-guide-tactics.png)

Pour identifier les mesures à examiner, on suit le lien `MITIGATES` depuis chaque mesure vers la technique concernée. Le comptage distinct évite de compter plusieurs fois une alerte associée à plusieurs mesures.

```cypher
MATCH (i:Incident)-[:CONTAINS]->(a:Alert)-[:USES]->(t:Technique)
      <-[:MITIGATES]-(m:Mitigation)
RETURN count(DISTINCT i) AS incidents, count(DISTINCT a) AS alertes,
       count(DISTINCT t) AS techniques, count(DISTINCT m) AS mesures
```

Le résultat couvre **2 209 incidents, 9 423 alertes, 142 techniques et 41 mesures**. Ces mesures sont des recommandations du catalogue. Leur présence dans le graphe ne renseigne pas sur leur déploiement chez le client.

![Extrait de 30 chemins entre incidents GUIDE et mesures MITRE](../images/02-guide-mitigations.png)

### 2.4. Vulnérabilités et faiblesses

Les 1 861 vulnérabilités du catalogue KEV sont associées à 208 entrées CWE par 1 827 relations `HAS_WEAKNESS`. Pour 175 vulnérabilités, aucun code CWE n’est renseigné. Ce sous-graphe reste indépendant des incidents GUIDE faute de correspondance vérifiée.
