"""API CyberSOC : alertes de démonstration, page de triage et graphe GUIDE."""

import psycopg
from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row

from app.contracts import Alert
from app.db import connect
from app.desk.routes import router as triage_router
from app.guide_api import router as guide_router
from app.investigation_api import router as investigation_router

app = FastAPI(title="CyberSOC AI", version="0.1.0")
app.include_router(triage_router)
app.include_router(guide_router)
app.include_router(investigation_router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        with connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="PostgreSQL indisponible") from exc
    return {"status": "ready"}


@app.get("/api/alerts", response_model=list[Alert])
def alerts():
    try:
        with connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT id, observed_at, source, title, severity, asset
                FROM demo_alerts
                ORDER BY observed_at DESC, id
                """
            )
            return cursor.fetchall()
    except psycopg.errors.UndefinedTable:
        return []
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="PostgreSQL indisponible") from exc
