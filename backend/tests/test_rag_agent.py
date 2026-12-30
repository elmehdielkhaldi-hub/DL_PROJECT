"""Exercise the RAG node and its LangGraph workflow without any service."""

import asyncio
import logging
from unittest.mock import AsyncMock

import pytest

from app.agents.rag import RagAgent
from app.agents.rag.agent import build_query
from app.agents.rag.workflow import build_rag
from app.contracts import Evidence, RetrievalResult
from app.rag.vector.retriever import MAX_QUERY_CHARS
from demo_graph import demo_alert


def graph_item(key, content="Observation"):
    return Evidence(source_id=key, kind="graph", content=content)


def fixture_retriever(*items, mode="hybrid"):
    retriever = AsyncMock()
    retriever.retrieve.return_value = RetrievalResult(mode=mode, evidence=list(items))
    return retriever


def alert(title="Demo"):
    return demo_alert("7-42:101").model_copy(update={"title": title})


def test_workflow_adds_evidence_and_keeps_the_other_fields():
    passage = Evidence(
        source_id="vector:mitre-t1078:000000",
        kind="vector",
        content="T1078: Valid Accounts\nLong text\nSource: https://example.org/",
    )
    items = [passage, graph_item("g1"), graph_item("g2"), graph_item("g3")]
    retriever = fixture_retriever(*items)
    state = {"alert": alert(), "graph_summary": "kept"}
    result = asyncio.run(build_rag(RagAgent(retriever, top_k=4)).ainvoke(state))

    assert result == {
        **state,
        "retrieval": RetrievalResult(mode="hybrid", evidence=items),
        "rag_summary": "[vector:mitre-t1078:000000] T1078: Valid Accounts\n"
        "[g1] Observation\n[g2] Observation",
    }
    retriever.retrieve.assert_awaited_once_with(state["alert"], query="Demo", top_k=4)


@pytest.mark.parametrize("mode", ["no_rag", "vector", "graph", "hybrid"])
def test_every_retrieval_mode_can_be_compared(mode):
    update = asyncio.run(RagAgent(fixture_retriever(mode=mode))({"alert": alert()}))
    assert update["retrieval"].mode == mode
    assert "Aucune preuve" in update["rag_summary"]


def test_query_puts_known_identifiers_before_the_title():
    state = {
        "alert": alert("Suspicious sign-in T1078"),
        "threat_indicators": ["CVE-2024-3400"],
        "graph_evidence": [graph_item("attack:T1110:TA0006")],
    }
    assert build_query(state) == "CVE-2024-3400 T1078 T1110 Suspicious sign-in T1078"


def test_long_title_is_cut_after_the_identifiers():
    state = {"alert": alert("x" * 5000), "threat_indicators": ["T1078"]}
    query = build_query(state)
    assert query.startswith("T1078 x")
    assert len(query) == MAX_QUERY_CHARS


def test_explicit_query_replaces_the_default():
    retriever = fixture_retriever()
    asyncio.run(RagAgent(retriever, query=" backups ")({"alert": alert()}))
    assert retriever.retrieve.await_args.kwargs["query"] == "backups"


def test_alert_without_searchable_text_is_refused():
    retriever = fixture_retriever()
    with pytest.raises(ValueError, match="no title or identifier"):
        asyncio.run(RagAgent(retriever)({"alert": alert(" ")}))
    retriever.retrieve.assert_not_awaited()


@pytest.mark.parametrize(
    "items",
    [
        [graph_item("g1"), graph_item("g1")],
        [graph_item(" ")],
        [graph_item("g1", " ")],
        [graph_item(f"g{i}") for i in range(6)],
    ],
)
def test_invalid_evidence_is_refused(items):
    with pytest.raises(ValueError, match="Invalid retrieval evidence"):
        asyncio.run(RagAgent(fixture_retriever(*items))({"alert": alert()}))


def test_failure_is_raised_and_logged_without_its_message(caplog):
    retriever = fixture_retriever()
    retriever.retrieve.side_effect = ConnectionError("private detail")
    with (
        caplog.at_level(logging.INFO, logger="app.agents.rag.agent"),
        pytest.raises(ConnectionError),
    ):
        asyncio.run(build_rag(RagAgent(retriever)).ainvoke({"alert": alert()}))
    assert "ConnectionError" in caplog.text
    assert "private detail" not in caplog.text


def test_timeout_ends_the_step():
    async def slow(*args, **kwargs):
        await asyncio.sleep(10)

    retriever = fixture_retriever()
    retriever.retrieve.side_effect = slow
    with pytest.raises(TimeoutError):
        asyncio.run(RagAgent(retriever, timeout_s=0.01)({"alert": alert()}))


@pytest.mark.parametrize(
    "options", [{"top_k": 0}, {"top_k": True}, {"top_k": 21}, {"timeout_s": 0}]
)
def test_bounds(options):
    with pytest.raises(ValueError):
        RagAgent(AsyncMock(), **options)
