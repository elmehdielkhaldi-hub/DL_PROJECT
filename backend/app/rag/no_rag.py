"""Baseline without retrieval, used to compare the four modes."""

from app.contracts import Alert, RetrievalResult


class NoRagRetriever:
    """Implement Retriever without opening any database or model."""

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        if type(top_k) is not int or top_k < 1:
            raise ValueError("top_k must be a positive integer")
        return RetrievalResult(mode="no_rag", evidence=[])
