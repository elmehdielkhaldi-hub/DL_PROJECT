"""Check the local threat intelligence catalog and its integrity control."""

import shutil

import pytest

from app.contracts import Evidence
from app.security.rag_integrity import DocumentRejected
from app.threat_intel import ThreatCatalog, find_indicators
from app.threat_intel.catalog import DATA
from scripts.build_threat_intel import build_attack, build_kev
from scripts.import_graph import KEV_VERSION


@pytest.fixture(scope="module")
def catalog():
    return ThreatCatalog.load()


def test_find_indicators_keeps_order_and_rejects_lookalikes():
    text = "t1078.004 then CVE-2021-44228, T1078.004 again and T1595."
    assert find_indicators(text) == ["T1078.004", "CVE-2021-44228", "T1595"]
    assert find_indicators("T10789 XT1078 CVE-21-1 T1078.0045 HOST1595") == []


def test_known_cve_is_cited(catalog):
    item = catalog.lookup("CVE-2021-44228")
    assert isinstance(item, Evidence)
    assert (item.kind, item.source_id) == ("threat_intel", "kev:CVE-2021-44228")
    for expected in ("Apache", "2021-12-10", "CWE-502", "rançongiciel est connue"):
        assert expected in item.content
    assert item.url.endswith("CVE-2021-44228")


def test_known_technique_is_cited(catalog):
    item = catalog.lookup("T1078.004")
    assert item.source_id == "ti:attack:T1078.004"
    assert "Cloud Accounts" in item.content
    assert item.url == "https://attack.mitre.org/techniques/T1078/004"


@pytest.mark.parametrize("key", ["T9999", "CVE-2026-99999", "", "groups"])
def test_unknown_indicator_returns_none(catalog, key):
    assert catalog.lookup(key) is None
    assert not catalog.is_ransomware_related(key)


@pytest.mark.parametrize("name", ["attack.json", "kev.json"])
def test_modified_source_is_rejected(tmp_path, name):
    root = tmp_path / "data"
    shutil.copytree(DATA, root)
    with (root / name).open("ab") as stream:
        stream.write(b" ")
    with pytest.raises(DocumentRejected, match="Modified"):
        ThreatCatalog.load(root)


def stix(kind, key, name, **extra):
    return {
        "id": f"{kind}--{key}",
        "type": kind,
        "name": name,
        "external_references": [
            {"source_name": "mitre-attack", "external_id": key, "url": f"u/{key}"}
        ],
        **extra,
    }


def uses(source, target, **extra):
    return {
        "id": f"relationship--{source}-{target}",
        "type": "relationship",
        "relationship_type": "uses",
        "source_ref": source,
        "target_ref": target,
        **extra,
    }


def test_build_attack_ignores_revoked_and_deprecated_objects():
    result = build_attack(
        [
            stix("attack-pattern", "T1", "One"),
            stix("attack-pattern", "T2", "Old", revoked=True),
            stix("intrusion-set", "G1", "Group"),
            stix("intrusion-set", "G2", "Old group", x_mitre_deprecated=True),
            stix("malware", "S1", "Malware"),
            stix("tool", "S2", "Tool"),
            uses("intrusion-set--G1", "attack-pattern--T1"),
            uses("intrusion-set--G2", "attack-pattern--T1"),
            uses("intrusion-set--G1", "attack-pattern--T2"),
            uses("malware--S1", "attack-pattern--T1", revoked=True),
            uses("tool--S2", "attack-pattern--T1"),
        ]
    )["techniques"]
    assert result == {
        "T1": {"name": "One", "url": "u/T1", "groups": ["Group (G1)"], "malware": []}
    }


def test_build_kev_rejects_duplicates_and_wrong_version():
    entry = {
        "cveID": "CVE-2026-1234",
        "vulnerabilityName": "Example",
        "vendorProject": "Demo",
        "product": "App",
        "dateAdded": "2026-01-01",
        "requiredAction": "Review",
        "knownRansomwareCampaignUse": "Unknown",
    }
    data = {"catalogVersion": KEV_VERSION, "count": 1, "vulnerabilities": [entry]}
    record = build_kev(data)["vulnerabilities"]["CVE-2026-1234"]
    assert record["ransomware"] is False and record["cwes"] == []
    with pytest.raises(ValueError, match="duplicate"):
        build_kev({**data, "count": 2, "vulnerabilities": [entry, entry]})
    with pytest.raises(ValueError, match="version"):
        build_kev({**data, "catalogVersion": "0"})
