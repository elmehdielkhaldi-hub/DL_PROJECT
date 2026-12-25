"""Y6 local tests, no database or model required."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from app.agents.investigation import Investigation, InvestigationAgent
from app.contracts import Assessment, Evidence
from app.inference.fake import FakeInferenceClient
from app.security.output_guard import OutputRefused
from app.threat_intel import ThreatEvidence
from demo_graph import demo_alert


def sample():
    return {
        "alert": demo_alert("7-42:101"),
        "graph_evidence": [
            Evidence(
                kind="graph", source_id="guide:alert:7-42:102", content="Compte commun."
            )
        ],
        "threat_evidence": [
            ThreatEvidence(
                source_id="ti:attack:T1110",
                content="T1110 documentée.",
                url="https://attack.mitre.org/techniques/T1110/",
            )
        ],
        "first_seen": {
            "7-42:102": "2024-01-01T00:30:00+01:00",
            "unrelated": "2023-01-01T00:00:00Z",
        },
    }


def investigate(state, client=None):
    update = asyncio.run(InvestigationAgent(client)(state))
    assert set(update) == {"investigation"}
    return Investigation.model_validate_json(update["investigation"])


def fake(source):
    return FakeInferenceClient(
        Assessment(
            summary="T1110 à confirmer.",
            severity="low",
            evidence_ids=[source],
            recommendation="Vérifier.",
        ).model_dump_json()
    )


def test_sources_and_chronology():
    state = sample()
    report = investigate(state, fake("ti:attack:T1110"))
    assert [e.alert_id for e in report.timeline] == ["7-42:102", "7-42:101"]
    assert [f.text for f in report.facts] == ["Compte commun.", "T1110 documentée."]
    assert [f.evidence_ids for f in report.facts] == [
        ["guide:alert:7-42:102"],
        ["ti:attack:T1110"],
    ]
    assert report.hypotheses[0].text == "T1110 à confirmer."
    assert "investigation" not in state


@pytest.mark.parametrize("source", ["unknown", "guide:alert:7-42:102"])
def test_unsupported_citations(source):
    with pytest.raises(OutputRefused):
        investigate(sample(), fake(source))


def test_missing_dates_are_not_invented():
    state = sample()
    del state["first_seen"]
    result = investigate(state)
    assert len(result.timeline) == 1 and len(result.facts) == 2
    assert not result.hypotheses


def test_empty_sources_skip_model():
    client = AsyncMock()
    result = investigate({"alert": demo_alert("a")}, client)
    assert not result.facts and not result.hypotheses
    client.generate.assert_not_awaited()


def test_duplicate_source_rejected():
    state = sample()
    state["graph_evidence"] *= 2
    with pytest.raises(ValueError, match="Duplicate"):
        investigate(state)


def test_timestamp_requires_timezone():
    state = sample()
    state["first_seen"]["7-42:102"] = "2024-01-01T00:00:00"
    with pytest.raises(ValidationError):
        investigate(state)


@pytest.mark.parametrize(
    ("start", "end", "expected", "offset"),
    [
        ("2023-12-31T23:00Z", "2023-12-31T23:30Z", "before", -3600),
        ("2023-12-31T23:00Z", "2024-01-01T00:00Z", "overlap", -3600),
        ("2024-01-01T01:00+01:00", None, "overlap", 0),
        ("2024-01-01T00:15Z", "2024-01-01T01:00Z", "overlap", 900),
        ("2024-01-01T01:00Z", None, "after", 3600),
        ("2023-12-31T23:00Z", None, "unknown", -3600),
    ],
)
def test_intervals(start, end, expected, offset):
    state = sample()
    key = "7-42:102"
    state["first_seen"][key] = start
    state["last_seen"] = {"7-42:101": "2024-01-01T00:30Z"}
    if end:
        state["last_seen"][key] = end
    state["shared_links"] = {
        key: [dict(kind="user", shared_count=2, example_id="7:12")]
    }
    report = investigate(state)
    (link,) = report.correlations
    assert (link.relation, link.start_offset_s) == (expected, offset)
    assert link.evidence_ids == ["guide:alert:7-42:102"]
    assert link.links[0].shared_count == 2
    if not offset:
        assert report.timeline[0].alert_id == "7-42:101"


def test_unknown_start_keeps_source_without_temporal_claim():
    state = sample()
    state.pop("first_seen")
    (link,) = investigate(state).correlations
    assert link.relation == "unknown" and link.start_offset_s is None


def test_reversed_interval_is_rejected():
    state = sample()
    state["last_seen"] = {"7-42:102": "2023-12-31T22:00Z"}
    with pytest.raises(ValidationError, match="precedes"):
        investigate(state)


@pytest.mark.parametrize("neighbor", ["8-42:102", "7-42:101"])
def test_rejects_other_organization_or_self(neighbor):
    state = sample()
    state["graph_evidence"][0].source_id = f"guide:alert:{neighbor}"
    with pytest.raises(ValueError, match="neighbor"):
        investigate(state)


def test_rejects_other_organization_entity():
    state = sample()
    state["shared_links"] = {
        "7-42:102": [dict(kind="ip", shared_count=1, example_id="8:5")]
    }
    with pytest.raises(ValueError, match="organization"):
        investigate(state)
