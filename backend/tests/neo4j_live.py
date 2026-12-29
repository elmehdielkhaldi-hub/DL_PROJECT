"""Opt-in read-only checks for the local GUIDE v1 + ATT&CK 20.1 graph.

Run explicitly with python -m pytest backend/tests/neo4j_live.py -q.
"""

import asyncio
import json

import pytest

from app.rag.graph import GraphRetriever
from app.rag.graph_evidence import graph_context
from demo_graph import demo_alert, local_driver

REFERENCE = "14-21517:670874"
LARGE = "0-130:1001559"


async def check_graph():
    async with (
        local_driver() as driver,
        driver.session(database="neo4j", default_access_mode="READ") as session,
    ):
        records = await session.run("""
        MATCH (a:Alert)
        OPTIONAL MATCH (i:Incident)-[r:CONTAINS]->(a)
        WITH a, count(r) AS parents,
             count(CASE WHEN i.split='train' AND i.id=a.uid AND i.org_id=a.org_id
                        AND a.version='guide_v1' THEN 1 END) AS valid
        RETURN count(a), count(DISTINCT a.id), count(DISTINCT a.uid),
               sum(CASE WHEN parents=1 AND valid=1 THEN 0 ELSE 1 END)
        """)
        assert tuple(await records.single(strict=True)) == (20159, 20159, 6000, 0)
        records = await session.run("""
        MATCH (a:Alert)-[r:INVOLVES]->(e)
        RETURN count(r), count(CASE WHEN (e:User OR e:IP OR e:Host)
            AND e.org_id=a.org_id THEN 1 END)
        """)
        assert tuple(await records.single(strict=True)) == (48298, 48298)


def test_train_and_organization_boundaries():
    asyncio.run(check_graph())


async def check_results(alert_id, query, expected_first):
    async with local_driver() as driver:
        retriever = GraphRetriever(driver)
        alert = demo_alert(alert_id)
        baseline = await retriever.retrieve(alert, query=query, top_k=10)
        items = baseline.evidence
        ids = [item.source_id for item in items]
        assert len(ids) == len(set(ids)) <= 10
        if alert_id == "absent":
            assert ids == []
        else:
            assert len(ids) >= 5 and ids[0] == expected_first
        if alert_id == REFERENCE:
            assert set(ids) == {
                "guide:alert:14-106875:671277",
                "guide:alert:14-1799:1158867",
                "guide:alert:14-56624:672750",
                "guide:alert:14-50633:1151559",
                "attack:T1595:TA0043",
                "attack:T1595:M1056",
            }
        for k in (1, 3, 5, 10):
            result = await retriever.retrieve(alert, query=query, top_k=k)
            assert result.mode == "graph" and result.evidence == items[:k]
            assert json.loads(graph_context(result)) == [
                {"source_id": e.source_id, "content": e.content} for e in items[:k]
            ]
        return items


@pytest.mark.parametrize(
    ("alert_id", "query", "expected_first"),
    [
        (REFERENCE, "", "guide:alert:14-106875:671277"),
        (REFERENCE, "compte", "guide:alert:14-106875:671277"),
        (REFERENCE, "IP", "guide:alert:14-106875:671277"),
        (REFERENCE, "Quelle machine est commune ?", "guide:alert:14-1799:1158867"),
        (REFERENCE, "Quelle tactique ?", "attack:T1595:TA0043"),
        (REFERENCE, "Quelles mesures de protection ?", "attack:T1595:M1056"),
        (LARGE, "", "guide:alert:0-130:1025600"),
        ("absent", "", None),
    ],
)
def test_live_ranking(alert_id, query, expected_first):
    items = asyncio.run(check_results(alert_id, query, expected_first))
    if query:
        assert items[0].score == 2
    if alert_id == REFERENCE and not query:
        assert "compte 14:36 et l’IP anonymisée 14:345" in items[0].content


async def check_sample():
    async with (
        local_driver() as driver,
        driver.session(database="neo4j", default_access_mode="READ") as session,
    ):
        records = await session.run("MATCH (a:Alert) RETURN a.id AS id ORDER BY id")
        ids = await records.value("id")
        assert len(ids) == 20159
        retriever = GraphRetriever(driver)
        sample = ids[::400]
        evidence_count = empty = 0
        for alert_id in sample:
            result = await retriever.retrieve(demo_alert(alert_id), query="", top_k=5)
            sources = [e.source_id for e in result.evidence]
            assert len(sources) == len(set(sources)) <= 5
            assert all(
                e.kind == "graph" and e.content.strip() and e.score > 0
                for e in result.evidence
            )
            assert all(
                a.score >= b.score for a, b in zip(result.evidence, result.evidence[1:])
            )
            records = await session.run(
                """
            MATCH (a:Alert {id:$id})
            CALL (a) {
              MATCH (a)-[:INVOLVES]->(e)<-[:INVOLVES]-(b:Alert)
              WHERE a<>b AND a.org_id=b.org_id AND e.org_id=a.org_id
              RETURN 'guide:alert:'+b.id AS source
              UNION
              MATCH (a)-[:USES]->(t:Technique)
              OPTIONAL MATCH (t)-[:PART_OF]->(ta:Tactic)
              RETURN 'attack:'+t.id+coalesce(':'+ta.id,'') AS source
              UNION
              MATCH (a)-[:USES]->(t:Technique)<-[:MITIGATES]-(m:Mitigation)
              RETURN 'attack:'+t.id+':'+m.id AS source
            }
            RETURN DISTINCT source
            """,
                id=alert_id,
            )
            available = set(await records.value("source"))
            assert set(sources) <= available
            assert len(sources) == min(5, len(available))
            evidence_count += len(sources)
            empty += int(not sources)
        print(
            f"Sample: {len(sample)} alerts, {evidence_count} verified results, {empty} empty."
        )


def test_top_five_sources_exist_on_sample():
    asyncio.run(check_sample())
