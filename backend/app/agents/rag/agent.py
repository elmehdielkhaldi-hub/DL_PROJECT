"""Retrieve cited evidence for an alert and return a partial state update."""

import asyncio
import logging
import math
from typing import NotRequired, TypedDict

from app.agents.state import AgentState
from app.agents.threat_intelligence.agent import (
    ThreatIntelligenceState,
    collect_indicators,
)
from app.contracts import Alert, RetrievalResult
from app.rag.base import Retriever
from app.rag.vector.retriever import MAX_QUERY_CHARS

logger = logging.getLogger(__name__)

SUMMARY_ITEMS = 3


class RagState(ThreatIntelligenceState):
    """Local extension until the teams integrate the shared workflow."""

    rag_summary: NotRequired[str]


class RagUpdate(TypedDict):
    retrieval: RetrievalResult
    rag_summary: str


def build_query(state: AgentState) -> str:
    """Search the ATT&CK and CVE identifiers already known, then the alert title.

    Identifiers come first so that a long title cannot push them out of the query.
    """
    alert = Alert.model_validate(state["alert"])
    parts = [*collect_indicators(state), alert.title.strip()]
    return " ".join(part for part in parts if part)[:MAX_QUERY_CHARS]


def _summarize(result: RetrievalResult) -> str:
    """Cite the first line of each passage, which holds its title or observation."""
    if not result.evidence:
        return "Aucune preuve trouvée pour cette alerte."
    return "\n".join(
        f"[{item.source_id}] {item.content.splitlines()[0]}"
        for item in result.evidence[:SUMMARY_ITEMS]
    )


class RagAgent:
    """Single-pass, read-only node. It accepts any of the four retrieval modes.

    No model is called here. Passages stay untrusted data for the next agents.
    """

    def __init__(
        self,
        retriever: Retriever,
        *,
        query: str = "",
        top_k: int = 5,
        timeout_s: float = 15,
    ) -> None:
        if type(top_k) is not int or not 1 <= top_k <= 20:
            raise ValueError("top_k must be an integer from 1 to 20")
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be finite and positive")
        self.retriever = retriever
        self.query = query.strip()
        self.top_k = top_k
        self.timeout_s = timeout_s

    async def __call__(self, state: RagState) -> RagUpdate:
        alert = Alert.model_validate(state["alert"])
        query = self.query or build_query(state)
        if not query:
            raise ValueError("The alert has no title or identifier to search")
        logger.info("RAG lookup started, top_k=%d", self.top_k)
        try:
            async with asyncio.timeout(self.timeout_s):
                result = await self.retriever.retrieve(
                    alert, query=query, top_k=self.top_k
                )
            ids = {item.source_id for item in result.evidence}
            if (
                len(result.evidence) > self.top_k
                or len(ids) != len(result.evidence)
                or any(
                    not item.source_id.strip() or not item.content.strip()
                    for item in result.evidence
                )
            ):
                raise ValueError("Invalid retrieval evidence")
        except Exception as exc:
            # The type alone is logged: messages may quote the alert or a passage.
            logger.error("RAG lookup failed (%s)", type(exc).__name__)
            raise
        logger.info("RAG lookup complete, mode=%s, evidence=%d", result.mode, len(ids))
        return {"retrieval": result, "rag_summary": _summarize(result)}
