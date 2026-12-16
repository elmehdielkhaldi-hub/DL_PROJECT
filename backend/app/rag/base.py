"""Interface for the four retrieval configurations."""

from typing import Protocol

from app.contracts import Alert, RetrievalResult


class Retriever(Protocol):
    """Retrieve supporting evidence for a SOC alert."""

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        """Return at most `top_k` ranked pieces of evidence for the alert and query.

        The alert preserves the structured context needed by graph retrievers.
        `top_k` must be positive and applies to the final result after ranking or
        fusion. A successful search without matches returns an empty result.
        Implementations should propagate service failures to the caller.
        """
        ...
