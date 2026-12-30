"""Compile the standalone RAG workflow with a caller-owned retriever."""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .agent import RagAgent, RagState, RagUpdate


def build_rag(agent: RagAgent) -> CompiledStateGraph:
    """Run one read-only retrieval per asynchronous invocation."""

    async def retrieve(state: RagState) -> RagUpdate:
        return await agent(state)

    builder = StateGraph(RagState)
    builder.add_node("rag", retrieve)
    builder.add_edge(START, "rag")
    builder.add_edge("rag", END)
    return builder.compile()
