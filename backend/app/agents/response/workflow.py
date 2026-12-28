"""Compile the standalone response workflow. It ends before any human decision."""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from neo4j import AsyncDriver

from app.agents.investigation.workflow import neighbor_ids
from app.contracts import Alert

from .agent import EntitiesUpdate, ResponseAgent, ResponseState, ResponseUpdate
from .entities import read_shared_entities


def build_response(
    agent: ResponseAgent, *, driver: AsyncDriver | None = None
) -> CompiledStateGraph:
    """Read the shared entities first when a Neo4j driver is given.

    Without a driver, the caller may supply `shared_entities`. If it is absent, the
    plan contains no containment action.
    """

    async def read_entities(state: ResponseState) -> EntitiesUpdate:
        alert_id = Alert.model_validate(state["alert"]).id
        ids = [key for key in neighbor_ids(state) if key != alert_id]
        return {"shared_entities": await read_shared_entities(driver, alert_id, ids)}

    async def respond(state: ResponseState) -> ResponseUpdate:
        return await agent(state)

    builder = StateGraph(ResponseState)
    builder.add_node("respond", respond)
    if driver is None:
        builder.add_edge(START, "respond")
    else:
        builder.add_node("read_entities", read_entities)
        builder.add_edge(START, "read_entities")
        builder.add_edge("read_entities", "respond")
    builder.add_edge("respond", END)
    return builder.compile()
