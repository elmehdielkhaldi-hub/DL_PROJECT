# Y7 — Langfuse en local

## Y7.1 — Démarrage

Depuis la racine du dépôt sous Windows, démarrer Docker Desktop puis exécuter dans PowerShell avec Python 3.12 et Docker Compose v2 ou supérieur.

```powershell
.venv\Scripts\python.exe scripts/langfuse_local.py up
.venv\Scripts\python.exe scripts/langfuse_local.py ps
.venv\Scripts\python.exe scripts/langfuse_local.py check
```

Le premier démarrage génère les mots de passe et les clés dans le profil Windows. Les démarrages suivants les réutilisent. Conserver ce fichier privé avec les volumes. Son remplacement ne met pas à jour les comptes déjà créés.

Ouvrir [Langfuse](http://localhost:3100) et se connecter avec le compte local de démonstration `admin@cybersoc.local`. Pour lire uniquement le mot de passe initial sur son propre écran, hors partage d’écran, utiliser la commande suivante.

```powershell
(Get-Content "$env:LOCALAPPDATA\CyberSOC\langfuse.env" | Where-Object { $_ -like 'LF_PASSWORD=*' }) -replace '^LF_PASSWORD=', ''
```

Ouvrir le projet **CyberSOC Y7**. Le contrôle `check` vérifie les clés en lisant le projet. Il ne crée aucune trace. Pour Y7.2, utiliser OpenTelemetry avec `/api/public/otel/v1/traces` et vérifier les observations via `/api/public/v2/observations`. Ne transmettre aucune donnée réelle pour les essais de configuration.

L’installation [Docker Compose](../infrastructure/langfuse/compose.yaml) est indépendante de Neo4j, du frontend et des agents. Seul le port local 3100 est publié. Les services web et worker utilisent PostgreSQL, ClickHouse, Redis et MinIO. La passerelle IA est omise. La configuration a été testée avec Langfuse 4.106.0. Le fichier Compose fixe les six images par leur empreinte SHA-256 relevée sur les conteneurs de cette installation. Pour une mise à jour, vérifier à nouveau les requêtes et le tableau de bord avant de changer les empreintes. Sur une machine à mémoire limitée, arrêter Langfuse après utilisation.

```powershell
.venv\Scripts\python.exe scripts/langfuse_local.py stop
```

Cette commande conserve les volumes. Pour reprendre, utiliser `up`. En cas d’échec, consulter `ps`, vérifier le port 3100 et les ressources de Docker Desktop. Éviter de partager les journaux non filtrés ou la sortie de Docker Compose avec les variables résolues.

Documentation officielle [installation](https://langfuse.com/self-hosting/deployment/docker-compose) et [initialisation du projet](https://langfuse.com/self-hosting/administration/headless-initialization).

## Y7.2 — Suivre une investigation

Avec Neo4j GUIDE et les catalogues Y6 disponibles, vérifier la connexion, puis lancer une réponse simulée. La recherche et la chronologie restent réelles.

```powershell
.venv\Scripts\python.exe scripts/langfuse_local.py check
.venv\Scripts\python.exe backend/demo_investigation.py --mode fake --trace --langfuse
```

Pour la génération réelle, démarrer Ollama et vérifier que `ollama list` affiche `qwen2.5:3b-instruct-q4_K_M`. Le mode Ollama utilise le port local 11434 et un délai de 300 secondes.

```powershell
.venv\Scripts\python.exe backend/demo_investigation.py --mode qwen --ollama --trace --langfuse
```

Dans [CyberSOC Y7](http://localhost:3100/project/cybersoc-y7), ouvrir Tracing et chercher la trace par son identifiant aléatoire affiché sur la sortie d’erreur. Le traitement peut prendre quelques secondes après la fin du parcours. Le nom de la trace est `CyberSOC Investigation`. Vérifier le mode dans les métadonnées de la racine.

| Observation | Type | Indicateur |
|---|---|---|
| Knowledge Graph | Agent | Nombre de preuves du graphe |
| Threat Intelligence | Agent | Nombres de preuves et d’identifiants inconnus |
| Timeline | Outil | Nombre de voisins avec des liens |
| Investigation | Agent | Durée et état de l’investigation |

`--trace` affiche les étapes dans le terminal. Seul `--langfuse` active l’envoi local. La sortie JSON du terminal contient les données d’investigation et doit rester privée. Le [module de traçage](../backend/app/llmops/langfuse.py) envoie un lot OTLP sans titre, identifiant GUIDE, clés, contenu des preuves, prompts, réponses ou détails d’exception. Les observations utilisent les [types OpenTelemetry de Langfuse](https://langfuse.com/integrations/native/opentelemetry).

Pour une invocation Python directe, entourer un seul appel avec le contexte suivant.

```python
from app.llmops.langfuse import trace_investigation

async with trace_investigation("qwen") as trace_id:
    state = await workflow.ainvoke(initial)
```

Pour un flux, conserver toute la boucle `async for` dans le contexte. Un export échoué produit un avertissement sans nouvelle tentative. La trace peut alors manquer. Les erreurs du workflow restent propagées, y compris un refus A8.

## Y7.3 — Latences et tokens de Qwen

1. Exécuter la commande Y7.2 avec `--mode qwen --ollama --langfuse`. La démo simulée ne sollicite pas le modèle. Seul le mode `qwen` exporte les générations. Cette règle concerne la télémétrie et ne bloque pas un éventuel appel local.
2. Copier l’identifiant affiché après `Langfuse trace ID`. Attendre quelques secondes après la fin du parcours.
3. Dans Tracing, ouvrir **CyberSOC Investigation**, développer **Investigation** et sélectionner **Qwen2.5-3B-Instruct**. La génération est incluse dans le temps de son parent. Additionner ces deux temps compterait deux fois le même appel.
4. Pour lire les observations locales depuis PowerShell avec les clés Y7.1, utiliser la commande suivante.

```powershell
$id = Read-Host "Identifiant de la trace"
.venv\Scripts\python.exe scripts/langfuse_local.py metrics --trace-id $id
```

Le client lit les champs `prompt_tokens` et `completion_tokens` fournis par Ollama. Il vérifie leur somme si `total_tokens` est fourni. Seuls les compteurs numériques validés sont transmis dans [usage_details](https://langfuse.com/integrations/native/opentelemetry). En cas de compteurs absents ou incohérents, le relevé indique `n/a`. Un refus A8 après génération ne supprime pas les tokens déjà consommés.

### Exemple local du 28 décembre 2026

Sur une exécution CPU de Qwen2.5-3B-Instruct Q4_K_M avec le prompt investigation_v2, Langfuse a enregistré 1 399 tokens d’entrée et 122 tokens de sortie, soit 1 521 au total. La chaîne a duré 109,816 s, dont 109,631 s pour Investigation et 109,627 s pour l’appel au modèle. Ces valeurs illustrent une seule exécution.

L’appel comprend la requête locale, le chargement éventuel du modèle, le traitement du contexte et la génération complète. La durée de la chaîne exclut l’envoi final à Langfuse. Le client attend la réponse complète sans streaming. Cette mesure ne permet pas d’isoler le temps du premier token ou la vitesse de décodage.

## Y7.4 — Versionner le prompt Investigation

Dans le projet local CyberSOC Y7, un seul prompt de chat porte le nom `investigation`. Le [registre Git](../configs/prompts/investigation.json) contient la consigne système de chaque version et le paramètre `{{investigation_json}}`. Ce paramètre représente le message JSON préparé par Python. Aucun exemple GUIDE ne figure dans le registre.

| Version | Commit source | Champs de l’alerte | Usage |
|---|---|---|---|
| 1 · investigation_v1 | 718ea0e | id, title | Historique des 15 cas Y6.6 |
| 2 · investigation_v2 | 2925b40 | id | Version active, label production local |

1. Après `up`, exécuter la synchronisation une fois sur chaque nouvelle installation.

```powershell
.venv\Scripts\python.exe scripts/langfuse_local.py prompts
```

2. Ouvrir **Prompts**, sélectionner **investigation** et comparer les versions 1 et 2. La commande vérifie les versions existantes et s’arrête en cas de divergence. Elle ne remplace aucune version.
3. Lancer la démo Qwen de Y7.2. Dans la génération, vérifier le lien vers la version 2. La commande `metrics --trace-id` de Y7.3 affiche également le nom et la version.

Les consignes utilisées par l’agent restent définies dans [prompt.py](../backend/app/agents/investigation/prompt.py). Déplacer un label dans l’interface ne modifie pas l’agent. Ce choix préserve le fonctionnement hors ligne et empêche une réactivation involontaire du titre. Pour une nouvelle version, conserver les entrées historiques, ajouter la nouvelle définition au registre, mettre à jour la version locale, son association dans le module de traçage et les tests, puis synchroniser. Les anciennes traces restent inchangées.

Références Langfuse pour le [versionnement](https://langfuse.com/docs/prompt-management/features/prompt-version-control) et les [attributs de génération OpenTelemetry](https://langfuse.com/integrations/native/opentelemetry).

## Y7.5 — Tableau de bord des agents

1. Depuis la racine du dépôt, exécuter les commandes suivantes après avoir configuré Y7.1 et Y7.4.

```powershell
.venv\Scripts\python.exe scripts/langfuse_local.py check
.venv\Scripts\python.exe -m scripts.langfuse_dashboard
```

2. Ouvrir [Dashboards](http://localhost:3100/project/cybersoc-y7/dashboards), puis **CyberSOC Y7 · Performances des agents**. Choisir les sept derniers jours pour comparer avec les agrégats du terminal. L’API renvoie les latences en millisecondes.
3. Lire les quatre indicateurs du haut. Les parcours Qwen incluent ceux interrompus. Les générations instrumentées et les tokens sont disponibles depuis Y7.3. Les simulations sont exclues.
4. Comparer les durées de recherche et de chronologie, puis celles de l’agent Investigation et du modèle. Le second graphique décompose une durée incluse dans l’autre. Ces deux graphiques utilisent uniquement les observations marquées `mode=qwen` depuis Y7.5. Les données historiques ne sont pas réécrites.
5. Lire l’évolution des latences, les états techniques et les deux séries de tokens. Un niveau DEFAULT ne garantit pas la justesse de la réponse. Une période sans génération ne donne aucune information sur la consommation par requête.
6. Pour actualiser les données, lancer la démo Qwen de Y7.2. Attendre la fin de l’export puis rafraîchir le tableau. Utiliser Tracing pour inspecter une exécution individuelle.

Le [script](../scripts/langfuse_dashboard.py) crée dix widgets et leur disposition sur une grille de douze colonnes. Une nouvelle exécution lit le tableau existant et interroge les métriques sans écraser les modifications manuelles. L’API [Dashboards](https://langfuse.com/docs/metrics/features/custom-dashboards) est expérimentale. La création a été vérifiée sur Langfuse local 4.106.0.

## Validation finale Y7.6

Depuis la racine du dépôt, utiliser le projet local dédié à CyberSOC. Sur une nouvelle installation, suivre Y7.1, synchroniser les prompts de Y7.4, exécuter la démo réelle de Y7.2 puis créer le tableau de Y7.5. Sur une installation déjà alimentée, les contrôles suivants suffisent.

1. Vérifier la connexion et lancer les contrôles en lecture seule. Ils ne démarrent aucune inférence.

```powershell
.venv\Scripts\python.exe scripts/langfuse_local.py check
.venv\Scripts\python.exe -m pytest -q backend/tests/langfuse_live.py
```

Les trois tests vérifient le registre et sa version de production, les dix widgets enregistrés et la dernière trace Qwen parmi les 100 observations récentes. Cette trace doit contenir les six étapes attendues, avec des compteurs cohérents et le lien vers la v2. Le test vérifie aussi que les entrées et sorties restent nulles dans la fenêtre consultée. Une modification manuelle des widgets peut faire échouer la comparaison. Examiner les différences avant de modifier le tableau.

2. Dans Tracing, ouvrir la dernière racine Qwen, puis Investigation et sa génération. Si la trace manque, vérifier la période, le mode et le succès de l'export. Après une nouvelle exécution, attendre quelques secondes. Pour lire les valeurs exactes malgré les arrondis de l'interface, utiliser la commande metrics de Y7.3. Comparer les valeurs avec le tableau sur les sept derniers jours.

```powershell
.venv\Scripts\python.exe -m scripts.langfuse_dashboard
```

3. Vérifier le projet avec Neo4j GUIDE actif. Les fichiers de tests réels sont lancés explicitement pour garder la suite ordinaire indépendante des services locaux.

```powershell
.venv\Scripts\ruff.exe check .
.venv\Scripts\ruff.exe format --check .
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m pytest -q backend/tests/investigation_live.py
```

4. Consigner les durées, le nombre de parcours et le nombre de générations avec compteurs séparément. Consulter le [relevé du 28 décembre](report/15-langfuse.md). Les valeurs historiques ne constituent pas des seuils à atteindre.
