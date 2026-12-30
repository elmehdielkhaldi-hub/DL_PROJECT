"""Read-only GUIDE endpoints for the local graph explorer."""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Path as PathParam, Query, Request
from neo4j import AsyncGraphDatabase, RoutingControl
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel

_CYPHER = Path(__file__).parent / "rag" / "cypher"
_ALERTS = (_CYPHER / "guide_alerts.cypher").read_text(encoding="utf-8")
_GRAPH = (_CYPHER / "guide_graph.cypher").read_text(encoding="utf-8")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The demo API must also start without the optional Neo4j profile.
    password = os.getenv("NEO4J_PASSWORD")
    app.state.guide_driver = None
    app.state.qwen_lock = asyncio.Lock()
    if not password:
        yield
        return
    port = os.getenv("NEO4J_BOLT_PORT", "7687")
    async with AsyncGraphDatabase.driver(
        os.getenv("NEO4J_URI", f"bolt://127.0.0.1:{port}"),
        auth=(os.getenv("NEO4J_USERNAME", "neo4j"), password),
        connection_timeout=3,
        connection_acquisition_timeout=5,
        max_transaction_retry_time=0,
    ) as driver:
        app.state.guide_driver = driver
        yield


router = APIRouter(prefix="/api/guide", tags=["GUIDE"], lifespan=lifespan)
GuideId = Annotated[str, PathParam(max_length=64, pattern=r"^[0-9]+-[0-9]+:[0-9]+$")]


class GuideAlert(BaseModel):
    id: str
    incident_id: str
    org_id: str
    first_seen: str
    last_seen: str
    technique_ids: list[str]


class Node(BaseModel):
    id: str
    kind: Literal[
        "Incident", "Alert", "User", "IP", "Host", "Technique", "Tactic", "Mitigation"
    ]
    label: str


class Edge(BaseModel, frozen=True):
    source: str
    target: str
    kind: Literal["CONTAINS", "INVOLVES", "USES", "PART_OF", "MITIGATES"]


class GuideGraph(BaseModel):
    root: str
    nodes: list[Node]
    edges: list[Edge]
    truncated: bool


async def _read(request: Request, query: str, **params):
    driver = getattr(request.app.state, "guide_driver", None)
    unavailable = HTTPException(503, "Graphe GUIDE indisponible")
    if driver is None:
        raise unavailable
    try:
        result = await driver.execute_query(
            query, parameters_=params, database_="neo4j", routing_=RoutingControl.READ
        )
    except (DriverError, Neo4jError, OSError):
        raise unavailable from None
    return result.records


@router.get("/alerts")
async def guide_alerts(
    request: Request,
    prefix: Annotated[str, Query(max_length=64, pattern=r"^[0-9:-]*$")] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> list[GuideAlert]:
    """Browse GUIDE train alerts by ID prefix in stable ID order."""
    rows = await _read(request, _ALERTS, prefix=prefix, limit=limit, offset=offset)
    return [GuideAlert.model_validate(dict(row)) for row in rows]


async def find_alert(request: Request, alert_id: str) -> GuideAlert:
    # An exact match sorts before any longer ID sharing its prefix.
    matches = await guide_alerts(request, prefix=alert_id, limit=1, offset=0)
    if not matches or matches[0].id != alert_id:
        raise HTTPException(404, "Alerte GUIDE introuvable")
    return matches[0]


@router.get("/alerts/{alert_id}/graph")
async def guide_graph(
    request: Request,
    alert_id: GuideId,
    max_nodes: Annotated[int, Query(ge=2, le=50)] = 40,
) -> GuideGraph:
    """Keep the incident and direct links before expanding shared entities."""
    rows = await _read(request, _GRAPH, alert_id=alert_id, budget=max_nodes + 1)
    if not rows:
        raise HTTPException(404, "Alerte GUIDE introuvable")
    root = f"Alert:{alert_id}"
    nodes = {root: Node(id=root, kind="Alert", label=alert_id)}
    edges = {}
    truncated = False
    for row in rows:
        source, target = Node(**row["src"]), Node(**row["dst"])
        # A second-hop link may depend on a node excluded by the budget.
        if source.id not in nodes and target.id not in nodes:
            truncated = True
            continue
        if len(nodes) == max_nodes and (
            source.id not in nodes or target.id not in nodes
        ):
            truncated = True
            continue
        nodes.setdefault(source.id, source)
        nodes.setdefault(target.id, target)
        edge = Edge(source=source.id, target=target.id, kind=row["kind"])
        edges[edge] = None
    return GuideGraph(
        root=root, nodes=list(nodes.values()), edges=list(edges), truncated=truncated
    )
