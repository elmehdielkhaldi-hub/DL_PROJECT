"""Fuse documentary and graph evidence behind the shared retrieval interface."""

import asyncio

from app.contracts import Alert, Evidence, RetrievalMode, RetrievalResult
from app.rag.base import Retriever
from app.rag.vector.ranking import fuse
from app.rag.vector.retriever import validate_query


def _source(item: Evidence) -> str:
    """Group the overlapping passages of one document, keep graph sources as is."""
    if item.kind == "vector":
        return item.source_id.rpartition(":")[0] or item.source_id
    return item.source_id


def _first_per_source(evidence: list[Evidence]) -> list[Evidence]:
    """Count each source once per ranking, at its best position."""
    best: dict[str, Evidence] = {}
    for item in evidence:
        best.setdefault(_source(item), item)
    return list(best.values())


class HybridRetriever:
    """Combine one vector and one graph retriever with Reciprocal Rank Fusion.

    Vector similarities and graph priorities use different scales, so only the
    ranks are compared. The caller owns both retrievers and their connections.
    """

    def __init__(
        self, vector: Retriever, graph: Retriever, *, candidates: int = 25
    ) -> None:
        if type(candidates) is not int or candidates < 1:
            raise ValueError("candidates must be a positive integer")
        self._vector = vector
        self._graph = graph
        self._candidates = candidates

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        """Search both sources concurrently and return the best fused evidence.

        A source without matches is allowed. A failing source raises, so a partial
        answer can never be mistaken for a complete Hybrid RAG result.
        """
        query = validate_query(query, top_k)
        if top_k > self._candidates:
            raise ValueError("top_k exceeds the candidates read from each source")
        rankings = await asyncio.gather(
            self._search(self._vector, "vector", alert, query),
            self._search(self._graph, "graph", alert, query),
        )
        return RetrievalResult(mode="hybrid", evidence=fuse(*rankings)[:top_k])

    async def _search(
        self, retriever: Retriever, mode: RetrievalMode, alert: Alert, query: str
    ) -> list[Evidence]:
        result = await retriever.retrieve(alert, query=query, top_k=self._candidates)
        if result.mode != mode:
            raise ValueError(f"Expected {mode} evidence, received {result.mode}")
        return _first_per_source(result.evidence)
