"""Read-only, per-session dashboard data. Never invoke the SOC workflow here."""

import asyncio
import os
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

import psycopg
from fastapi import Request
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel

from app.contracts import Alert, RetrievalMode
from app.db import connect

from .service import Desk, Model


class ReportSummary(BaseModel):
    """Latest report for one queue item, excluding prompts and analyst identities."""

    priority: str
    grade: str | None
    disagreement: bool
    partial: bool
    mode: RetrievalMode
    sources: int
    duration_ms: int
    actions: list[str]


class DashboardRow(BaseModel):
    alert: Alert
    report: ReportSummary | None


class Dashboard(BaseModel):
    model: Model
    rows: list[DashboardRow]


def snapshot(desk: Desk) -> Dashboard:
    """Copy current reports without awaiting between reads or starting a new run."""
    rows = []
    for item in desk.queue.values():
        run = desk.runs.get(item.alert.id)
        report = None
        if run:
            report = ReportSummary(
                priority=run.triage.priority,
                grade=run.triage.grade,
                disagreement=run.triage.status == "disagreement",
                partial=bool(run.failures or run.triage.model_error),
                mode=run.requested_rag,
                sources=len(run.rag_sources),
                duration_ms=run.duration_ms,
                actions=[action.status for action in run.actions],
            )
        rows.append(DashboardRow(alert=item.alert, report=report))
    return Dashboard(model=desk.model, rows=rows)


def _http_check(variable: str, service: str, path: str) -> bool | None:
    """Probe a configured local service without following redirects."""
    address = os.getenv(variable)
    if not address:
        return None
    try:
        target = urlsplit(address)
        if target.scheme != "http" or target.hostname not in {
            "localhost",
            "127.0.0.1",
            service,
        }:
            return None
        connection = HTTPConnection(target.hostname, target.port, timeout=2)
        try:
            connection.request("GET", path)
            return connection.getresponse().status == 200
        finally:
            connection.close()
    except (OSError, HTTPException, ValueError):
        return False


def _postgres() -> bool:
    try:
        with connect() as connection:
            connection.execute("SELECT 1")
        return True
    except psycopg.Error:
        return False


async def _neo4j(request: Request) -> bool | None:
    driver = getattr(request.app.state, "guide_driver", None)
    if driver is None:
        return None
    try:
        await asyncio.wait_for(driver.verify_connectivity(), 3)
        return True
    except (OSError, DriverError, Neo4jError):
        return False


async def service_status(request: Request) -> dict[str, bool | None]:
    """Check reachability independently of report data and inference quality."""
    postgres, graph, vector, inference = await asyncio.gather(
        asyncio.to_thread(_postgres),
        _neo4j(request),
        asyncio.to_thread(_http_check, "CHROMA_URL", "chromadb", "/api/v2/heartbeat"),
        asyncio.to_thread(_http_check, "INFERENCE_URL", "inference", "/health"),
    )
    return {
        "FastAPI": True,
        "PostgreSQL": postgres,
        "Neo4j": graph,
        "ChromaDB": vector,
        "Inférence": inference,
    }
