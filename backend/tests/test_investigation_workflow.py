"""Exercise the complete Y6 workflow without external services."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.investigation import Investigation, InvestigationAgent
from app.agents.investigation.workflow import build_investigation
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.contracts import Assessment, Evidence, RetrievalResult
from app.inference.fake import FakeInferenceClient
from app.llmops.langfuse import generation, trace_investigation
from app.security.output_guard import OutputRefused
from app.threat_intel import ThreatCatalog
from demo_graph import demo_alert


def setup_graph(client=None, *, timeout_s=15):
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
        InvestigationAgent(client, timeout_s=timeout_s),
        driver=driver,
    )
    return graph, driver, session, retriever


def test_agent_deadline_marks_generation_timeout():
    async def slow(*args, **kwargs):
        with generation("Qwen/Qwen2.5-3B-Instruct"):
            await asyncio.sleep(2)

    graph, *_ = setup_graph(AsyncMock(generate=slow), timeout_s=0.02)

    async def run():
        async with trace_investigation("qwen"):
            await graph.ainvoke({"alert": demo_alert("7-42:101")})

    with patch("app.llmops.langfuse._export") as export, pytest.raises(TimeoutError):
        asyncio.run(run())
    statuses = {s["name"]: s["status"] for s in export.call_args.args[0]}
    for name in ("Investigation", "Qwen2.5-3B-Instruct"):
        assert statuses[name] == {"code": 2, "message": "timeout"}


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


def test_isolated_traces_and_private_state():
    graph, *_ = setup_graph()

    async def one():
        async with trace_investigation("preview") as trace_id:
            await graph.ainvoke({"alert": demo_alert("7-42:101")})
            return trace_id

    async def concurrent():
        return await asyncio.gather(one(), one())

    with patch("app.llmops.langfuse._export") as export:
        ids = asyncio.run(concurrent())
        asyncio.run(graph.ainvoke({"alert": demo_alert("7-42:101")}))
    assert len(set(ids)) == export.call_count == 2
    for call in export.call_args_list:
        spans = call.args[0]
        root = spans[0]
        assert root["traceId"] in ids
        assert {s["traceId"] for s in spans} == {root["traceId"]}
        assert [s["name"] for s in spans[1:]] == [
            "Knowledge Graph",
            "Threat Intelligence",
            "Timeline",
            "Investigation",
        ]
        assert all(s["parentSpanId"] == root["spanId"] for s in spans[1:])
        assert all(
            int(s["endTimeUnixNano"]) >= int(s["startTimeUnixNano"]) for s in spans
        )
        for private in ("7-42:", "Compte commun", "T1595", "Demo"):
            assert private not in json.dumps(spans)


def test_export_failure_preserves_result_and_agent_errors(caplog):
    graph, _, session, _ = setup_graph()

    async def run():
        async with trace_investigation("preview"):
            return await graph.ainvoke({"alert": demo_alert("7-42:101")})

    with patch(
        "app.llmops.langfuse._export", side_effect=OSError("private-key")
    ) as export:
        assert asyncio.run(run())["investigation"]
        session.run.side_effect = TimeoutError("private-detail")
        with pytest.raises(TimeoutError):
            asyncio.run(run())
    spans = export.call_args.args[0]
    assert spans[-1]["name"] == "Timeline"
    assert (
        spans[-1]["status"] == spans[0]["status"] == {"code": 2, "message": "timeout"}
    )
    assert "private-detail" not in json.dumps(spans)
    assert "private-key" not in caplog.text


def test_refusal_is_reported_without_model_text():
    graph, *_ = setup_graph(FakeInferenceClient("invalid-private-output"))

    async def run():
        async with trace_investigation("fake"):
            await graph.ainvoke({"alert": demo_alert("7-42:101")})

    with patch("app.llmops.langfuse._export") as export, pytest.raises(OutputRefused):
        asyncio.run(run())
    spans = export.call_args.args[0]
    assert spans[-1]["status"]["message"] == "refused"
    assert "invalid-private-output" not in json.dumps(spans)
