"""Check the SOC contracts shared by the API and future components."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts import Alert, Assessment, Evidence

FIXTURE = Path(__file__).resolve().parents[2] / "datasets" / "demo" / "alerts.json"


def test_demo_alerts_match_the_api_contract() -> None:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))
    alerts = [Alert.model_validate(row) for row in rows]

    assert sorted(alert.id for alert in alerts) == ["demo-001", "demo-002"]
    assert all(alert.observed_at.utcoffset() is not None for alert in alerts)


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
