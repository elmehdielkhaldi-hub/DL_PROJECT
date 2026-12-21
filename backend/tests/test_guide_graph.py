"""Check GUIDE graph isolation and aggregation with synthetic evidence."""

import pytest

from scripts.guide_graph import project


def evidence(**changes):
    row = dict(
        uid="7-1",
        OrgId="7",
        AlertId="10",
        split="train",
        Timestamp="2024-01-02T00:00:00Z",
        Category="Example",
        DetectorId="5",
        AlertTitle="6",
        MitreTechniques="T1078; T1078;T1110.001",
        AccountSid="12",
        IpAddress="",
        DeviceId="",
        DeviceName="34",
        EvidenceRole="Related",
    )
    return row | changes


def test_aggregate_alert_and_keep_roles():
    nodes, roles = project(
        [
            evidence(),
            evidence(EvidenceRole="Impacted", Timestamp="2024-01-01T00:00:00Z"),
        ]
    )
    alert = nodes["Alert"]["7-1:10"]
    assert alert["first_seen"] < alert["last_seen"]
    assert alert["technique_ids"] == ["T1078", "T1110.001"]
    assert roles["User"]["7-1:10", "7:12"] == {"Related", "Impacted"}
    assert not nodes["Host"]


def test_incident_and_org_boundaries():
    nodes, _ = project(
        [evidence(), evidence(uid="7-2"), evidence(uid="8-1", OrgId="8")]
    )
    assert set(nodes["Alert"]) == {"7-1:10", "7-2:10", "8-1:10"}
    assert set(nodes["User"]) == {"7:12", "8:12"}


def test_only_train_and_no_entity():
    nodes, roles = project(
        [evidence(AccountSid="")]
        + [evidence(split=s) for s in ("val", "test", "smoke")]
    )
    assert len(nodes["Alert"]) == 1 and not nodes["User"] and not roles["User"]


def test_bad_code():
    with pytest.raises(ValueError, match="technique"):
        project([evidence(MitreTechniques="bad")])
