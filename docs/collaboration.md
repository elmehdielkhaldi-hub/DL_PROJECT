# Collaboration et accès

## Premier partage sur GitHub

1. Le dépôt GitHub de l’équipe est [elmehdielkhaldi-hub/DL_PROJECT](https://github.com/elmehdielkhaldi-hub/DL_PROJECT).
2. Vérifier que `origin` pointe vers ce dépôt avec `git remote -v`. Les membres peuvent utiliser la commande de clonage du README après avoir accepté leur invitation.
3. Dans les paramètres du dépôt, inviter Ayoub, Hammam et Amine avec leurs identifiants GitHub. Dans une organisation, attribuer le rôle **Write** si disponible.
4. Protéger `main` si le plan GitHub le permet. Exiger une pull request, une revue croisée et les jobs `python-quality` et `smoke`. Si le plan ne permet pas cette règle, l’appliquer par convention d’équipe.
5. Ouvrir un tableau GitHub Projects avec les états À faire, En cours, En revue et Terminé. Lier les issues aux PR et documenter la commande de vérification.

## Branches d’intégration

| Branche | Rôle |
| --- | --- |
| `main` | Version stable commune, validée par GitHub Actions |
| `Dev_MA` | Intégration du binôme Mehdi–Hammam |
| `Dev_HA` | Intégration du binôme Amine–Ayoub |

Créer les deux branches à partir **du même commit de `main`**, une fois les interfaces communes et le correctif Vite intégrés. Attendre la réussite des deux jobs GitHub Actions sur ce commit et l’autorisation de Mehdi avant de créer les branches distantes.

```bash
git switch main
git pull --ff-only origin main
git status --short --branch
git rev-parse HEAD
```

Avec un arbre de travail propre, créer les deux branches depuis ce `HEAD`, les publier ensemble puis vérifier leur SHA sur GitHub.

```bash
git branch Dev_MA HEAD
git branch Dev_HA HEAD
git push --atomic -u origin Dev_MA Dev_HA
git ls-remote --heads origin main Dev_MA Dev_HA
```

## Travail quotidien

Partir de la branche d’intégration à jour de son binôme. Utiliser `feature/*` pour les fonctionnalités, `experiment/*` pour les expériences, `fix/*` pour les correctifs et `docs/*` pour la documentation. Voici la séquence pour une tâche du binôme Mehdi–Hammam.

```bash
git switch Dev_MA
git pull --ff-only origin Dev_MA
git switch -c experiment/ma-qwen
```

Ouvrir la PR de la tâche vers `Dev_MA` ou `Dev_HA` selon le binôme. La PR décrit le résultat et les vérifications effectuées. Une personne de l’autre binôme relit chaque changement qui touche un contrat partagé. Les changements validés rejoignent `main` par PR depuis la branche d’intégration. Synchroniser régulièrement chaque branche d’intégration avec `main` par PR et résoudre les conflits avant de reprendre les tâches concernées.

Les noms `experiment/ma-qwen`, `feature/ma-vector-rag`, `experiment/ha-phi` et `feature/ha-graph-rag` illustrent la convention. La répartition scientifique est décidée séparément avec l’équipe.

Les binômes établis sont **Mehdi–Hammam** et **Amine–Ayoub**. Le cahier des charges indique cinq étudiants. Le guide d’équipe et ce dépôt suivent le groupe de quatre communiqué par Mehdi. L’effectif administratif reste à confirmer avec l’enseignant.

## Hugging Face

L’organisation d’équipe est [project1deeplearning](https://huggingface.co/project1deeplearning). Chaque membre doit vérifier son accès avec son propre compte, puis vérifier l’accès au dépôt privé du modèle lorsque celui-ci sera disponible. Enregistrer le modèle de base, l’adaptateur LoRA, le commit de la révision et le protocole d’évaluation dans la fiche du modèle. Publier le GGUF servant à la démonstration si les licences autorisent sa redistribution.

Partager le dépôt sous la forme `project1deeplearning/<nom-du-modele>`, le hash complet du commit et le nom du fichier GGUF. Chaque membre utilise un jeton de lecture individuel dans son propre `.env` pour les dépôts privés.

Référence pour télécharger le même artefact sur chaque machine. [Documentation Hugging Face Hub](https://huggingface.co/docs/huggingface_hub/en/guides/download)
