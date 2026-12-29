"""Check the dataset rules on a tiny synthetic incident, without GUIDE itself."""

import pytest

pd = pytest.importorskip("pandas", reason="needs scripts/requirements-data.txt")


def test_description_hides_the_label_and_identifiers() -> None:
    from scripts.prepare_guide import describe

    rows = pd.DataFrame(
        {
            "AlertId": [987654, 987654],
            "Timestamp": ["2024-06-01T10:00:00.000Z", "2024-06-01T12:00:00.000Z"],
            "DetectorId": [7, 7],
            "AlertTitle": [6, 6],
            "Category": ["InitialAccess"] * 2,
            "MitreTechniques": ["T1078;T1110"] * 2,
            "EntityType": ["User", "Ip"],
            "EvidenceRole": ["Impacted", "Related"],
            "SuspicionLevel": [None, "Suspicious"],
            "LastVerdict": [None, None],
            "DeviceId": [None, None],
            "AccountSid": [123456, None],
            "IpAddress": [None, 654321],
            "IncidentGrade": ["TruePositive"] * 2,
        }
    )
    text = describe(rows)

    assert "Alerts: 1. Evidence items: 2. Duration: 2.0 hours." in text
    assert "MITRE techniques: T1078 x1, T1110 x1" in text
    assert "Distinct hosts: 0. Distinct users: 1. Distinct IPs: 1." in text
    for hidden in ("TruePositive", "987654", "123456", "654321"):
        assert hidden not in text


def test_splits_are_disjoint_and_balanced() -> None:
    from scripts.prepare_guide import KEY, LABELS, choose_splits

    def incidents(org: int, size: int) -> "pd.DataFrame":
        return pd.DataFrame(
            {
                "OrgId": org,
                "IncidentId": range(size),
                "IncidentGrade": [LABELS[i % 3] for i in range(size)],
            }
        )

    chosen = choose_splits(incidents(1, 9000), incidents(2, 900), seed=42)

    assert not chosen.duplicated(KEY).any()
    assert chosen["split"].value_counts().to_dict() == {
        "train": 6000,
        "val": 500,
        "test": 500,
        "smoke": 20,
    }
    train = chosen[chosen["split"] == "train"]
    assert set(train["IncidentGrade"].value_counts()) == {2000}
    assert set(chosen[chosen["split"] == "test"]["OrgId"]) == {2}
