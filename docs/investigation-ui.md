# Y8.5 à Y8.8 — Examiner une alerte GUIDE

Pour activer le sélecteur et préparer ChromaDB, suivre le [guide des quatre modes de recherche](investigation-search.md).

1. Démarrer Neo4j et FastAPI selon le [guide de l’API](investigation-api.md).
   Depuis le dossier `frontend`, lancer `npm run dev`. Ollama est facultatif pour la lecture des faits.
2. Ouvrir [le graphe de démonstration](http://127.0.0.1:5173/#graphe/14-21517:670874),
   sélectionner un nœud Alerte et cliquer sur **Ouvrir l’investigation**.
   Le sélecteur en haut de la page permet de changer d’alerte.
3. Vérifier l’identifiant et l’organisation. Pour `14-21517:670874` sur la base locale
   GUIDE train, on obtient quatre événements en UTC, dont trois alertes corrélées,
   et six faits. Une entité partagée ne suffit pas à conclure à une compromission.
4. Cliquer sur un numéro entre crochets pour retrouver la preuve. Un identifiant
   d’alerte voisine ouvre son propre dossier. **Voir le graphe** revient au graphe de l’alerte active.
5. Si Ollama est disponible, cliquer sur **Générer une hypothèse**.
   Comparer chaque affirmation avec ses preuves. A8 vérifie notamment les références,
   mais la conclusion reste à valider par un analyste. En cas de refus, de délai dépassé
   ou de panne du modèle, continuer à consulter les faits.

## Y8.6 — Lancer le workflow commun

1. Pour la démo locale, utiliser FastAPI avec un seul processus. Vérifier que
   `datasets/processed/guide_v1` contient le manifeste et le fichier privé
   `train.jsonl`. Si nécessaire, depuis la racine avec un compte Hugging Face
   autorisé, lancer la commande suivante.

   ```powershell
   .\.venv\Scripts\hf.exe download project1deeplearning/cybersoc-guide-triage train.jsonl --repo-type dataset --local-dir datasets/processed/guide_v1
   ```

2. Ouvrir [Investigation](http://127.0.0.1:5173/#investigation/14-21517:670874)
   et choisir **Lancer les six agents**. Les étapes affichées pendant le calcul
   concernent le dernier résultat reçu. Les appels locaux de Triage et
   Investigation disposent chacun de 300 secondes.
3. Vérifier les six statuts. Triage compare le résumé structuré de l’incident à
   la règle du détecteur et à l’avis de Qwen. Knowledge Graph et Threat Intelligence
   réunissent les faits. Par défaut, RAG interroge Neo4j en mode graph, sans index Chroma.
   Ses cinq premiers résultats peuvent déjà figurer dans les preuves du graphe.
   Investigation établit une hypothèse. Response propose un plan à relire.
4. Comparer les citations avec les faits. Examiner les éventuels échecs et
   désaccords avant toute décision. L’API confie uniquement la proposition à
   Response. La section Validation humaine enregistre la décision sans exécution.
5. **Relancer les six agents** crée une nouvelle analyse et peut générer de
   nouvelles propositions. Le journal local est dans `.local/audit/y8_soc.jsonl`.
   Les demandes en attente sont en mémoire jusqu’à l’arrêt du serveur.

Sur deux essais locaux de la même alerte, les six agents ont terminé et le RAG
a remonté cinq preuves. Le premier essai a produit un désaccord et une proposition.
Le second a produit un accord sur BenignPositive et aucune proposition. Cette
variation illustre pourquoi le résultat doit être relu. Deux essais sur train
ne mesurent pas les performances du système.

## Y8.8 — Valider une proposition et consulter le journal

1. Pour une nouvelle installation, initialiser la clé depuis la racine du dépôt.
   Cette commande conserve une clé existante. Utiliser un seul processus Uvicorn
   sur 127.0.0.1, avec le même compte Windows que pour la création de la clé.

   ```powershell
   $env:PYTHONPATH = "backend;."
   .\.venv\Scripts\python.exe -m app.security.review
   ```

2. Ouvrir Investigation puis **Validation humaine**. Le bouton **Actualiser**
   relit le journal pour cette alerte sans relancer Qwen.
3. Si nécessaire, lancer les six agents. Une priorité basse peut ne produire
   aucune demande. Pour chaque demande, comparer sa référence, sa cible et son
   horodatage avec le plan et les preuves. Les autres analyses de la même
   alerte peuvent aussi avoir des demandes ouvertes.
4. Choisir **Approuver** ou **Rejeter**. Pour retrouver la clé sur ce poste,
   ouvrir localement `%LOCALAPPDATA%\CyberSOC\review.key` et la saisir dans
   le champ masqué. Ne pas la partager. Vérifier la cible puis confirmer ou annuler.
5. Contrôler le nouvel événement dans le journal. Les décisions sont définitives
   par identifiant de demande. En cas de coupure, actualiser avant toute nouvelle
   tentative. Une approbation ne déclenche ni outil réel ni simulation.

Le navigateur lit `GET /api/guide/alerts/{alert_id}/audit`. Le serveur vérifie
la chaîne complète de `.local/audit/y8_soc.jsonl` avant de filtrer les événements.
Le navigateur ne reçoit ni sorties brutes ni clés. Le serveur traite
`POST /api/guide/alerts/{alert_id}/actions/{request_id}/decision` avec la clé
Bearer et le seul champ JSON `decision` valant `approve` ou `reject`.
Une clé incorrecte renvoie 403, une demande clôturée ou expirée 409 et un
journal incohérent 503. Une erreur de lecture bloque la validation.

Cette démonstration locale utilise une clé partagée et un alias serveur
`SOC_ANALYST` (par défaut `analyste-local`). Elle ne fournit pas une
authentification individuelle. La lecture du journal local reste sans connexion.
Après redémarrage, les propositions non traitées expirent. Sans empreinte finale
conservée séparément, une troncature en fin de journal avant redémarrage peut
passer inaperçue.

## Consultation simple Y8.5

La route `#investigation/<id>` charge les faits via POST en mode `facts`.
Le clic relance le parcours Y8.4 en mode `qwen`. Les étapes indiquent le dernier
résultat reçu, sans progression en temps réel. Le parcours comprend Knowledge Graph,
Threat Intelligence, Chronologie et Investigation. Il ne déclenche aucune action Response.

Les données restent en mémoire dans le composant React. Changer d’alerte ou
recharger la page efface l’hypothèse et recharge les faits. L’annulation d’une requête
côté navigateur ne garantit pas l’arrêt du calcul côté serveur.

## Vérifications locales

Dans `frontend`, avec Node 24, exécuter
`node --test tests/layout.test.mjs tests/investigation.test.mjs` puis `npm run build`.
Les tests du client simulent les réponses HTTP. Le parcours ci-dessus complète ces tests
avec les services locaux.
