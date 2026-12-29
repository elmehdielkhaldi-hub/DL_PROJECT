"""Enrich an alert with cited facts from local threat intelligence sources."""

import logging
from typing import NotRequired, TypedDict

from app.agents.knowledge_graph import KnowledgeGraphState
from app.contracts import Alert
from app.threat_intel import ThreatCatalog, ThreatEvidence, find_indicators

logger = logging.getLogger(__name__)


class ThreatIntelligenceState(KnowledgeGraphState):
    """Local extension until the teams integrate the shared workflow."""

    threat_indicators: NotRequired[list[str]]
    threat_evidence: NotRequired[list[ThreatEvidence]]
    threat_unknown: NotRequired[list[str]]
    threat_summary: NotRequired[str]


class ThreatUpdate(TypedDict):
    threat_evidence: list[ThreatEvidence]
    threat_unknown: list[str]
    threat_summary: str


def collect_indicators(state: ThreatIntelligenceState) -> list[str]:
    """Merge explicit IDs, the alert title and IDs cited by the graph agent."""
    alert = Alert.model_validate(state["alert"])
    texts = [
        *state.get("threat_indicators", []),
        alert.title,
        *(
            item.source_id
            for item in state.get("graph_evidence", [])
            if item.source_id.startswith("attack:")
        ),
    ]
    return list(dict.fromkeys(key for text in texts for key in find_indicators(text)))


def _summarize(
    evidence: list[ThreatEvidence], unknown: list[str], omitted: list[str]
) -> str:
    lines = [f"[{item.source_id}] {item.content}" for item in evidence]
    if unknown:
        lines.append(
            f"Absents des sources locales : {', '.join(unknown)}. "
            "Cette absence ne prouve pas l’absence de risque."
        )
    if omitted:
        lines.append(f"Non détaillés (limite atteinte) : {', '.join(omitted)}.")
    return "\n".join(lines) or "Aucune technique MITRE ni CVE à rechercher."


class ThreatIntelligenceAgent:
    """Single-pass, deterministic node. It has no network access and no model."""

    def __init__(self, catalog: ThreatCatalog, *, top_k: int = 10) -> None:
        if type(top_k) is not int or not 1 <= top_k <= 20:
            raise ValueError("top_k must be an integer from 1 to 20")
        self.catalog = catalog
        self.top_k = top_k

    async def __call__(self, state: ThreatIntelligenceState) -> ThreatUpdate:
        found, unknown = [], []
        for key in collect_indicators(state):
            item = self.catalog.lookup(key)
            if item is None:
                unknown.append(key)
            else:
                found.append((key, item))
        # Exploited CVEs first, ransomware ones on top. The sort is stable.
        found.sort(
            key=lambda pair: (
                not self.catalog.is_ransomware_related(pair[0]),
                not pair[0].startswith("CVE-"),
            )
        )
        evidence = [item for _, item in found[: self.top_k]]
        omitted = [key for key, _ in found[self.top_k :]]
        logger.info(
            "Threat intelligence lookup complete, evidence=%d, unknown=%d, omitted=%d",
            len(evidence),
            len(unknown),
            len(omitted),
        )
        return {
            "threat_evidence": evidence,
            "threat_unknown": unknown,
            "threat_summary": _summarize(evidence, unknown, omitted),
        }
