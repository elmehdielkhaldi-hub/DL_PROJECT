"""Fixed response policy. No model chooses, writes or triggers an action."""

from collections import Counter

from pydantic import BaseModel, Field

from app.agents.investigation.timeline import SharedLink
from app.agents.triage import Triage
from app.contracts import Alert, Evidence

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
    """Containment needs two independent opinions, because it disturbs real users."""
    return triage.status == "agreement" and triage.grade == "TruePositive"


def recommend(triage: Triage, evidence: list[Evidence]) -> list[Recommendation]:
    """Turn the supplied evidence into manual checks. Each one cites its source."""
    items = [Recommendation(text=triage.reason)]
    if not confirmed_attack(triage):
        items.append(
            Recommendation(
                text="Vérifier les journaux d’origine avant toute action de blocage."
            )
        )
    groups: dict[str, list[Recommendation]] = {"kev": [], "neighbor": [], "measure": []}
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
        else:
            continue
        groups[kind].append(Recommendation(text=text, evidence_ids=[source]))
    for group in groups.values():
        items += group[:MAX_PER_KIND]
    return items


def select_actions(
    alert: Alert, triage: Triage, links: dict[str, list[SharedLink]]
) -> list[Proposal]:
    """Open a ticket unless the priority is low, then contain confirmed attacks only.

    For each kind, only the entity shared with the most related alerts is proposed.
    `links` maps a related alert ID to the entities it shares with this alert.
    """
    if triage.priority == "low":
        return []
    proposals = [
        Proposal(
            action="open_ticket",
            parameters={"incident_id": alert.id},
            reason=f"Priorité {triage.priority}.",
        )
    ]
    if not confirmed_attack(triage):
        return proposals
    for kind, (action, parameter) in CONTAINMENT.items():
        related = {
            (link.example_id, neighbor)
            for neighbor, items in links.items()
            for link in items
            if link.kind == kind
        }
        if not related:
            continue
        counts = Counter(entity for entity, _ in related)
        entity = min(counts, key=lambda key: (-counts[key], key))
        neighbors = sorted(n for key, n in related if key == entity)
        proposals.append(
            Proposal(
                action=action,
                parameters={parameter: entity},
                reason=f"Entité partagée avec {len(neighbors)} alerte(s) liée(s).",
                evidence_ids=[f"guide:alert:{n}" for n in neighbors],
            )
        )
    return proposals
