"""Turn graph paths into short, attributable observations for the input prompt."""

import json
from typing import Literal

from app.contracts import Evidence, RetrievalResult

ENTITY_LABELS = {
    "user": ("le compte", "comptes"),
    "ip": ("l’IP anonymisée", "IP anonymisées"),
    "host": ("la machine", "machines"),
}


def shared_entity(kind: str, row: dict) -> str:
    singular, plural = ENTITY_LABELS[kind]
    count, example = row["shared_count"], row["example_id"]
    if count == 1:
        return f"{singular} {example}"
    return f"{count} {plural} (dont {example})"


def neighbor_evidence(alert_id: str, neighbor: str, links: list[str]) -> Evidence:
    shared = links[0] if len(links) == 1 else ", ".join(links[:-1]) + " et " + links[-1]
    return Evidence(
        kind="graph",
        source_id=f"guide:alert:{neighbor}",
        content=f"Les alertes {alert_id} et {neighbor} partagent {shared}.",
    )


def _named(row: dict, field: str) -> str:
    identifier = row[f"{field}_id"]
    name = " ".join((row.get(field) or "").split())
    return f"{identifier} ({name})" if name else identifier


def attack_evidence(
    alert_id: str, row: dict, relation: Literal["tactic", "mitigation"]
) -> Evidence:
    technique = _named(row, "technique")
    source_id = f"attack:{row['technique_id']}"
    content = f"GUIDE associe l’alerte {alert_id} à la technique {technique}"
    if other_id := row[f"{relation}_id"]:
        source_id += f":{other_id}"
        other = _named(row, relation)
        if relation == "tactic":
            content += f", rattachée à la tactique {other} dans MITRE ATT&CK"
        else:
            content = (
                f"Pour la technique {technique} associée à l’alerte {alert_id}, "
                f"MITRE ATT&CK répertorie la mesure {other}"
            )
    return Evidence(kind="graph", source_id=source_id, content=content + ".")


def graph_context(result: RetrievalResult) -> str:
    """Serialize graph evidence as input data, separate from system instructions."""
    if result.mode != "graph":
        raise ValueError("Expected graph retrieval")
    return json.dumps(
        [
            {"source_id": item.source_id, "content": item.content}
            for item in result.evidence
        ],
        ensure_ascii=False,
        indent=2,
    )
