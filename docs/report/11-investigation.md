# Y6 — Agent Investigation

## Question évaluée

Sur une alerte GUIDE, l’agent peut-il proposer une hypothèse prudente et retrouver les éléments qui la justifient ? La chronologie et les liens sont calculés à partir des observations. Qwen formule une hypothèse à partir de ces éléments. Seuls le résumé et ses citations sont conservés dans l’hypothèse de l’agent. Aucune action n'est exécutée.

## Protocole

Les [15 cas de référence](../../experiments/evaluation/investigation_v1.jsonl) proviennent de GUIDE v1, partition train. Ils couvrent cinq familles avec trois cas chacune. Ces cas déjà utilisés en Y4 servent à vérifier le système sur la base indexée. Ils ne permettent pas d’estimer sa qualité sur des incidents inédits.

Le graphe LangGraph enchaîne Knowledge Graph, Threat Intelligence, chronologie et investigation. Il reçoit l’identifiant de l’alerte, ses dates et ses techniques. Pendant la série mesurée avec `investigation_v1`, le modèle recevait l’identifiant, le titre fixe « Demo », les faits, les liens et la chronologie. La version `investigation_v2` exclut le titre. Les questions ciblées de Y4 et les corrigés restent hors du prompt. Les observations peuvent être postérieures à l’alerte principale. Il s’agit d’une analyse rétrospective.

Les sources ciblées regroupent 37 références de Y4 et six fiches de Threat Intelligence. Dans le contrôle Y6.5, les 15 intervalles principaux et les 17 corrélations remontées sur 21 concordent avec le CSV. Au total, 33 références sur 43 figurent dans les faits. Une preuve supplémentaire peut être pertinente pour une investigation ouverte.

## Critères de lecture

- JSON objet mesure la capacité à produire un objet analysable. Le filtre A8 exige également un schéma conforme, des citations présentes et des identifiants MITRE ou CVE justifiés par le titre ou les sources citées.
- Chaque identifiant cité compte une fois par cas. La présence dans le contexte mesure la traçabilité. L’intersection avec les références ciblées mesure le recoupement avec Y4.
- La relecture examine les affirmations du résumé par rapport aux preuves citées. Les hypothèses prudentes sont distinguées des affirmations factuelles. La gravité et la recommandation ne sont pas des décisions validées.
- La durée couvre la lecture Neo4j, le chargement du catalogue, le workflow, la génération et le contrôle. Elle peut inclure le chargement initial du modèle.

## Résultats de la série locale

Le 25 décembre 2026, Ollama 0.40.26 a exécuté Qwen2.5-3B-Instruct Q4_K_M sur CPU, sans adaptateur de triage. Le contexte configuré était de 4 096 tokens. Les appels ont été séquentiels avec le prompt investigation_v1, une température de 0, une limite de 384 tokens générés et un délai de 300 s par inférence. Le [fichier de résultats](../../experiments/results/investigation_y6.json) contient l’empreinte du modèle et les mesures par cas.

| Mesure | Résultat |
|---|---:|
| Objets JSON analysables | 15/15 |
| Sorties acceptées par A8 | 13/15 (86,7 %) |
| Refus pour citation absente du contexte | 2/15 |
| Erreurs techniques | 0 |
| Citations présentes avant filtrage | 73/79 (92,4 %) |
| Citations présentes après filtrage | 61/61 |
| Références ciblées retrouvées puis citées avant filtrage | 30/43 |
| Références ciblées citées dans les sorties acceptées | 29/43 |
| Durée médiane du parcours complet | 70,289 s |
| Durées minimale et maximale | 31,714 à 181,949 s |

Sur 43 références, dix sont absentes du contexte, trois sont disponibles mais non citées et une citation ciblée disparaît avec le refus de sa réponse. Une réponse refusée interrompt le parcours. La durée maximale justifie de prévoir une attente supérieure aux 120 s de la démo standard sur cette machine.

## Relecture des hypothèses

Cette annotation exploratoire a été effectuée par un assistant IA à partir des résumés et des faits cités. Elle attend une seconde lecture humaine. L’unité est le résumé entier. « Compatible » désigne une interprétation prudente cohérente avec les faits, même peu informative. « À revoir » signale une confusion ou une extrapolation précise. Les refus sont comptés séparément.

| Cas | Avis | Motif |
|---|---|---|
| user-01 | Compatible | Le risque évoqué reste hypothétique et très général. |
| user-02 | Compatible | Deux liens confirment le compte partagé. |
| user-03 | Compatible sous réserve | Les deux liens de compte citent le même compte. Son unicité hors de ces liens reste inconnue. |
| ip-01 | Refus | L’alerte initiale et l’IP sont transformées en deux identifiants de preuves absents. |
| ip-02 | À revoir | T1078 concerne des comptes valides. La formulation « validation d’identité » change le sens. |
| ip-03 | Compatible | Plusieurs entités communes, sans conclusion causale. |
| host-01 | Refus | Quatre identifiants ATT&CK abrégés ne figurent pas parmi les sources fournies. |
| host-02 | Compatible | PowerShell est documenté par T1059.001. |
| host-03 | À revoir | M1018 décrit une protection. Son évocation ne démontre aucune activité de gestion des identités. |
| tactic-01 | Compatible | L’hypothèse de phishing concorde avec T1566. |
| tactic-02 | Compatible | T1497.002 et TA0007 étayent le rapprochement proposé. |
| tactic-03 | À revoir | Les sources décrivent des comptes cloud, un accès initial et la persistance. La reconnaissance reste sans justification. |
| mitigation-01 | À revoir | Le résumé assimile Stealth au déni de service. Le fait cité associe Rundll32 à Stealth. |
| mitigation-02 | Compatible sous réserve | T1071 et TA0011 rendent l’hypothèse plausible. Le caractère malveillant reste à confirmer. |
| mitigation-03 | Compatible | T1539 étaye une hypothèse de vol de cookie de session. |

Quatre résumés acceptés sur treize nécessitent une révision selon cette grille. Ce chiffre ne mesure pas le taux d’hallucination par affirmation prévu en Y6.5. Celui-ci nécessiterait une annotation détaillée et indépendante. Les dix tests synthétiques de Y6.5 restent exclus des mesures du modèle.

Avant un usage opérationnel, conserver la validation humaine, vérifier les termes MITRE dans leur contexte et afficher un état de refus explicite. Tester ensuite un lot indépendant avec des titres réels et mesurer la latence sur la machine de déploiement.

## Reproduction

Les résultats publiés correspondent au commit `718ea0e`. Les commandes ci-dessous sur la branche corrigée lancent une série distincte avec `investigation_v2`. La série initiale ne mesure pas l’effet du retrait du titre.

Dans PowerShell à la racine du dépôt, avec Ollama lancé sur le port 11434, Neo4j alimenté et les catalogues disponibles localement, exécuter les commandes suivantes.

```powershell
ollama pull qwen2.5:3b-instruct-q4_K_M
.venv\Scripts\python.exe scripts/investigation_references.py
.venv\Scripts\python.exe backend/evaluate_investigation.py
.venv\Scripts\python.exe backend/evaluate_investigation.py --summary
```

Les données détaillées restent dans `.local/y66/<digest>/<version_du_prompt>/`. Ne pas publier ce dossier. Le script reprend les cas manquants et les erreurs techniques, en conservant les refus. Pour une nouvelle mesure indépendante, archiver la série locale avant de relancer le script. L’option `--output chemin.json` écrit les indicateurs dans un fichier inédit.

Voir le [guide de l’agent](../investigation-agent.md) et les [contrôles synthétiques séparés](../investigation-evaluation.md).
