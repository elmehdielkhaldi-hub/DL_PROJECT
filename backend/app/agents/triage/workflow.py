"""Compile the standalone triage workflow."""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from .agent import TriageAgent, TriageState, TriageUpdate


def build_triage(agent: TriageAgent) -> CompiledStateGraph:
    async def triage(state: TriageState) -> TriageUpdate:
        return await agent(state)

    builder = StateGraph(TriageState)
    # A node cannot have the name of a state field.
    builder.add_node("triage_incident", triage)
    builder.add_edge(START, "triage_incident")
    builder.add_edge("triage_incident", END)
    return builder.compile()
