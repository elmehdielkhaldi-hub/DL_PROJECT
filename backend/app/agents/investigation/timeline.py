"""Correlate only the GUIDE neighbors cited by the graph retriever."""

from datetime import UTC
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class Event(BaseModel):
    alert_id: str
    observed_at: AwareDatetime
    last_seen: AwareDatetime | None = None

    @model_validator(mode="after")
    def normalize_interval(self) -> Self:
        self.observed_at = self.observed_at.astimezone(UTC)
        if self.last_seen is not None:
            self.last_seen = self.last_seen.astimezone(UTC)
            if self.last_seen < self.observed_at:
                raise ValueError("Last observation precedes first observation")
        return self


class SharedLink(BaseModel):
    kind: Literal["user", "ip", "host"]
    shared_count: int = Field(gt=0, strict=True)
    example_id: str = Field(min_length=1)


class Correlation(BaseModel):
    anchor_id: str
    related_id: str
    evidence_ids: list[str]
    links: list[SharedLink]
    start_offset_s: float | None = None
    relation: Literal["before", "after", "overlap", "unknown"] = "unknown"


def correlate(
    anchor: Event, other: Event | None, key: str, links: list[SharedLink]
) -> Correlation:
    """Compare closed observation intervals, without assuming a missing end."""
    result = Correlation(
        anchor_id=anchor.alert_id,
        related_id=key,
        evidence_ids=[f"guide:alert:{key}"],
        links=sorted(links, key=lambda link: link.kind),
    )
    if other is None:
        return result
    result.start_offset_s = (other.observed_at - anchor.observed_at).total_seconds()
    if other.last_seen is not None and other.last_seen < anchor.observed_at:
        result.relation = "before"
    elif anchor.last_seen is not None and anchor.last_seen < other.observed_at:
        result.relation = "after"
    elif max(anchor.observed_at, other.observed_at) <= min(
        anchor.last_seen or anchor.observed_at, other.last_seen or other.observed_at
    ):
        result.relation = "overlap"
    return result


# Only query the bounded shortlist from Y5. Count distinct nodes, not evidence rows.
NEIGHBORS = """
MATCH (:Incident {split:'train'})-[:CONTAINS]->(a:Alert {id:$anchor})
UNWIND $ids AS key
MATCH (:Incident {split:'train'})-[:CONTAINS]->(b:Alert {id:key})
WHERE a <> b AND a.org_id = b.org_id
MATCH (a)-[:INVOLVES]->(e)<-[:INVOLVES]-(b)
WHERE (e:User OR e:IP OR e:Host) AND e.org_id = a.org_id
WITH b, CASE WHEN e:User THEN 'user' WHEN e:IP THEN 'ip' ELSE 'host' END AS kind,
     count(DISTINCT e) AS shared_count, min(e.id) AS example_id
RETURN b.id AS id, b.first_seen AS stamp, b.last_seen AS last_seen,
       collect({kind:kind, shared_count:shared_count, example_id:example_id}) AS links
ORDER BY id
"""
