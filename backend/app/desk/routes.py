"""HTTP routes of the triage page. There is no authentication: local use only."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints

from app.contracts import Alert, RetrievalMode
from app.security.tools import ActionRefused

from .dashboard import Dashboard, service_status, snapshot
from .service import AuditView, Desk, DeskError, Model, Run, open_desk

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/triage", tags=["triage"])
_desk: Desk | None = None


async def get_desk() -> Desk:
    """Open one desk at the first request. Async, so two requests cannot race."""
    global _desk
    if _desk is None:
        try:
            _desk = open_desk()
        except (OSError, ValueError) as exc:
            logger.exception("Triage desk unavailable")
            raise HTTPException(503, "Service de triage indisponible") from exc
    return _desk


CurrentDesk = Annotated[Desk, Depends(get_desk)]


class QueueView(BaseModel):
    model: Model
    alerts: list[Alert]


class RunRequest(BaseModel):
    alert_id: str
    restart: bool = False
    rag_mode: RetrievalMode = "graph"


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    # Letters and a few separators: the name is written in the audit log.
    analyst: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, max_length=64, pattern=r"^[^\W\d_][\w .'’-]*$"
        ),
    ]


router.add_api_route("/services", service_status, methods=["GET"])


@router.get("/dashboard")
async def dashboard(desk: CurrentDesk) -> Dashboard:
    """Read the active queue and the latest report per alert."""
    return snapshot(desk)


@router.get("/queue")
async def queue(desk: CurrentDesk) -> QueueView:
    return QueueView(
        model=desk.model, alerts=[item.alert for item in desk.queue.values()]
    )


@router.post("/runs")
async def start(request: RunRequest, desk: CurrentDesk) -> Run:
    if request.alert_id not in desk.queue:
        raise HTTPException(404, "Alerte inconnue")
    try:
        return await desk.run(
            request.alert_id, restart=request.restart, rag_mode=request.rag_mode
        )
    except DeskError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        # The message may quote the alert: it stays in the server log.
        logger.exception("Triage run failed")
        raise HTTPException(503, "Analyse impossible, aucune action proposée") from exc


@router.get("/runs/{alert_id}")
async def read_run(alert_id: str, desk: CurrentDesk) -> Run | None:
    """Read an existing run without changing the workflow or the audit log."""
    if alert_id not in desk.queue:
        raise HTTPException(404, "Alerte absente de la file de triage")
    return desk.runs.get(alert_id)


@router.post("/actions/{request_id}")
async def decide(request_id: str, body: Decision, desk: CurrentDesk) -> Run:
    try:
        return desk.decide(
            request_id, approve=body.decision == "approve", analyst=body.analyst
        )
    except KeyError as exc:
        raise HTTPException(404, "Action inconnue") from exc
    except (DeskError, ActionRefused) as exc:
        raise HTTPException(409, "Cette action a déjà reçu une décision") from exc
    except OSError as exc:
        logger.exception("Audit log unavailable")
        raise HTTPException(503, "Journal indisponible, décision non prise") from exc


@router.get("/audit")
async def audit(alert_id: str, desk: CurrentDesk) -> AuditView:
    try:
        return desk.audit(alert_id)
    except (OSError, ValueError) as exc:
        logger.exception("Audit log refused")
        raise HTTPException(503, "Journal illisible ou modifié") from exc
