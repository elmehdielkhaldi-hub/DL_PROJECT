"""Surface HTTP minimale pour le démarrage et les alertes synthétiques."""

import psycopg
from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row

from app.contracts import Alert
from app.db import connect

app = FastAPI(title="CyberSOC AI", version="0.1.0")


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
