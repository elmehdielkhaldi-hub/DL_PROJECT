# Y8.2 — Explorer le graphe GUIDE avec FastAPI

## 1. Choisir la base

Depuis la racine du dépôt dans PowerShell, vérifier avec `docker ps` que la base
contenant GUIDE est active. Sur le poste d'Ayoub, il s'agit de
`cybersoc-neo4j-1`. Si elle est arrêtée et que ses ports sont libres, utiliser
`docker start cybersoc-neo4j-1`. Les deux projets Compose locaux utilisent
les mêmes ports et des volumes différents.

## 2. Démarrer l'API locale

Si Swagger est déjà accessible sur le port 8000 avec les routes GUIDE,
passer à l'étape 3. Sinon, avec l'environnement Python du projet et le
fichier local `.env` au format clé=valeur, exécuter dans PowerShell

```powershell
Get-Content .env | ForEach-Object {
    if ($_ -match '^(NEO4J_PASSWORD|NEO4J_USERNAME|NEO4J_BOLT_PORT)=(.*)$') {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], 'Process')
    }
}
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Le serveur lancé au premier plan s'arrête avec Ctrl+C. La variable
`NEO4J_URI` prend priorité sur le port local si elle est définie. Le service
backend de Compose reçoit déjà les variables nécessaires. Il faut reconstruire
son image pour y intégrer les nouvelles routes.

## 3. Tester dans [Swagger](http://127.0.0.1:8000/docs)

Dans GUIDE, ouvrir une route, cliquer sur **Try it out**, saisir les paramètres
puis cliquer sur **Execute**.

- [Liste filtrée](http://127.0.0.1:8000/api/guide/alerts?prefix=14-21517&limit=5) — utiliser
  `prefix` pour rechercher le début d'un identifiant, `limit` de 1 à 100
  (20 par défaut) et `offset` pour la pagination. La liste se trie par identifiant.
  Aucun résultat donne une liste vide. Conserver le champ `id` complet.
- [Graphe](http://127.0.0.1:8000/api/guide/alerts/0-130:1001559/graph?max_nodes=40) —
  `max_nodes` va de 2 à 50 (40 par défaut), racine comprise. Le champ `root`
  désigne la sélection dans `nodes`. Les champs `source` et `target` de chaque
  lien de `edges` utilisent les identifiants préfixés par type. Respecter le
  sens des liens, notamment Mitigation → Technique. Si `truncated` vaut vrai,
  signaler que la vue est partielle. Les alertes voisines partagent un compte,
  une IP ou une machine avec la sélection. Le graphe privilégie les liens directs.

La route historique `/api/alerts` reste dédiée aux alertes PostgreSQL de démonstration.
Les nouvelles routes lisent GUIDE v1 train. Les corrélations restent dans la même
organisation. Le sélecteur peut parcourir toutes les organisations de la démo locale.
Il n'y a pas de contrôle d'accès par utilisateur. Garder ce service sur localhost.

## 4. Vérifier les cas limites

Une alerte inconnue donne 404, un paramètre invalide 422 et une base indisponible
503. La page doit distinguer ces cas d'une liste vide.

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_guide_api.py
.\.venv\Scripts\python.exe -m pytest -q backend/tests/guide_api_live.py
```

La seconde commande suppose le graphe local GUIDE v1 et ATT&CK de Y2.
