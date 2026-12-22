"""Compile the standalone Y5 workflow with a caller-owned retriever."""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .agent import GraphUpdate, KnowledgeGraphAgent, KnowledgeGraphState


def build_knowledge_graph(agent: KnowledgeGraphAgent) -> CompiledStateGraph:
    """Run one read-only investigation per asynchronous invocation."""

    async def enrich(state: KnowledgeGraphState) -> GraphUpdate:
        return await agent(state)

    builder = StateGraph(KnowledgeGraphState)
    builder.add_node("knowledge_graph", enrich)
    builder.add_edge(START, "knowledge_graph")
    builder.add_edge("knowledge_graph", END)
    return builder.compile()
