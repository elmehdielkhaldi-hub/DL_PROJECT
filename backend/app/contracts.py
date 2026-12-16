"""Data contracts shared by the API and the SOC components."""

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

RetrievalMode = Literal["no_rag", "vector", "graph", "hybrid"]


class Alert(BaseModel):
    """An observed SOC alert returned by the public alerts endpoint."""

    id: str
    observed_at: datetime
    source: str
    title: str
    severity: Literal["low", "medium", "high", "critical"]
    asset: str


class Evidence(BaseModel):
    """A piece of supporting evidence with its source and optional ranking score."""

    source_id: str
    kind: Literal["vector", "graph"]
    content: str
    score: float | None = None


class Assessment(BaseModel):
    """A SOC analysis with supporting evidence IDs and a recommendation."""

    summary: str
    severity: Literal["low", "medium", "high", "critical"]
    evidence_ids: list[str] = Field(default_factory=list)
    recommendation: str


class RetrievalResult(BaseModel):
    """The selected retrieval mode and its evidence in ranked order.

    A search with no matches returns an empty list, as does the No-RAG baseline.
    In Hybrid RAG, each item retains the kind of retrieval that produced it.
    """

    mode: RetrievalMode
    evidence: list[Evidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_provenance(self) -> Self:
        """Reject evidence that cannot come from the selected retrieval mode."""
        if self.mode == "no_rag" and self.evidence:
            raise ValueError("No-RAG results must not contain evidence.")
        if self.mode in ("vector", "graph") and any(
            item.kind != self.mode for item in self.evidence
        ):
            raise ValueError(f"{self.mode} results require matching evidence kinds.")
        return self
