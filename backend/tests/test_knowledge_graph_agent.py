"""Verify the Y5 node independently of Neo4j and model services."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from neo4j.exceptions import ServiceUnavailable

from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.contracts import Evidence, RetrievalResult
from app.inference.fake import FakeInferenceClient
from demo_graph import demo_alert


def fixture_data(count=4):
    state = {
        "alert": demo_alert("7-42:101"),
        "retrieval": RetrievalResult(mode="vector"),
    }
    items = [
        Evidence(
            source_id=f"s{i}", kind="graph", content=f"Observation {i}", score=1 / i
        )
        for i in range(1, count + 1)
    ]
    retriever = AsyncMock()
    retriever.retrieve.return_value = RetrievalResult(mode="graph", evidence=items)
    return state, items, retriever


def test_partial_update_preserves_ranking_and_input():
    state, items, r = fixture_data()
    update = asyncio.run(KnowledgeGraphAgent(r, query="machine", top_k=4)(state))
    r.retrieve.assert_awaited_once_with(state["alert"], query="machine", top_k=4)
    assert set(state) == {"alert", "retrieval"}
    assert set(update) == {"graph_summary", "graph_evidence"}
    assert update["graph_evidence"] == items
    assert update["graph_summary"].splitlines() == [
        f"[s{i}] Observation {i}" for i in (1, 2, 3)
    ]


def test_selection_cites_only_original_evidence():
    state, items, r = fixture_data()
    client = FakeInferenceClient('{"source_ids":["s4","s2"]}')
    update = asyncio.run(KnowledgeGraphAgent(r, client=client)(state))
    assert update["graph_evidence"] == items
    assert update["graph_summary"] == "[s4] Observation 4\n[s2] Observation 2"


@pytest.mark.parametrize(
    "raw", ["invalid", '{"source_ids":["unknown"]}', '{"source_ids":["s1","s1"]}']
)
def test_bad_model_selection_falls_back_to_evidence(raw):
    state, _, r = fixture_data(1)
    update = asyncio.run(KnowledgeGraphAgent(r, client=FakeInferenceClient(raw))(state))
    assert update["graph_summary"] == "[s1] Observation 1"


def test_empty_lookup_skips_inference():
    state, _, r = fixture_data(0)
    client = AsyncMock()
    update = asyncio.run(KnowledgeGraphAgent(r, client=client)(state))
    client.generate.assert_not_awaited()
    assert not update["graph_evidence"]
    assert "Aucune relation" in update["graph_summary"]


def test_unavailable_is_distinct_from_no_evidence():
    state, _, r = fixture_data()
    r.retrieve.side_effect = ServiceUnavailable("offline")
    with pytest.raises(ServiceUnavailable):
        asyncio.run(KnowledgeGraphAgent(r)(state))


def test_timeout_ends_step():
    async def slow(*args, **kwargs):
        await asyncio.sleep(10)

    state, _, r = fixture_data()
    r.retrieve.side_effect = slow
    with pytest.raises(TimeoutError):
        asyncio.run(KnowledgeGraphAgent(r, timeout_s=0.01)(state))


def test_wrong_mode_rejected():
    state, _, r = fixture_data()
    r.retrieve.return_value = state["retrieval"]
    with pytest.raises(ValueError, match="Invalid graph"):
        asyncio.run(KnowledgeGraphAgent(r)(state))


@pytest.mark.parametrize("limit", [0, True, 21])
def test_bounds(limit):
    with pytest.raises(ValueError, match="top_k"):
        KnowledgeGraphAgent(AsyncMock(), top_k=limit)
