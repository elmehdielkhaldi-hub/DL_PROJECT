"""Offline tests for the Enterprise ATT&CK projection."""

import pytest

from scripts import import_graph


def test_active_links_and_deduplication():
    def entity(kind, key, **extra):
        return dict(
            type=kind,
            id=key,
            name=key,
            external_references=[{"source_name": "mitre-attack", "external_id": key}],
            **extra,
        )

    def link(kind, start):
        return dict(
            type="relationship",
            relationship_type=kind,
            source_ref=start,
            target_ref="T1",
        )

    nodes, edges = import_graph.build_graph(
        [
            entity(
                "attack-pattern",
                "T1",
                kill_chain_phases=[
                    {"kill_chain_name": "mitre-attack", "phase_name": "test"}
                ],
            ),
            entity("x-mitre-tactic", "TA1", x_mitre_shortname="test"),
            entity("malware", "S1"),
            entity("course-of-action", "M1"),
            entity("malware", "S2", revoked=True),
            entity("malware", "S3", x_mitre_deprecated=True),
            link("uses", "S1"),
            link("uses", "S1"),
            link("uses", "S2"),
            link("uses", "S3"),
            link("uses", "M1"),
            link("mitigates", "M1"),
        ]
    )
    assert set(nodes["Malware"]) == {"S1"}
    assert edges == {
        "PART_OF": {("T1", "TA1")},
        "USES": {("S1", "T1")},
        "MITIGATES": {("M1", "T1")},
    }


def test_modified_file_rejected(tmp_path, monkeypatch):
    path = tmp_path / "catalog.json"
    path.write_bytes(b"{}")
    monkeypatch.setattr(import_graph, "FILE", path)
    with pytest.raises(ValueError, match="SHA-256"):
        import_graph.load_catalog()
