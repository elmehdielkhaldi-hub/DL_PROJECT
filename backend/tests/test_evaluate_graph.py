"""Validate graph metrics with hand-calculated rankings."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from app.contracts import Evidence, RetrievalResult
from evaluate_graph import CASES, evaluate_case, load_cases, score, summarize


def test_recall_counts_unique_hits_inside_cutoff():
    row = score({"a", "b", "c"}, ["x", "a", "a", "y", "b", "c"])
    assert row["recall_at_5"] == 2 / 3
    assert row["missing_at_5"] == ["c"]
    assert row["rr"] == row["rr_at_5"] == 0.5


def test_macro_mean_and_six_sources():
    rows = [score(set("abcdef"), list("abcdef")), score({"x"}, [])]
    assert rows[1]["first_rank"] is None
    assert summarize(rows) == {
        "questions": 2,
        "recall_at_5": 5 / 12,
        "mrr": 0.5,
        "mrr_at_5": 0.5,
    }


def test_empty_reference_is_not_scorable():
    with pytest.raises(ValueError):
        score(set(), [])


def result(ids):
    return RetrievalResult(
        mode="graph",
        evidence=[Evidence(kind="graph", source_id=s, content=s) for s in ids],
    )


@pytest.mark.parametrize("hit", [True, False])
def test_search_past_five(hit):
    case = load_cases(CASES)[0]
    initial = list("abcde")
    last = case.expected_source_ids[0] if hit else "f"
    retriever = AsyncMock()
    retriever.retrieve.side_effect = [result(initial), result(initial + [last])]
    row = asyncio.run(evaluate_case(retriever, case))
    assert row["rr"] == (1 / 6 if hit else 0)
    assert row["recall_at_5"] == row["rr_at_5"] == 0
    assert [c.kwargs for c in retriever.retrieve.await_args_list] == [
        dict(query=case.query, top_k=k) for k in (5, 10)
    ]


def test_reject_changed_prefix():
    retriever = AsyncMock()
    retriever.retrieve.side_effect = [result("abcde"), result("bacde")]
    with pytest.raises(ValueError, match="Inconsistent"):
        asyncio.run(evaluate_case(retriever, load_cases(CASES)[0]))
