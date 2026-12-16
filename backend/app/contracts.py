"""Contrats initiaux partagés par l’API et les futurs composants SOC."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Alert(BaseModel):
    id: str
    observed_at: datetime
    source: str
    title: str
    severity: Literal["low", "medium", "high", "critical"]
    asset: str


class Evidence(BaseModel):
    source_id: str
    kind: Literal["vector", "graph"]
    content: str
    score: float | None = None


class Assessment(BaseModel):
    summary: str
    severity: Literal["low", "medium", "high", "critical"]
    evidence_ids: list[str] = Field(default_factory=list)
    recommendation: str
