"""Check factual wording, attribution and serialization without Neo4j."""

import json

import pytest

from app.contracts import RetrievalResult
from app.rag.graph_evidence import (
    attack_evidence,
    graph_context,
    neighbor_evidence,
    shared_entity,
)


def test_multiple_entities_are_counts_with_examples():
    links = [
        shared_entity(kind, {"example_id": "7:2", "shared_count": n})
        for kind, n in [("user", 2), ("ip", 3), ("host", 1)]
    ]
    item = neighbor_evidence("7-42:1", "7-43:2", links)
    assert item.content == (
        "Les alertes 7-42:1 et 7-43:2 partagent 2 comptes (dont 7:2), "
        "3 IP anonymisées (dont 7:2) et la machine 7:2."
    )


def test_missing_catalog_names_keep_identifiers():
    row = dict(technique_id="T1595", technique=None, tactic_id="TA0043", tactic=None)
    item = attack_evidence("7-42:1", row, "tactic")
    assert item.source_id == "attack:T1595:TA0043"
    assert "technique T1595, rattachée à la tactique TA0043" in item.content
    assert "None" not in item.content


def test_context_preserves_order_and_quotes():
    row = dict(
        technique_id="T1595",
        technique="Active Scanning",
        mitigation_id="M1056",
        mitigation='Example "A"\nB',
    )
    item = attack_evidence("7-42:1", row, "mitigation")
    assert 'répertorie la mesure M1056 (Example "A" B)' in item.content
    other = neighbor_evidence("7-42:1", "7-43:2", ["la machine 7:2"])
    result = RetrievalResult(mode="graph", evidence=[item, other])
    assert json.loads(graph_context(result)) == [
        {"source_id": "attack:T1595:M1056", "content": item.content},
        {"source_id": "guide:alert:7-43:2", "content": other.content},
    ]


def test_context_empty_or_wrong_mode():
    assert graph_context(RetrievalResult(mode="graph")) == "[]"
    with pytest.raises(ValueError):
        graph_context(RetrievalResult(mode="vector"))
