## 3. Recherche dans le graphe GUIDE et MITRE ATT&CK

### 3.1. Cas étudié

Nous recherchons le contexte de l’alerte `14-21517:670874` de l’incident `14-21517` dans l’organisation `14`. Les cinq [recherches exploratoires](../graph-search.md) partent de cette alerte dans la partition d’entraînement de GUIDE v1 avec une limite de cinq lignes chacune. En Python, le moteur regroupe les voisins dans une requête et utilise deux requêtes MITRE. La limite finale s’applique à l’ensemble des preuves. Les captures de Neo4j Browser illustrent les chemins, tandis que les requêtes du dépôt renvoient les identifiants complets utilisés dans le tableau.

### 3.2. Quatre alertes liées par sept correspondances

Les recherches par [compte](../images/03-user.png), [IP](../images/03-ip.png) et [machine](../images/03-host.png) retrouvent respectivement quatre, deux et une autres alertes. Les deux alertes liées par IP et celle liée par machine figurent déjà dans les résultats par compte.

| Autre alerte | Compte commun | IP commune | Machine commune |
|---|---|---|---|
| `14-106875:671277` | `14:36` | `14:345` | — |
| `14-56624:672750` | `14:36` | `14:345` | — |
| `14-1799:1158867` | `14:36` | — | `14:53` |
| `14-50633:1151559` | `14:36` | — | — |

Un tiret indique qu’aucun lien de ce type ne ressort de la recherche. Les identifiants sont anonymisés et propres à l’organisation.

![Deux alertes partagent un compte et une IP, avec quatre relations INVOLVES](../images/03-correlation.png)

La figure illustre la première ligne. Chaque alerte pointe vers le même compte et la même IP. Ces deux indices permettent de rapprocher des incidents distincts sans établir à eux seuls une compromission.

### 3.3. Contexte MITRE ATT&CK

L’annotation GUIDE relie l’alerte à la technique **T1595 – Active Scanning**. Le catalogue ATT&CK Enterprise 20.1 rattache cette technique à la tactique **TA0043 – Reconnaissance** et lui associe la [mesure M1056 – Pre-compromise](../images/03-mitigation.png). Le graphe ne renseigne pas sur le déploiement de cette mesure dans l’organisation.

![Chemin de l’alerte vers la technique puis la tactique](../images/03-technique.png)

### 3.4. Classement et sélection des preuves

Pour l’alerte étudiée, les sept correspondances donnent quatre preuves GUIDE après regroupement. Les deux preuves MITRE portent le total à six. À K = 5 sans préférence, le premier résultat de chaque famille obtient 1 point, puis les deuxième et troisième voisins obtiennent respectivement 0,5 et 1/3. Le quatrième voisin, lié uniquement par le compte, reste hors du contexte.

La [règle de classement](../graph-search.md) double le poids d’une correspondance explicite avec la question. Avec « machine », le voisin `14-1799:1158867` passe en tête. Avec « mesures de protection », la première preuve devient `attack:T1595:M1056`.

Les contrôles sur `14-21517:670874` et `0-130:1001559` ont confirmé que les résultats pour K égal à 1, 3 et 5 correspondent au début de la liste obtenue pour K égal à 10. Ces essais vérifient la stabilité de la sélection. L’évaluation de la pertinence par Recall@5 et MRR reste prévue en Y4.

### 3.5. Validation fonctionnelle du Graph RAG

Le contrôle couvre le trajet de l’identifiant GUIDE au contexte JSON destiné au modèle. Le [protocole de validation](../graph-search.md) distingue les tests locaux ordinaires des [tests d’intégration Neo4j](../../backend/tests/neo4j_live.py), exécutés en lecture seule avec GUIDE v1 et ATT&CK Enterprise 20.1.

| Contrôle | Résultat observé |
|---|---|
| Suite générale du dépôt, Python 3.12.16 | 58 tests réussis, dont les contrôles des limites invalides et de la propagation d’une panne simulée |
| Intégration avec Neo4j local | 10 tests réussis, dont huit scénarios de recherche |
| Partition et rattachement | Chacune des 20 159 alertes a un identifiant distinct et un seul incident parent dans `train`. Les identifiants d’incident et d’organisation concordent pour les 6 000 incidents représentés. |
| Entités | Les 48 298 liens `INVOLVES` relient une alerte à un compte, une IP ou une machine de la même organisation. |
| Limite et contexte | Pour les huit scénarios, les listes à K = 1, 3 et 5 correspondent au début du résultat à K = 10. Le contexte conserve l’ordre, les sources et le texte. Une alerte inconnue produit `[]`. |
| Qualité du code | Les contrôles Ruff et le formatage passent. |

#### Vérification indépendante des sources

Après tri des identifiants d’alerte par ordre lexical, nous avons retenu la première alerte puis une alerte tous les 400 rangs. Pour chacune des 51 alertes, une requête Cypher indépendante énumère les sources accessibles sans limite de classement. Nous avons comparé cet ensemble aux identifiants du top 5 sans préférence.

**Les 195 résultats retournés ont tous une source accessible dans le graphe.** Pour chaque alerte, la liste contient exactement cinq sources distinctes ou toutes les sources disponibles si elles sont moins nombreuses. Les huit listes vides correspondent à des alertes pour lesquelles la requête indépendante ne trouve aucune source. Aucun doublon n’apparaît dans une liste.

#### Exemple de contexte et limites

Pour l’alerte de référence, la première preuve sans préférence est la suivante.

```json
{
  "source_id": "guide:alert:14-106875:671277",
  "content": "Les alertes 14-21517:670874 et 14-106875:671277 partagent le compte 14:36 et l’IP anonymisée 14:345."
}
```

Le programme prépare les données d’entrée sans appeler de modèle. Le classement utilise un vocabulaire limité en français et en anglais. La sélection systématique de 51 alertes vérifie le fonctionnement sur cet échantillon et ne permet pas d’estimer la pertinence sur tout GUIDE. En Y4, des sources attendues annotées serviront à mesurer Recall@5 et MRR.
