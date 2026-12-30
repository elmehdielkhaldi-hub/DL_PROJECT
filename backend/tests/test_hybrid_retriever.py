"""Verify the hybrid fusion without ChromaDB, Neo4j or a model."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from app.contracts import Evidence, RetrievalResult
from app.rag.hybrid import HybridRetriever
from app.rag.vector.corpus import VectorCorpus
from app.rag.vector.lexical import LexicalIndex
from app.rag.vector.ranking import DocumentRetriever
from demo_graph import demo_alert

ALERT = demo_alert("7-42:101")


def source(kind, *ids, scores=None):
    """Return a retriever whose ranking and scores are fixed."""
    items = [
        Evidence(source_id=key, kind=kind, content=f"Text {key}", score=score)
        for key, score in zip(ids, scores or [None] * len(ids), strict=True)
    ]
    retriever = AsyncMock()
    retriever.retrieve.return_value = RetrievalResult(mode=kind, evidence=items)
    return retriever


def search(vector, graph, *, top_k=5, query="valid accounts", **options):
    hybrid = HybridRetriever(vector, graph, **options)
    return asyncio.run(hybrid.retrieve(ALERT, query=query, top_k=top_k))


def test_fusion_uses_ranks_and_keeps_provenance():
    # The graph scores are far larger, yet both first ranks weigh the same.
    vector = source("vector", "vector:a:000000", "vector:b:000000", scores=[0.9, 0.8])
    graph = source("graph", "attack:T1078", "guide:alert:7-1:1", scores=[200, 100])
    result = search(vector, graph)

    assert result.mode == "hybrid"
    assert [(item.source_id, item.kind) for item in result.evidence] == [
        ("attack:T1078", "graph"),
        ("vector:a:000000", "vector"),
        ("guide:alert:7-1:1", "graph"),
        ("vector:b:000000", "vector"),
    ]
    assert [item.score for item in result.evidence] == pytest.approx(
        [1 / 61, 1 / 61, 1 / 62, 1 / 62]
    )
    assert result.evidence[1].content == "Text vector:a:000000"


def test_passages_of_one_document_count_once():
    vector = source("vector", "vector:a:000150", "vector:a:000000", "vector:b:000000")
    result = search(vector, source("graph"))

    # Document b moves up to the second rank.
    assert [item.source_id for item in result.evidence] == [
        "vector:a:000150",
        "vector:b:000000",
    ]
    assert result.evidence[1].score == pytest.approx(1 / 62)


def test_graph_sources_with_a_common_prefix_stay_distinct():
    graph = source("graph", "attack:T1078:TA0001", "attack:T1078:M1036")
    assert len(search(source("vector"), graph).evidence) == 2


def test_both_sources_get_the_same_request_and_top_k_limits_the_fusion():
    vector = source("vector", "vector:a:000000", "vector:b:000000")
    graph = source("graph", "g1", "g2")
    result = search(vector, graph, top_k=1, query="  valid accounts ", candidates=10)

    assert len(result.evidence) == 1
    for retriever in (vector, graph):
        retriever.retrieve.assert_awaited_once_with(
            ALERT, query="valid accounts", top_k=10
        )


@pytest.mark.parametrize(
    ("vector_ids", "graph_ids", "expected"),
    [
        ([], [], []),
        ([], ["g1"], ["g1"]),
        (["vector:a:000000"], [], ["vector:a:000000"]),
    ],
)
def test_a_source_without_matches_is_allowed(vector_ids, graph_ids, expected):
    result = search(source("vector", *vector_ids), source("graph", *graph_ids))
    assert [item.source_id for item in result.evidence] == expected


@pytest.mark.parametrize("failing", ["vector", "graph"])
def test_a_failing_source_is_never_hidden(failing):
    sources = {"vector": source("vector", "v"), "graph": source("graph", "g")}
    sources[failing].retrieve.side_effect = ConnectionError("offline")
    with pytest.raises(ConnectionError):
        search(sources["vector"], sources["graph"])


def test_swapped_retrievers_are_rejected():
    with pytest.raises(ValueError, match="Expected vector evidence"):
        search(source("graph", "g"), source("vector", "v"))


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"query": "  "}, "Query"),
        ({"top_k": 0}, "top_k must be positive"),
        ({"top_k": 6, "candidates": 5}, "exceeds the candidates"),
        ({"candidates": 0}, "candidates"),
        ({"candidates": True}, "candidates"),
    ],
)
def test_invalid_requests_never_reach_the_sources(options, message):
    vector, graph = source("vector"), source("graph")
    with pytest.raises(ValueError, match=message):
        search(vector, graph, **options)
    vector.retrieve.assert_not_awaited()
    graph.retrieve.assert_not_awaited()


def test_fusion_accepts_the_real_document_retriever(tmp_path):
    corpus = VectorCorpus.model_validate(
        {
            "version": "fixture-v1",
            "documents": [
                {
                    "id": f"mitre-{key}",
                    "title": title,
                    "source_url": "https://example.org/",
                    "text": title,
                }
                for key, title in (("t1078", "Valid Accounts"), ("t1490", "Recovery"))
            ],
        }
    )
    lexical = LexicalIndex(tmp_path, corpus, "fixture")
    lexical.build()
    result = search(DocumentRetriever(lexical), source("graph", "guide:alert:7-1:1"))

    assert [item.source_id for item in result.evidence] == [
        "guide:alert:7-1:1",
        "vector:mitre-t1078:000000",
    ]
    assert "Source: https://example.org/" in result.evidence[1].content
