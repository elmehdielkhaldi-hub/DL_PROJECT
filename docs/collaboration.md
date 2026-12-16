# Collaboration et accès

## Premier partage sur GitHub

1. Le dépôt GitHub de l’équipe est [elmehdielkhaldi-hub/DL_PROJECT](https://github.com/elmehdielkhaldi-hub/DL_PROJECT).
2. Vérifier que `origin` pointe vers ce dépôt avec `git remote -v`. Les membres peuvent utiliser la commande de clonage du README après avoir accepté leur invitation.
3. Dans les paramètres du dépôt, inviter Ayoub, Hammam et Amine avec leurs identifiants GitHub. Dans une organisation, attribuer le rôle **Write** si disponible.
4. Protéger `main` si le plan GitHub le permet. Exiger une pull request, une revue croisée et le job `smoke` après sa première exécution. Si le plan ne permet pas cette règle, l’appliquer par convention d’équipe.
5. Ouvrir un tableau GitHub Projects avec les états À faire, En cours, En revue et Terminé. Lier les issues aux PR et documenter la commande de vérification.

## Travail quotidien

Partir d’un `main` à jour. Utiliser `feature/*` pour les fonctionnalités, `experiment/*` pour les expériences, `fix/*` pour les correctifs et `docs/*` pour la documentation. Une PR décrit le résultat et sa vérification locale. Une personne de l’autre binôme relit chaque changement qui touche un contrat partagé.

| Responsable | Première contribution | Exemple de branche |
| --- | --- | --- |
| Mehdi | Infrastructure, publication et accès GitHub | `feature/infrastructure` |
| Ayoub | Environnement Python des expériences et configuration Qwen | `experiment/qwen-baseline` |
| Hammam | Notebook Kaggle et préparation de la comparaison Phi | `experiment/phi-baseline` |
| Amine | Inventaire GUIDE et format des données préparées | `feature/guide-data` |

Les binômes établis sont **Mehdi–Ayoub** et **Hammam–Amine**. Le cahier des charges indique cinq étudiants. Le guide d’équipe et ce dépôt suivent le groupe de quatre communiqué par Mehdi. L’effectif administratif reste à confirmer avec l’enseignant.

## Hugging Face

Créer un espace d’équipe privé et accorder un accès individuel aux quatre membres. Enregistrer le modèle de base, l’adaptateur LoRA, le commit de la révision et le protocole d’évaluation dans la fiche du modèle. Publier le GGUF servant à la démonstration si les licences autorisent sa redistribution. Communiquer son dépôt, le hash du commit et le nom du fichier. Chaque membre place son jeton de lecture dans son propre `.env`.

Référence pour télécharger le même artefact sur chaque machine. [Documentation Hugging Face Hub](https://huggingface.co/docs/huggingface_hub/en/guides/download)
