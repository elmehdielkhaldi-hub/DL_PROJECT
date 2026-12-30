"""Opt-in checks on the local GUIDE train graph, run explicitly with pytest."""

import asyncio
from unittest.mock import AsyncMock

from app.inference.local_chat import LocalChatClient
from app.main import app
from demo_graph import local_driver
from test_guide_api import ALERT, BASE, GRAPH, api_request, get


def test_guide_http_graph(monkeypatch):
    async def check():
        async with local_driver() as driver:
            monkeypatch.setattr(app.state, "guide_driver", driver, raising=False)
            status, alerts = await get(f"{BASE}?prefix={ALERT}&limit=1")
            assert status == 200 and alerts[0]["id"] == ALERT
            assert alerts[0]["org_id"] == "14"
            assert alerts[0]["incident_id"] == "14-21517"
            assert (await get(BASE + "/999999-999999:999999/graph"))[0] == 404
            status, graph = await get(GRAPH)
            assert status == 200 and graph["root"] == f"Alert:{ALERT}"
            ids = {node["id"] for node in graph["nodes"]}
            assert {
                "Incident:14-21517",
                "Technique:T1595",
                "Tactic:TA0043",
                "Mitigation:M1056",
                "Alert:14-106875:671277",
            } <= ids
            assert all(
                e["source"] in ids and e["target"] in ids for e in graph["edges"]
            )
            assert all(
                n["label"].startswith("14-")
                for n in graph["nodes"]
                if n["kind"] == "Alert"
            )
            assert {e["kind"] for e in graph["edges"]} == {
                "CONTAINS",
                "INVOLVES",
                "USES",
                "PART_OF",
                "MITIGATES",
            }
            large = BASE + "/0-130:1001559/graph"
            _, full = await get(large)
            assert 30 <= len(full["nodes"]) <= 40
            _, small = await get(large + "?max_nodes=10")
            assert len(small["nodes"]) == 10 and small["truncated"]
            assert small == (await get(large + "?max_nodes=10"))[1]

    asyncio.run(check())


def test_refused_hypothesis_preserves_real_guide_report(monkeypatch):
    async def check():
        async with local_driver() as driver:
            monkeypatch.setattr(app.state, "guide_driver", driver, raising=False)
            monkeypatch.setattr(app.state, "qwen_lock", asyncio.Lock(), raising=False)
            monkeypatch.delenv("INVESTIGATION_LANGFUSE", raising=False)
            generate = AsyncMock(return_value="invalid response")
            monkeypatch.setattr(LocalChatClient, "generate", generate)
            url = f"{BASE}/{ALERT}/investigation"
            status, facts = await api_request(url, "POST")
            assert status == 200
            report = facts["report"]
            assert len(report["timeline"]) == 4
            assert len(report["correlations"]) == 3
            assert len(report["facts"]) == 6
            assert not report["hypotheses"]
            status, blocked = await api_request(url + "?mode=qwen", "POST")
            generate.assert_awaited_once()
            assert status == 200 and blocked["hypothesis_status"] == "refused"
            assert blocked["report"] == report

    asyncio.run(check())
