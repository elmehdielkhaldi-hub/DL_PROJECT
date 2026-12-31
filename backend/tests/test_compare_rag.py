"""Check the comparison without GUIDE, a database or a model."""

import asyncio
from collections import Counter
from unittest.mock import AsyncMock

import pytest

from app.contracts import Evidence, RetrievalResult
from scripts import compare_rag, rag_comparison_cases


def row(group, *retrieved, expected):
    return {
        "group": group,
        "retrieved": list(retrieved),
        **compare_rag.score(expected, list(retrieved)),
    }


def test_frozen_cases_cover_three_separate_groups():
    cases = compare_rag.load_cases(rag_comparison_cases.OUTPUT)
    assert Counter(case.group for case in cases) == {
        "graph": 15,
        "documents": 12,
        "both": 12,
    }
    assert len({case.alert_id.split("-")[0] for case in cases}) == len(cases)
    for case in cases:
        kinds = {key.startswith("vector:") for key in case.expected_source_ids}
        assert (
            kinds
            == {
                "graph": {False},
                "documents": {True},
                "both": {True, False},
            }[case.group]
        )


def test_shared_cases_name_one_technique_for_both_sources():
    cases = compare_rag.load_cases(rag_comparison_cases.OUTPUT)
    seen = set()
    for case in (case for case in cases if case.group == "both"):
        *graph, page = case.expected_source_ids
        technique = graph[0].split(":")[1]
        assert all(key.startswith(f"attack:{technique}:") for key in graph)
        assert page == rag_comparison_cases.document_id(technique)
        assert technique in case.query
        assert technique not in seen
        seen.add(technique)


def test_passages_are_scored_by_document():
    passage = Evidence(
        source_id="vector:mitre-t1078:000150", kind="vector", content="x"
    )
    link = Evidence(source_id="attack:T1078:TA0001", kind="graph", content="x")
    assert compare_rag.source_key(passage) == "vector:mitre-t1078"
    assert compare_rag.source_key(link) == "attack:T1078:TA0001"


def test_repeated_pages_do_not_improve_the_score():
    expected = ["vector:a", "attack:T1:M1"]
    result = compare_rag.score(expected, ["x", "vector:a", "vector:a"])
    assert result == {"recall_at_5": 0.5, "rr_at_5": 0.5, "all_sources_found": False}


def test_sources_after_the_fifth_rank_do_not_count():
    result = compare_rag.score(["a"], ["1", "2", "3", "4", "5", "a"])
    assert result == {"recall_at_5": 0.0, "rr_at_5": 0.0, "all_sources_found": False}


def test_report_keeps_groups_apart_and_does_not_score_no_rag():
    rows = [
        row("graph", "a", expected=["a"]),
        row("documents", "b", expected=["vector:a"]),
        row("both", "vector:a", "a", expected=["a", "vector:a"]),
    ]
    empty = [{"group": "graph", "retrieved": []}]
    report = compare_rag.build_report({"no_rag": empty, "hybrid": rows})
    assert report["summary"]["no_rag"] == {"questions": 1, "evidence": 0}
    hybrid = report["summary"]["hybrid"]
    assert hybrid["graph"]["recall_at_5"] == 1.0
    assert hybrid["documents"]["recall_at_5"] == 0.0
    assert hybrid["both"]["all_sources_found"] == 1
    assert hybrid["all"]["questions"] == 3


def test_no_rag_with_evidence_is_refused():
    with pytest.raises(ValueError, match="No-RAG"):
        compare_rag.build_report({"no_rag": [{"retrieved": ["a"]}]})


def test_wrong_mode_stops_the_run():
    retriever = AsyncMock()
    retriever.retrieve.return_value = RetrievalResult(mode="graph", evidence=[])
    cases = compare_rag.load_cases(rag_comparison_cases.OUTPUT)[:1]
    with pytest.raises(ValueError, match="Invalid vector result"):
        asyncio.run(compare_rag.run_mode("vector", retriever, cases))


def test_duplicate_cases_are_refused(tmp_path):
    line = rag_comparison_cases.OUTPUT.read_text(encoding="utf-8").splitlines()[0]
    path = tmp_path / "cases.jsonl"
    path.write_text(f"{line}\n{line}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        compare_rag.load_cases(path)
