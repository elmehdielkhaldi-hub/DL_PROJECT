# Y8.4 et Y8.6 — Lancer une investigation GUIDE

## 1. Préparer les services

Démarrer [Neo4j et FastAPI](guide-api.md). Vérifier dans [Swagger](http://127.0.0.1:8000/docs)
que la section Investigation est présente. Redémarrer Uvicorn si une ancienne
version du backend tourne encore. Les données attendues sont GUIDE v1 train
et ATT&CK comme en Y6. Le catalogue Threat Intelligence est vérifié au premier
chargement puis conservé en mémoire. Redémarrer le backend après sa mise à jour.

Le mode `facts` fonctionne sans Ollama. Pour `qwen`, lancer FastAPI sur
l'hôte où Ollama écoute en local sur le port 11434. Vérifier avec
`ollama list` la présence de `qwen2.5:3b-instruct-q4_K_M`. Un backend dans
Docker ne joint pas l'Ollama de Windows par son propre 127.0.0.1.

## 2. Interroger l'API

Dans Swagger, choisir **POST /api/guide/alerts/{alert_id}/investigation**,
puis **Try it out**. Utiliser `14-21517:670874`, choisir `facts` et cliquer
sur **Execute**. Refaire l'essai avec `qwen` pour demander une hypothèse.
La requête ne nécessite aucun corps JSON. Équivalent PowerShell :

```powershell
$url = 'http://127.0.0.1:8000/api/guide/alerts/14-21517:670874/investigation'
$facts = Invoke-RestMethod -Method Post -Uri $url
$facts.report.timeline
$facts.report.correlations
$facts.report.facts
$result = Invoke-RestMethod -Method Post -Uri "${url}?mode=qwen" -TimeoutSec 360
$result.hypothesis_status
$result.report.hypotheses
```

## 3. Lire les résultats dans React

Le navigateur peut appeler la même route en relatif via le proxy Vite ou Nginx.
Lancer `facts` pour la consultation et réserver `qwen` à un clic explicite.
Attendre la réponse complète. `completed_steps` est la liste des nœuds
LangGraph terminés, pas un flux temps réel.

- `alert` reprend les métadonnées GUIDE. Le serveur vérifie l'identifiant exact.
- `knowledge_graph` sélectionne jusqu'à cinq preuves. Le graphe visuel Y8.3
  peut contenir davantage de voisins que l'investigation.
- `threat_intelligence` consulte les sources locales. `source_urls` associe
  leurs identifiants à des liens. `unknown_indicators` signale les inconnus.
- `timeline` reconstruit les événements UTC et les entités partagées.
- `investigate` sépare les faits et l'hypothèse. Afficher `report.timeline`,
  `report.correlations`, `report.facts` et `report.hypotheses` séparément.
  Associer chaque citation de l'hypothèse au fait portant le même identifiant.
  Rendre les textes comme texte brut. A8 contrôle le format et les références,
  sans garantir l'interprétation du modèle. Aucune action de réponse n'est lancée.

| hypothesis_status | Interprétation |
|---|---|
| not_requested | Consultation des faits uniquement |
| no_evidence | Aucune preuve, modèle non appelé |
| accepted | Hypothèse passée par A8, à relire |
| refused | Format ou citations refusés par A8 |
| timeout | Délai de génération dépassé (300 s) |
| unavailable | Modèle inaccessible ou réponse technique incomplète |

En cas de refus ou de panne du modèle, le serveur reconstruit le rapport
factuel à partir des étapes terminées, sans nouvelle génération. La réponse
HTTP 200 conserve les faits et renvoie une liste d'hypothèses vide.
Dans les modes `facts` et `qwen`, une erreur avant la fin de la chronologie interrompt la requête.

Codes HTTP à traiter : 404 pour une alerte inconnue, 422 pour un identifiant
ou mode invalide, 429 pour une génération déjà en cours dans ce processus,
503 pour des sources indisponibles ou incohérentes et 504 pour un délai de
lecture dépassé. L'API est prévue pour une démonstration locale, sans
authentification. Langfuse reste facultatif. Définir `INVESTIGATION_LANGFUSE=1`
avant le démarrage avec la [configuration Y7](langfuse-local.md) pour exporter
les traces locales.

## 4. Workflow SOC

Le paramètre facultatif `rag_mode` accepte `graph` (défaut), `vector`,
`hybrid` et `no_rag` uniquement avec `mode=soc`. Voir le
[guide Y8.7](investigation-search.md) pour les index et les résultats classés.

Le mode explicite `soc` lance le workflow de la PR #31. Voir les
[prérequis et le parcours React](investigation-ui.md). Le serveur vérifie
l’empreinte du fichier train au premier chargement et conserve uniquement
les résumés par identifiant en mémoire. Redémarrer après remplacement des fichiers.

```powershell
$url = "http://127.0.0.1:8000/api/guide/alerts/14-21517:670874/investigation"
$result = Invoke-RestMethod -Method Post -Uri "${url}?mode=soc" -TimeoutSec 720
$result.soc.triage
$result.soc.failures
$result.soc.response
```

Les neuf étapes incluent les six agents, la chronologie, la lecture des entités
partagées et la conclusion. Les étapes optionnelles en échec sont signalées dans
`soc.failures`. En cas de refus A8, le workflow tente de conserver les faits et
de poursuivre vers Response. Le détail du triage signale séparément les pannes du modèle.
Les modes simples ne créent aucune proposition. En mode SOC, toute nouvelle requête
peut inscrire de nouvelles propositions dans le journal.

## 5. Reproduire les vérifications

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_investigation_api.py
.\.venv\Scripts\python.exe -m pytest -q backend/tests/guide_api_live.py backend/tests/investigation_live.py
```

Le premier groupe utilise un graphe LangGraph réel et simule les services externes.
Le second nécessite Neo4j et les données préparées de Y6. Son test de refus
injecte une réponse illisible pour vérifier que le rapport factuel est conservé.
L'essai manuel avec Ollama est distinct et n'est pas un benchmark.
