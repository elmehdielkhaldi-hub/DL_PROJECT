"""Fixed response policy. No model chooses, writes or triggers an action."""

from collections import defaultdict

from pydantic import BaseModel, Field

from app.agents.triage import Triage
from app.contracts import Alert, Evidence

from .entities import SharedEntities

VERSION = "response_policy_v1"
MAX_PER_KIND = 5
# Entity kind -> (action, parameter), as declared in app.security.tools.
CONTAINMENT = {
    "user": ("disable_account", "account_id"),
    "host": ("isolate_host", "host_id"),
    "ip": ("block_ip", "ip_id"),
}


class Recommendation(BaseModel):
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class Proposal(BaseModel):
    action: str
    parameters: dict[str, str]
    reason: str
    evidence_ids: list[str] = Field(default_factory=list)


def confirmed_attack(triage: Triage) -> bool:
    """Containment needs both opinions, because it disturbs real users.

    The two grades are read again: a wrong status alone must never allow it.
    """
    return triage.status == "agreement" and (
        triage.grade == triage.model_grade == triage.rule_grade == "TruePositive"
    )


def recommend(triage: Triage, evidence: list[Evidence]) -> list[Recommendation]:
    """Turn the supplied evidence into manual checks. Each one cites its source."""
    items = [Recommendation(text=triage.reason)]
    if not confirmed_attack(triage):
        items.append(
            Recommendation(
                text="Vérifier les journaux d’origine avant toute action de blocage."
            )
        )
    groups: dict[str, list[Recommendation]] = {
        "kev": [],
        "neighbor": [],
        "measure": [],
        "passage": [],
    }
    for item in evidence:
        source = item.source_id
        if source.startswith("kev:"):
            kind, text = "kev", f"Corriger en priorité. {item.content}"
        elif source.startswith("guide:alert:"):
            kind, text = "neighbor", f"Examiner l’alerte liée. {item.content}"
        elif source.startswith("attack:") and source.split(":")[-1].startswith("M"):
            kind, text = (
                "measure",
                f"Étudier cette mesure de protection. {item.content}",
            )
        elif source.startswith("vector:"):
            title = item.content.splitlines()[0]
            kind, text = "passage", f"Consulter ce document de référence : {title}."
        else:
            continue
        groups[kind].append(Recommendation(text=text, evidence_ids=[source]))
    for group in groups.values():
        items += group[:MAX_PER_KIND]
    return items


def incident_id(alert_id: str) -> str:
    """Return `7-42` for the GUIDE alert `7-42:101`, or the whole ID without a colon."""
    return alert_id.partition(":")[0]


def select_actions(
    alert: Alert, triage: Triage, shared: SharedEntities
) -> list[Proposal]:
    """Open a ticket unless the priority is low, then contain confirmed attacks only.

    For each kind, only the entity shared with the most related alerts is proposed.
    """
    if triage.priority == "low":
        return []
    proposals = [
        Proposal(
            action="open_ticket",
            parameters={"incident_id": incident_id(alert.id)},
            reason=f"Priorité {triage.priority}.",
        )
    ]
    if not confirmed_attack(triage):
        return proposals
    for kind, (action, parameter) in CONTAINMENT.items():
        neighbors = defaultdict(set)
        for neighbor, entities in shared.items():
            for entity in entities.get(kind, []):
                neighbors[entity].add(neighbor)
        if not neighbors:
            continue
        entity = min(neighbors, key=lambda key: (-len(neighbors[key]), key))
        cited = sorted(neighbors[entity])
        proposals.append(
            Proposal(
                action=action,
                parameters={parameter: entity},
                reason=f"Entité partagée avec {len(cited)} alerte(s) liée(s).",
                evidence_ids=[f"guide:alert:{key}" for key in cited],
            )
        )
    return proposals
