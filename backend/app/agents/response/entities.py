"""Read every entity that an alert shares with the related alerts cited by the plan.

The Investigation agent keeps one example per kind. That is enough to describe a link,
but not to know which entity connects the most alerts.
"""

import asyncio
from collections.abc import Sequence

from neo4j import AsyncDriver

# {related alert ID: {"user" | "ip" | "host": [entity IDs]}}
SharedEntities = dict[str, dict[str, list[str]]]

SHARED = """
MATCH (:Incident {split:'train'})-[:CONTAINS]->(a:Alert {id:$anchor})
UNWIND $ids AS key
MATCH (:Incident {split:'train'})-[:CONTAINS]->(b:Alert {id:key})
WHERE a <> b AND a.org_id = b.org_id
MATCH (a)-[:INVOLVES]->(e)<-[:INVOLVES]-(b)
WHERE (e:User OR e:IP OR e:Host) AND e.org_id = a.org_id
WITH b, CASE WHEN e:User THEN 'user' WHEN e:IP THEN 'ip' ELSE 'host' END AS kind,
     collect(DISTINCT e.id) AS entity_ids
RETURN b.id AS neighbor, kind, entity_ids
ORDER BY neighbor, kind
"""


async def read_shared_entities(
    driver: AsyncDriver,
    alert_id: str,
    neighbors: Sequence[str],
    *,
    database: str = "neo4j",
) -> SharedEntities:
    """Return an empty result without any query when no related alert is cited."""
    if not neighbors:
        return {}
    async with asyncio.timeout(15):
        async with driver.session(
            database=database, default_access_mode="READ"
        ) as session:
            result = await session.run(SHARED, anchor=alert_id, ids=list(neighbors))
            rows = await result.data()
    shared: SharedEntities = {}
    for row in rows:
        shared.setdefault(row["neighbor"], {})[row["kind"]] = sorted(row["entity_ids"])
    return shared
