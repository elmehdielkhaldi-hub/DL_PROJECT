"""Opt-in SOC API checks. Use real indexes, a temporary audit log and no LLM."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app import investigation_api as api
from app.main import app
from demo_graph import local_driver
from test_guide_api import ALERT, BASE, api_request


@pytest.mark.parametrize(
    "mode, kinds",
    [
        ("no_rag", set()),
        ("graph", {"graph"}),
        ("vector", {"vector"}),
        ("hybrid", {"vector", "graph"}),
    ],
)
def test_search_live(monkeypatch, tmp_path, mode, kinds):
    monkeypatch.delenv("INVESTIGATION_LANGFUSE", raising=False)
    gate = api.ReviewQueue(tmp_path / "audit.jsonl")
    monkeypatch.setattr(api, "_gate", lambda: gate)
    answer = json.dumps(
        {
            "summary": "Vérifier T1595.",
            "severity": "low",
            "recommendation": "Consulter les journaux.",
            "evidence_ids": ["ti:attack:T1595"],
        }
    )
    generate = AsyncMock(side_effect=['{"triage":"BenignPositive"}', answer])
    monkeypatch.setattr(api.LocalChatClient, "generate", generate)

    async def check():
        async with local_driver() as driver:
            monkeypatch.setattr(app.state, "guide_driver", driver, raising=False)
            monkeypatch.setattr(app.state, "qwen_lock", asyncio.Lock(), raising=False)
            return await api_request(
                f"{BASE}/{ALERT}/investigation?mode=soc&rag_mode={mode}", "POST"
            )

    status, data = asyncio.run(check())
    assert status == 200
    soc = data["soc"]
    assert soc["failures"] == {}
    assert soc["requested_rag"] == soc["rag_mode"] == mode
    hits = soc["rag_evidence"]
    assert len(hits) == (5 if kinds else 0)
    assert {row["kind"] for row in hits} == kinds
    assert [row["source_id"] for row in hits] == soc["rag_sources"]
    sources = [row["source_id"] for row in hits if row["kind"] == "vector"]
    assert all(data["source_urls"][key].startswith("https://") for key in sources)
    assert len(data["report"]["timeline"]) == 4
    assert data["hypothesis_status"] == "accepted"
    prompt = generate.call_args.args[0]
    assert [key for key in sources if key in prompt] == sources[:2]
