"""Compose graph retrieval, threat intelligence and investigation in one run."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from neo4j import AsyncDriver

from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.knowledge_graph.agent import GraphUpdate
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.threat_intelligence.agent import ThreatUpdate
from app.contracts import Alert
from app.llmops.langfuse import observe

from .agent import InvestigationState, InvestigationUpdate
from .timeline import NEIGHBORS, SharedLink


class TimelineUpdate(TypedDict):
    first_seen: dict[str, str]
    last_seen: dict[str, str]
    shared_links: dict[str, list[SharedLink]]


def neighbor_ids(state: InvestigationState) -> list[str]:
    return [
        e.source_id.removeprefix("guide:alert:")
        for e in state.get("graph_evidence", [])
        if e.source_id.startswith("guide:alert:")
    ]


async def read_timeline(
    state: InvestigationState, driver: AsyncDriver, database: str = "neo4j"
) -> TimelineUpdate:
    """Read the dates and links of the related alerts cited by the graph agent."""
    anchor = Alert.model_validate(state["alert"]).id
    ids = neighbor_ids(state)
    rows = []
    if ids:
        async with asyncio.timeout(15):
            async with driver.session(
                database=database, default_access_mode="READ"
            ) as session:
                rows = await (
                    await session.run(NEIGHBORS, anchor=anchor, ids=ids)
                ).data()
        if {row["id"] for row in rows} != set(ids) or len(rows) != len(ids):
            raise ValueError("GUIDE links changed during investigation")
    ends = {r["id"]: r["last_seen"] for r in rows if r["last_seen"]}
    if anchor in state.get("last_seen", {}):
        ends[anchor] = state["last_seen"][anchor]
    return {
        "first_seen": {r["id"]: r["stamp"] for r in rows if r["stamp"]},
        "last_seen": ends,
        "shared_links": {
            r["id"]: [SharedLink.model_validate(link) for link in r["links"]]
            for r in rows
        },
    }


def build_investigation(
    graph_agent: KnowledgeGraphAgent,
    threat_agent: ThreatIntelligenceAgent,
    investigation_agent: Callable[[InvestigationState], Awaitable[InvestigationUpdate]],
    *,
    driver: AsyncDriver,
    database: str = "neo4j",
) -> CompiledStateGraph:
    """Compile a single pass. The caller supplies the anchor and owns the driver."""

    @observe("Knowledge Graph")
    async def search(state: InvestigationState) -> GraphUpdate:
        return await graph_agent(state)

    @observe("Threat Intelligence")
    async def enrich(state: InvestigationState) -> ThreatUpdate:
        return await threat_agent(state)

    @observe("Timeline", "tool")
    async def timeline(state: InvestigationState) -> TimelineUpdate:
        return await read_timeline(state, driver, database)

    @observe("Investigation")
    async def investigate(state: InvestigationState) -> InvestigationUpdate:
        return await investigation_agent(state)

    builder = StateGraph(InvestigationState)
    builder.add_node("knowledge_graph", search)
    builder.add_node("threat_intelligence", enrich)
    builder.add_node("timeline", timeline)
    builder.add_node("investigate", investigate)
    builder.add_edge(START, "knowledge_graph")
    builder.add_edge("knowledge_graph", "threat_intelligence")
    builder.add_edge("threat_intelligence", "timeline")
    builder.add_edge("timeline", "investigate")
    builder.add_edge("investigate", END)
    return builder.compile()
