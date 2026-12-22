"""Exercise LangGraph transitions without a database."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.knowledge_graph.workflow import build_knowledge_graph
from app.contracts import Evidence, RetrievalResult
from demo_graph import demo_alert


def test_workflow_merges_evidence_and_isolates_calls():
    retriever = AsyncMock()
    item = Evidence(source_id="s1", kind="graph", content="Observation", score=1)
    retriever.retrieve.side_effect = [
        RetrievalResult(mode="graph", evidence=[item]),
        RetrievalResult(mode="graph"),
    ]
    workflow = build_knowledge_graph(KnowledgeGraphAgent(retriever))
    state = {
        "alert": demo_alert("7-42:101"),
        "retrieval": RetrievalResult(mode="vector"),
    }
    result = asyncio.run(workflow.ainvoke(state))
    assert result == {
        **state,
        "graph_evidence": [item],
        "graph_summary": "[s1] Observation",
    }
    second = asyncio.run(workflow.ainvoke({"alert": demo_alert("7-42:102")}))
    assert second["graph_evidence"] == []
    assert "s1" not in second["graph_summary"]
    assert "retrieval" not in second
    assert retriever.retrieve.await_count == 2


def test_stream_has_one_partial_update():
    retriever = AsyncMock()
    retriever.retrieve.return_value = RetrievalResult(mode="graph")
    workflow = build_knowledge_graph(KnowledgeGraphAgent(retriever))

    async def collect():
        stream = workflow.astream(
            {"alert": demo_alert("7-42:101")}, stream_mode="updates"
        )
        return [event async for event in stream]

    (event,) = asyncio.run(collect())
    assert set(event) == {"knowledge_graph"}
    assert set(event["knowledge_graph"]) == {"graph_evidence", "graph_summary"}
    retriever.retrieve.assert_awaited_once()


def test_workflow_propagates_retrieval_failure():
    retriever = AsyncMock()
    retriever.retrieve.side_effect = TimeoutError
    workflow = build_knowledge_graph(KnowledgeGraphAgent(retriever))
    with pytest.raises(TimeoutError):
        asyncio.run(workflow.ainvoke({"alert": demo_alert("7-42:101")}))
    retriever.retrieve.assert_awaited_once()
