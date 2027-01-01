# A5 — Agent Threat Intelligence

L'agent complète une alerte avec des faits publics sur les techniques MITRE et les vulnérabilités (CVE) qu'elle cite. Sur les 9 473 alertes d'entraînement de GUIDE qui portent au moins une technique, il documente au moins une technique pour **9 452 alertes (99,8 %)** et signale explicitement celles qu'il ne connaît pas.

## Fonctionnement

```mermaid
flowchart LR
    START --> G[knowledge_graph, facultatif] --> T[threat_intelligence] --> END
    C[(ATT&CK 20.1 + CISA KEV<br/>copies locales, SHA-256)] --> T
```

1. L'agent réunit les identifiants fournis dans `threat_indicators`, dans le titre de l'alerte et dans les sources ATT&CK citées par l'[agent Knowledge Graph](07-knowledge-graph-agent.md).
2. Il cherche chaque identifiant dans deux fichiers locaux. Il n'a **ni accès au réseau, ni modèle de langage** : il ne peut pas inventer un fait.
3. Il place en premier les CVE liées à des rançongiciels, puis les autres CVE exploitées, puis les techniques.

| Champ ajouté à l'état | Contenu |
|---|---|
| `threat_evidence` | Preuves avec `source_id`, texte et lien officiel |
| `threat_unknown` | Identifiants absents des sources locales |
| `threat_summary` | Texte des preuves, chacune avec sa source |

L'agent Knowledge Graph donne les tactiques et les mesures de protection. Celui-ci ajoute **qui utilise la technique** (groupes et logiciels malveillants) et **quelles failles sont déjà exploitées**.

## Sources et intégrité

| Source | Version | Contenu |
|---|---|---:|
| MITRE ATT&CK Enterprise | 20.1 | 706 techniques |
| CISA KEV | 2026.12.18 | 1 861 CVE |

Ces versions sont celles du graphe. Les fichiers sont chargés avec `load_document`, le contrôle d'intégrité de la [partie sécurité](04-securite.md). **Un fichier modifié d'un seul octet est refusé.** C'est la première utilisation de ce contrôle par un agent.

## Résultats

| Mesure, partition `train` | Valeur |
|---|---:|
| Alertes avec au moins une technique | 9 473 |
| Toutes les techniques trouvées | 9 436 |
| Une partie des techniques trouvée | 16 |
| Aucune technique trouvée | 21 |
| Techniques distinctes trouvées | 172 sur 199 |

- Pour chaque alerte, chaque technique est soit citée, soit déclarée inconnue. Aucune n'est perdue ni ajoutée.
- Les nombres de groupes et de logiciels malveillants ont été recomptés séparément à partir du fichier ATT&CK d'origine, pour les 706 techniques. Aucun écart.
- Les 172 techniques trouvées et les 9 452 alertes concordent avec les comptages de l'[import Neo4j](../graph-schema.md).
- Les 27 codes inconnus sont absents d'ATT&CK Enterprise 20.1, ou y sont révoqués ou obsolètes. Leurs remplaçants ne sont pas recherchés.

### Pourquoi lire toutes les techniques de l'alerte

8 111 alertes sur 9 473 (85,6 %) portent plusieurs techniques. L'agent Knowledge Graph ne garde par défaut que cinq preuves, ce qui peut en écarter. `alert_techniques` lit donc la liste complète de l'alerte dans Neo4j avant la recherche.

![Alerte GUIDE avec deux techniques documentées et une technique inconnue](../images/08-threat-intel-demo.png)

## Limites

- **GUIDE ne contient pas de CVE.** Cette partie est vérifiée par des tests et une démonstration avec des CVE fournies à la main, pas sur des alertes réelles.
- Une CVE absente de CISA KEV peut être dangereuse. L'agent le rappelle dans son résumé.
- Un groupe qui utilise une technique n'est pas l'auteur de l'alerte. L'agent ne fait aucune attribution. Le groupe cité en exemple est le premier par identifiant, pas le plus probable.
- Ces résultats mesurent la couverture et la fidélité aux sources, pas l'utilité pour un analyste.
- Le type `threat_intel` est défini localement, hors de `contracts.py`. L'agent fait partie du [workflow des six agents](16-workflow-soc.md).

Commandes : [guide de l'agent](../threat-intelligence-agent.md).
