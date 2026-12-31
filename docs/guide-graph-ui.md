# Y8.3 — Graphe des relations

1. Vérifier que les [routes GUIDE](guide-api.md) répondent sur le port 8000.
2. Dans `frontend`, utiliser Node.js 22.22 ou 24 et lancer `npm ci` au premier
   démarrage, puis `npm run dev`. Le proxy Vite envoie les requêtes `/api`
   vers `http://127.0.0.1:8000` par défaut. Définir `VITE_PROXY_TARGET` avant
   le démarrage si le backend local utilise un autre port.
3. Ouvrir [Graphe](http://127.0.0.1:5173/#graphe) ou choisir Graphe dans le menu.
   Les alertes de démonstration restent sur l'onglet Alertes.
4. Cliquer sur l'identifiant, saisir un préfixe GUIDE comme `14-21517` et
   sélectionner un résultat. Entrée ouvre le premier résultat, Échap ferme la liste.
   Le fragment `#graphe/14-21517:670874` permet de retrouver la sélection.
5. Sélectionner un nœud ou une relation dans le panneau pour afficher ses voisins.
   Le panneau donne le sens des liens depuis la sélection. Les alertes périphériques
   affichent le code court. Le panneau affiche l'identifiant complet.
   Utiliser « Explorer cette alerte » pour déplacer la racine et le bouton
   précédent du navigateur pour revenir au graphe initial.
6. Glisser le fond ou un nœud. La molette et les boutons changent le zoom.
   Le bouton de recentrage restaure la disposition initiale.
7. Réduire la limite à 10 sur `0-130:1001559` pour vérifier « Vue partielle ».
   Le nombre de relations décrit uniquement les liens affichés.

Le rendu SVG utilise les nœuds et liens du serveur, sans appeler de modèle.
Le partage d'un compte, d'une IP ou d'une machine indique une corrélation,
sans prouver que les alertes appartiennent au même incident.
Les URL comportent des identifiants GUIDE anonymisés. Garder la démo en local.

## Contrôles

Depuis `frontend`, lancer `node --test tests/layout.test.mjs`, puis `npm run build`.
Tester aussi un préfixe sans résultat et une alerte inconnue. Le tableau
PostgreSQL et le graphe Neo4j dépendent de services distincts.
