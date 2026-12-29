"""Check GraphRetriever without requiring a running database."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from neo4j.exceptions import ServiceUnavailable

from app.contracts import Alert
from app.rag.base import Retriever
from app.rag.graph import GraphRetriever

ALERT = Alert(
    id="7-42:101",
    observed_at="2024-01-01T00:00:00Z",
    source="GUIDE",
    title="Demo",
    severity="low",
    asset="demo",
)


def retrieve(driver, top_k=5):
    retriever: Retriever = GraphRetriever(driver)
    return asyncio.run(retriever.retrieve(ALERT, query="ignored text", top_k=top_k))


def test_rank_and_limit_across_queries():
    driver = MagicMock()
    tx = AsyncMock()
    technique = {"technique_id": "T1595", "technique": "Active Scanning"}
    user = dict(kind="user", shared_count=1, example_id="7:2")
    ip = dict(kind="ip", shared_count=1, example_id="7:3")
    rows = [
        [
            dict(related_alert="7-42:102", links=[ip, user], matches=0),
            dict(related_alert="7-42:100", links=[user], matches=0),
        ],
        [dict(technique, tactic_id=None, tactic=None)],
        [dict(technique, mitigation_id="M1056", mitigation="Pre-compromise")],
    ]
    tx.run.side_effect = [
        AsyncMock(data=AsyncMock(return_value=batch)) for batch in rows
    ]
    session = driver.session.return_value.__aenter__.return_value

    async def execute_read(fn, *args):
        return await fn(tx, *args)

    session.execute_read.side_effect = execute_read
    result = retrieve(driver, 3)
    assert result.mode == "graph"
    assert [e.source_id for e in result.evidence] == [
        "guide:alert:7-42:102",
        "attack:T1595",
        "attack:T1595:M1056",
    ]
    assert all(e.kind == "graph" for e in result.evidence)
    assert result.evidence[0].content == (
        "Les alertes 7-42:101 et 7-42:102 partagent le compte 7:2 et l’IP anonymisée 7:3."
    )
    assert "None" not in result.evidence[1].content
    assert [e.score for e in result.evidence] == [1, 1, 1]
    assert tx.run.await_count == 3
    for call in tx.run.await_args_list:
        assert call.kwargs["alert_id"] == ALERT.id
        assert call.kwargs["top_k"] == 3
        assert "ignored text" not in call.args[0]


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_invalid_limit_before_access(limit):
    driver = MagicMock()
    with pytest.raises(ValueError, match="top_k"):
        retrieve(driver, limit)
    driver.session.assert_not_called()


def test_empty_result_and_service_failure():
    driver = MagicMock()
    session = driver.session.return_value.__aenter__.return_value
    session.execute_read.return_value = {
        k: [] for k in ("neighbors", "technique", "mitigation")
    }
    assert retrieve(driver).evidence == []
    session.execute_read.side_effect = ServiceUnavailable("offline")
    with pytest.raises(ServiceUnavailable):
        retrieve(driver)
