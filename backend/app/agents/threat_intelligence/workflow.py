"""Compile the standalone A5 workflow, or chain it after the graph agent."""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.knowledge_graph.agent import GraphUpdate

from .agent import ThreatIntelligenceAgent, ThreatIntelligenceState, ThreatUpdate


def build_threat_intelligence(
    agent: ThreatIntelligenceAgent, *, graph_agent: KnowledgeGraphAgent | None = None
) -> CompiledStateGraph:
    """Run each node once. The graph agent, if given, supplies ATT&CK techniques."""

    async def search_graph(state: ThreatIntelligenceState) -> GraphUpdate:
        return await graph_agent(state)

    async def enrich(state: ThreatIntelligenceState) -> ThreatUpdate:
        return await agent(state)

    builder = StateGraph(ThreatIntelligenceState)
    builder.add_node("threat_intelligence", enrich)
    if graph_agent is None:
        builder.add_edge(START, "threat_intelligence")
    else:
        builder.add_node("knowledge_graph", search_graph)
        builder.add_edge(START, "knowledge_graph")
        builder.add_edge("knowledge_graph", "threat_intelligence")
    builder.add_edge("threat_intelligence", END)
    return builder.compile()
