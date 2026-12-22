"""Read GUIDE and ATT&CK evidence through fixed, parameterized queries."""

from pathlib import Path

from neo4j import AsyncDriver, AsyncManagedTransaction

from app.contracts import Alert, Evidence, RetrievalResult
from app.rag.graph_evidence import (
    ENTITY_LABELS,
    attack_evidence,
    neighbor_evidence,
    shared_entity,
)

from app.rag.graph_ranking import preferences, rank_evidence

_QUERY_DIR = Path(__file__).with_name("cypher")
_QUERIES = {
    name: (_QUERY_DIR / f"{name}.cypher").read_text(encoding="utf-8")
    for name in ("neighbors", "technique", "mitigation")
}


async def _read_paths(
    tx: AsyncManagedTransaction, alert_id: str, top_k: int, preferred: list[str]
) -> dict[str, list[dict]]:
    paths = {}
    for name, cypher in _QUERIES.items():
        params = {"preferred": preferred} if name == "neighbors" else {}
        result = await tx.run(cypher, alert_id=alert_id, top_k=top_k, **params)
        paths[name] = await result.data()
    return paths


def _neighbor(alert_id: str, row: dict) -> Evidence:
    by_kind = {link["kind"]: link for link in row["links"]}
    links = [shared_entity(k, by_kind[k]) for k in ENTITY_LABELS if k in by_kind]
    return neighbor_evidence(alert_id, row["related_alert"], links)


class GraphRetriever:
    """Implement Retriever using Alert.id. The caller owns the async driver."""

    def __init__(self, driver: AsyncDriver, *, database: str = "neo4j") -> None:
        self._driver = driver
        self._database = database

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        """Only recognized query terms affect the ranking."""
        if type(top_k) is not int or top_k < 1:
            raise ValueError("top_k must be a positive integer")
        preferred = preferences(query)
        async with self._driver.session(database=self._database) as session:
            paths = await session.execute_read(_read_paths, alert.id, top_k, preferred)

        groups = [
            [
                (_neighbor(alert.id, row), row["matches"] > 0)
                for row in paths["neighbors"]
            ],
            [
                (attack_evidence(alert.id, row, "tactic"), "technique" in preferred)
                for row in paths["technique"]
            ],
            [
                (
                    attack_evidence(alert.id, row, "mitigation"),
                    "mitigation" in preferred,
                )
                for row in paths["mitigation"]
            ],
        ]
        return RetrievalResult(mode="graph", evidence=rank_evidence(groups, top_k))
