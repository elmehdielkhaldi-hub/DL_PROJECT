"""Check the SOC contracts shared by the API and future components."""

import asyncio
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from starlette.types import Message

from app.contracts import Alert, Assessment, Evidence
from app.main import app

FIXTURE = Path(__file__).resolve().parents[2] / "datasets" / "demo" / "alerts.json"


def test_demo_alerts_match_the_api_contract() -> None:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    alerts = [Alert.model_validate(row) for row in rows]

    assert sorted(alert.id for alert in alerts) == ["demo-001", "demo-002"]
    assert all(alert.observed_at.utcoffset() is not None for alert in alerts)


def test_alerts_endpoint_preserves_the_frontend_json_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    connection = MagicMock()
    cursor = (
        connection.__enter__.return_value.cursor.return_value.__enter__.return_value
    )
    cursor.fetchall.return_value = [
        Alert.model_validate(row).model_dump() for row in rows
    ]
    monkeypatch.setattr("app.main.connect", lambda: connection)
    messages: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        messages.append(message)

    # Exercise FastAPI's ASGI routing and response serialization without a database.
    asyncio.run(
        app(
            {
                "type": "http",
                "method": "GET",
                "path": "/api/alerts",
                "headers": [],
                "query_string": b"",
            },
            receive,
            send,
        )
    )

    assert messages[0]["status"] == 200
    assert json.loads(messages[1]["body"]) == rows


def test_evidence_rejects_an_unknown_retrieval_kind() -> None:
    with pytest.raises(ValidationError, match="kind"):
        Evidence.model_validate(
            {"source_id": "demo-source", "kind": "unknown", "content": "Demo evidence"}
        )


def test_assessments_have_independent_evidence_lists() -> None:
    data = {
        "summary": "Review the alert",
        "severity": "low",
        "recommendation": "Review logs",
    }
    first = Assessment.model_validate(data)
    second = Assessment.model_validate(data)

    first.evidence_ids.append("demo-source")

    assert second.evidence_ids == []
