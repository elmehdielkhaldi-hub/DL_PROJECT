"""Y6.6 metrics must keep failures and distinguish availability from relevance."""

import asyncio
from unittest.mock import AsyncMock

import pytest

import evaluate_investigation as evaluation
from app.security.output_guard import OutputRefused

CASE = {"case_id": "x", "alert_id": "1-2:3", "expected_source_ids": ["a", "b"]}


@pytest.mark.parametrize(
    "response,total,available,target,valid",
    [
        ('{"evidence_ids":["a","a","other"]}', 2, 2, 1, True),
        ('{"evidence_ids":["a","b"]}', 2, 1, 1, False),
        ('{"evidence_ids":[]}', 0, 0, 0, False),
        ('{"evidence_ids":"a"}', 0, 0, 0, False),
        ("invalid", 0, 0, 0, False),
        (None, 0, 0, 0, False),
    ],
)
def test_metrics(response, total, available, target, valid):
    row = {
        "response": response,
        "status": "refused",
        "seconds": 1,
        "context": {"facts": [{"evidence_ids": ["a"]}, {"evidence_ids": ["other"]}]},
    }
    result = evaluation.metrics(CASE, row)
    assert result["status"] == "refused"
    assert result["retrieved_targets"] == 1
    assert result["citations"] == total
    assert result["available_citations"] == available
    assert result["target_citations"] == target
    assert result["all_citations_available"] is valid


@pytest.mark.parametrize(
    "exc,status", [(OutputRefused("no"), "refused"), (TimeoutError(), "error")]
)
def test_failures(monkeypatch, exc, status):
    runner = AsyncMock(side_effect=exc)
    monkeypatch.setattr(evaluation, "run", runner)
    row = asyncio.run(evaluation.evaluate(CASE, {"model": evaluation.MODEL}))
    assert row["status"] == status
    assert runner.await_count == 1
    assert runner.await_args.kwargs["mode"] == "qwen"
