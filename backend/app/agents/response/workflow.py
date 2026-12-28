"""Compile the standalone response workflow. It ends before any human decision."""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .agent import ResponseAgent, ResponseState, ResponseUpdate


def build_response(agent: ResponseAgent) -> CompiledStateGraph:
    async def respond(state: ResponseState) -> ResponseUpdate:
        return await agent(state)

    builder = StateGraph(ResponseState)
    builder.add_node("respond", respond)
    builder.add_edge(START, "respond")
    builder.add_edge("respond", END)
    return builder.compile()
