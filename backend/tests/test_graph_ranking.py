"""Check ranking independently of the local GUIDE database."""

import pytest

from app.contracts import Evidence
from app.rag.graph_ranking import preferences, rank_evidence


def item(name, matched=False):
    return Evidence(kind="graph", source_id=name, content=name), matched


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Quelles machines partagent cette IP ?", ["ip", "host"]),
        ("Quelle mesure de protection ?", ["mitigation"]),
        ("USER accounts and tactics", ["user", "technique"]),
        ("Une équipe disponible ?", []),
    ],
)
def test_preference_tokens(query, expected):
    assert preferences(query) == expected


def test_weighted_priority_and_stable_ties():
    groups = [[item("a"), item("b")], [item("t")], [item("m", True), item("n", True)]]
    result = rank_evidence(groups, 10)
    assert [e.source_id for e in result] == ["m", "a", "t", "n", "b"]
    assert [e.score for e in result] == [2, 1, 1, 1, 0.5]
    for k in (1, 2, 3, 5):
        assert rank_evidence([group[:k] for group in groups], k) == result[:k]
    assert groups[0][0][0].score is None


def test_missing_categories():
    assert rank_evidence([[], [], []], 5) == []
    assert [e.source_id for e in rank_evidence([[], [item("t")], []], 3)] == ["t"]
