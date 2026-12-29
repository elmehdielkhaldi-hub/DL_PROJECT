"""Explicit integration check against the frozen Y4 ranking and local Neo4j."""

import asyncio
import json

from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.knowledge_graph.workflow import build_knowledge_graph
from app.rag.graph import GraphRetriever
from demo_graph import demo_alert, local_driver
from evaluate_graph import REPORT


async def check_cases():
    cases = json.loads(REPORT.read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 15
    assert len({case["case_id"] for case in cases}) == 15
    retrieved = cited = total = 0
    async with local_driver() as driver:
        retriever = GraphRetriever(driver)
        for case in cases:
            node = KnowledgeGraphAgent(retriever, query=case["query"])
            alert = demo_alert(case["alert_id"])
            update = await build_knowledge_graph(node).ainvoke({"alert": alert})
            assert update["alert"] == alert
            evidence = update["graph_evidence"]
            assert [e.source_id for e in evidence] == case["top_5"], case["case_id"]
            assert update["graph_summary"] == "\n".join(
                f"[{e.source_id}] {e.content}" for e in evidence[:3]
            )
            expected = set(case["expected_source_ids"])
            assert any(e.source_id in expected for e in evidence[:3]), case["case_id"]
            total += len(expected)
            retrieved += len(expected.intersection(e.source_id for e in evidence))
            cited += len(expected.intersection(e.source_id for e in evidence[:3]))
    print(
        f"Y5: {len(cases)} rankings matched, {retrieved}/{total} retrieved, {cited}/{total} cited"
    )
    assert (retrieved, cited, total) == (32, 24, 37)


def test_agent_preserves_y4_rankings_and_citations():
    asyncio.run(check_cases())


def test_unknown_alert_returns_no_citations():
    async def lookup():
        async with local_driver() as driver:
            agent = KnowledgeGraphAgent(GraphRetriever(driver))
            return await build_knowledge_graph(agent).ainvoke(
                {"alert": demo_alert("absent")}
            )

    result = asyncio.run(lookup())
    assert result["graph_evidence"] == []
    assert (
        result["graph_summary"]
        == "Aucune relation trouvée dans le graphe pour cette alerte."
    )
