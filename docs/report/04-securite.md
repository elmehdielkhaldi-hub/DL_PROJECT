# Sécurité : permissions et intégrité du RAG

## Actions de réponse (`backend/app/security/tools.py`)

- Liste fermée : `isolate_host`, `disable_account`, `block_ip`, `open_ticket`.
- Refus par défaut : action inconnue, champ en trop ou paramètre invalide.
- Les identifiants n'acceptent ni espace ni caractère de shell.
- Le modèle propose, un humain approuve. Une approbation ne sert qu'une fois.
- L'exécution est simulée : aucune commande système n'est lancée.

## Documents RAG (`backend/app/security/rag_integrity.py`)

- Seuls les documents du manifeste sont acceptés.
- Sources autorisées : `mitre_attack`, `nvd`, `cwe`, `cisa_kev`, `nist`, `internal`.
- Un document modifié (SHA-256 différent), inconnu, absent ou hors du dossier est refusé.

Le journal d'audit, le contrôle des réponses et les tests d'attaque sont dans le [rapport A8](10-tests-securite.md).

## Tests

```bash
pytest -q backend/tests/test_security_tools.py backend/tests/test_rag_integrity.py
```

28 tests réussis.

## Limites

- Les demandes sont gardées en mémoire : elles sont perdues au redémarrage.
- L'identité de l'analyste n'est pas encore authentifiée.
- L'intégrité protège déjà les sources de l'[agent Threat Intelligence](08-threat-intelligence.md).
  Les actions sont utilisées par l'[agent Response](14-agent-response.md). L'index documentaire vérifie les empreintes avec [son propre manifeste](../vector-rag.md).
- L'empreinte détecte une modification après relecture, pas un document déjà
  malveillant au moment où le manifeste est créé.
