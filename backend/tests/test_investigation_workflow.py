"""Exercise the complete Y6 workflow without external services."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.agents.investigation import Investigation, InvestigationAgent
from app.agents.investigation.workflow import build_investigation
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.contracts import Assessment, Evidence, RetrievalResult
from app.inference.fake import FakeInferenceClient
from app.security.output_guard import OutputRefused
from app.threat_intel import ThreatCatalog
from demo_graph import demo_alert


def setup_graph(client=None):
    driver = MagicMock()
    session = driver.session.return_value.__aenter__.return_value
    session.run = AsyncMock()
    session.run.return_value.data = AsyncMock(
        return_value=[
            {
                "id": "7-42:102",
                "stamp": "2023-12-31T20:00Z",
                "last_seen": "2023-12-31T22:00Z",
                "links": [{"kind": "user", "shared_count": 1, "example_id": "7:36"}],
            }
        ]
    )
    retriever = AsyncMock()
    retriever.retrieve.return_value = RetrievalResult(
        mode="graph",
        evidence=[
            Evidence(
                kind="graph", source_id="guide:alert:7-42:102", content="Compte commun."
            ),
            Evidence(kind="graph", source_id="attack:T1595:TA0043", content="T1595"),
        ],
    )
    graph = build_investigation(
        KnowledgeGraphAgent(retriever),
        ThreatIntelligenceAgent(ThreatCatalog.load()),
        InvestigationAgent(client),
        driver=driver,
    )
    return graph, driver, session, retriever


def test_steps_merge_state_and_keep_evidence():
    graph, driver, session, retriever = setup_graph()
    initial = {
        "alert": demo_alert("7-42:101"),
        "threat_indicators": ["T9999"],
        "last_seen": {"7-42:101": "2024-01-01T01:00Z"},
        "retrieval": RetrievalResult(mode="vector"),
    }

    async def stream():
        return [
            item
            async for item in graph.astream(initial, stream_mode=["updates", "values"])
        ]

    events = asyncio.run(stream())
    assert [name for kind, data in events if kind == "updates" for name in data] == [
        "knowledge_graph",
        "threat_intelligence",
        "timeline",
        "investigate",
    ]
    final = events[-1][1]
    assert final["alert"] == initial["alert"]
    assert final["retrieval"] == initial["retrieval"]
    assert final["threat_unknown"] == ["T9999"]
    report = Investigation.model_validate_json(final["investigation"])
    assert report.correlations[0].relation == "before"
    assert report.timeline[-1].last_seen.hour == 1
    assert [f.evidence_ids[0] for f in report.facts] == [
        "guide:alert:7-42:102",
        "attack:T1595:TA0043",
        "ti:attack:T1595",
    ]
    assert not report.hypotheses
    driver.session.assert_called_once_with(database="neo4j", default_access_mode="READ")
    assert session.run.await_args.kwargs == {"anchor": "7-42:101", "ids": ["7-42:102"]}
    retriever.retrieve.assert_awaited_once()

    retriever.retrieve.return_value = RetrievalResult(mode="graph")
    second = asyncio.run(graph.ainvoke({"alert": demo_alert("7-42:103")}))
    assert not second["shared_links"] and not second["last_seen"]
    assert not second["threat_unknown"]
    assert not Investigation.model_validate_json(second["investigation"]).facts
    session.run.assert_awaited_once()


@pytest.mark.parametrize("failure", ["missing", "timeout"])
def test_lookup_failure_stops_before_inference(failure):
    client = AsyncMock()
    graph, _, session, _ = setup_graph(client)
    session.run.return_value.data.return_value = []
    if failure == "timeout":
        session.run.side_effect = TimeoutError
    with pytest.raises(TimeoutError if failure == "timeout" else ValueError):
        asyncio.run(graph.ainvoke({"alert": demo_alert("7-42:101")}))
    client.generate.assert_not_awaited()


def test_guard_rejects_invented_citation_inside_graph():
    raw = Assessment(
        summary="Possible.",
        severity="low",
        evidence_ids=["unknown"],
        recommendation="Vérifier.",
    )
    graph, _, _, _ = setup_graph(FakeInferenceClient(raw.model_dump_json()))
    with pytest.raises(OutputRefused):
        asyncio.run(graph.ainvoke({"alert": demo_alert("7-42:101")}))
