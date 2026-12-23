"""Offline checks for the CISA KEV and MITRE CWE join."""

from xml.etree import ElementTree

import pytest

from scripts.import_graph import CWE_VERSION, KEV_VERSION, build_kev


@pytest.fixture
def catalogs():
    root = ElementTree.fromstring(f"""
    <Catalog xmlns="urn:test" Version="{CWE_VERSION}">
      <Weaknesses><Weakness ID="1" Name="One"/><Weakness ID="3" Name="Unused"/></Weaknesses>
      <Groupings><Grouping ID="2" Name="Two"/></Groupings>
    </Catalog>""")
    entry = dict(
        vulnerabilityName="Example",
        vendorProject="Demo",
        product="App",
        dateAdded="2026-01-01",
        requiredAction="Review",
    )
    records = [
        dict(entry, cveID="CVE-2026-1234", cwes=["CWE-1", "CWE-1", "CWE-2"]),
        dict(entry, cveID="CVE-2026-1235"),
    ]
    return dict(catalogVersion=KEV_VERSION, count=2, vulnerabilities=records), root


def test_explicit_links_only(catalogs):
    nodes, edges = build_kev(*catalogs)
    assert len(nodes["CVE"]) == 2
    assert set(nodes["CWE"]) == {"CWE-1", "CWE-2"}
    assert nodes["CWE"]["CWE-2"]["kind"] == "Grouping"
    assert edges["HAS_WEAKNESS"] == {
        ("CVE-2026-1234", "CWE-1"),
        ("CVE-2026-1234", "CWE-2"),
    }


@pytest.mark.parametrize(
    "change", [{"cwes": ["CWE-9"]}, {"cveID": "bad"}, {"cveID": "CVE-2026-1234"}]
)
def test_bad_reference_or_id(catalogs, change):
    catalogs[0]["vulnerabilities"][1].update(change)
    with pytest.raises(ValueError):
        build_kev(*catalogs)
