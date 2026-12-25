"""Read every technique annotated on a GUIDE alert from the training graph."""

from neo4j import AsyncDriver

_QUERY = (
    "MATCH (:Incident {split: 'train'})-[:CONTAINS]->(a:Alert {id: $alert_id}) "
    "RETURN DISTINCT a.technique_ids AS techniques"
)


async def alert_techniques(
    driver: AsyncDriver, alert_id: str, *, database: str = "neo4j"
) -> list[str]:
    """Return the full list. Ranked graph evidence may leave techniques out."""
    async with driver.session(database=database, default_access_mode="READ") as session:
        result = await session.run(_QUERY, alert_id=alert_id)
        rows = await result.data()
    return [key for row in rows for key in row["techniques"] or []]
