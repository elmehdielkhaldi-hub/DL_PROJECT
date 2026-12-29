"""Adapt Chroma searches to the shared asynchronous SOC retrieval interface."""

import asyncio

from app.contracts import Alert, RetrievalResult
from app.rag.vector.chroma import VectorCollection
from app.rag.vector.embeddings import Embedder

MAX_QUERY_CHARS = 2_000


def validate_query(query: str, top_k: int) -> str:
    """Validate shared input limits before dispatching any index work."""
    query = query.strip()
    if not query or len(query) > MAX_QUERY_CHARS:
        raise ValueError(
            f"Query must contain between 1 and {MAX_QUERY_CHARS} characters."
        )
    if top_k < 1:
        raise ValueError("top_k must be positive.")
    return query


class VectorRetriever:
    """Retrieve ranked documentary evidence through the shared SOC contract."""

    def __init__(self, collection: VectorCollection, embedder: Embedder) -> None:
        self._collection = collection
        self._embedder = embedder

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        """Search the explicit query; the structured alert is available to other modes."""
        query = validate_query(query, top_k)
        return await asyncio.to_thread(self._retrieve, query, top_k)

    def _retrieve(self, query: str, top_k: int) -> RetrievalResult:
        # Both local ONNX inference and the Chroma HTTP request are blocking.
        vector = self._embedder.query(query)
        return RetrievalResult(
            mode="vector", evidence=self._collection.search(vector, top_k)
        )
