"""Investigate one GUIDE train alert. SOC proposals always await human review."""

import asyncio
import hashlib
import json
import os
import threading
from contextlib import nullcontext
from functools import lru_cache
from http.client import HTTPException as HTTPError
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import BaseModel, ConfigDict

from app.agents.investigation import (
    Investigation,
    InvestigationAgent,
    InvestigationState,
)
from app.agents.investigation.prompt import VERSION
from app.agents.investigation.workflow import build_investigation
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.rag import RagAgent
from app.agents.response import ResponseAgent, ResponsePlan
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.triage import Triage, TriageAgent
from app.agents.triage.rule import DetectorRule
from app.agents.workflow import build_soc_workflow
from app.contracts import Alert, Evidence, RetrievalMode
from app.guide_api import GuideAlert, GuideId, find_alert
from app.inference.local_chat import LocalChatClient
from app.llmops.langfuse import trace_investigation
from app.rag.graph import GraphRetriever
from app.rag.local_search import LocalSearch
from app.security.audit import redact
from app.security.review import Decision, ReviewEvent, ReviewQueue, authorized
from app.security.output_guard import OutputRefused
from app.security.rag_integrity import DocumentRejected
from app.security.tools import ActionRefused
from app.threat_intel import ThreatCatalog

router = APIRouter(prefix="/api/guide", tags=["Investigation"])
Mode = Literal["facts", "qwen", "soc"]
Outcome = Literal[
    "not_requested", "no_evidence", "accepted", "refused", "timeout", "unavailable"
]
MODEL = "qwen2.5:3b-instruct-q4_K_M"
TIMEOUT = 300
ROOT = Path(__file__).resolve().parents[2]
TRAIN = ROOT / "datasets/processed/guide_v1/train.jsonl"


class SocResult(BaseModel):
    triage: Triage
    requested_rag: RetrievalMode
    document_query: str | None
    rag_mode: RetrievalMode | None
    rag_evidence: list[Evidence]
    rag_sources: list[str]
    response: ResponsePlan
    failures: dict[str, str]
    recommendation: str


@lru_cache(maxsize=1)
def _summaries() -> dict[str, str]:
    # Never pass labels or user-provided text to triage.
    manifest = json.loads(TRAIN.with_name("manifest.json").read_bytes())
    raw = TRAIN.read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["files"][TRAIN.name]["sha256"]:
        raise ValueError("GUIDE train checksum mismatch")
    return {row["uid"]: row["text"] for row in map(json.loads, raw.splitlines())}


_queue_lock = threading.Lock()
_queue: ReviewQueue | None = None


def _gate() -> ReviewQueue:
    global _queue
    with _queue_lock:
        if _queue is None:
            _queue = ReviewQueue(ROOT / ".local/audit/y8_soc.jsonl")
        return _queue


class ReviewChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Decision


class Journal(BaseModel):
    alert_id: str
    events: list[ReviewEvent]


@router.get("/alerts/{alert_id}/audit")
def read_audit(alert_id: GuideId, response: Response) -> Journal:
    """Only the verified action history of this alert, never raw outputs."""
    response.headers["Cache-Control"] = "no-store"
    try:
        return Journal(alert_id=alert_id, events=_gate().events(alert_id))
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Journal indisponible ou incohérent") from None


@router.post("/alerts/{alert_id}/actions/{request_id}/decision")
def review_action(
    alert_id: GuideId,
    request_id: str,
    choice: ReviewChoice,
    request: Request,
    response: Response,
) -> Journal:
    """Record one decision on a pending local proposal. Never execute it."""
    try:
        if not authorized(request.headers.get("authorization", "")):
            raise HTTPException(403, "Clé analyste invalide")
        actor = os.getenv("SOC_ANALYST", "").strip() or "analyste-local"
        _gate().decide(alert_id, request_id, choice.decision, actor)
    except ActionRefused:
        raise HTTPException(409, "Demande expirée, inconnue ou déjà traitée") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Validation ou journal indisponible") from None
    return read_audit(alert_id, response)


class InvestigationResult(BaseModel):
    alert: GuideAlert
    mode: Mode
    completed_steps: list[str]
    report: Investigation
    source_urls: dict[str, str]
    unknown_indicators: list[str]
    hypothesis_status: Outcome
    model: str | None
    prompt_version: str | None
    soc: SocResult | None = None


@lru_cache(maxsize=1)
def _catalog() -> ThreatCatalog:
    return ThreatCatalog.load()


async def _soc(
    request, alert, initial, catalog, client, rag_mode: RetrievalMode, *, triage_client
) -> InvestigationResult:
    driver = request.app.state.guide_driver
    summaries = await asyncio.to_thread(_summaries)
    summary = summaries.get(alert.incident_id)
    if not summary or alert.incident_id != alert.id.partition(":")[0]:
        raise ValueError("No matching GUIDE summary")
    gate = await asyncio.to_thread(_gate)
    search = LocalSearch(rag_mode, driver)
    workflow = build_soc_workflow(
        triage=TriageAgent(
            DetectorRule.load(), client=triage_client, timeout_s=TIMEOUT
        ),
        knowledge_graph=KnowledgeGraphAgent(GraphRetriever(driver)),
        threat_intelligence=ThreatIntelligenceAgent(catalog, top_k=20),
        rag=RagAgent(search, timeout_s=60),
        investigation=InvestigationAgent(client, timeout_s=TIMEOUT),
        response=ResponseAgent(gate.propose),
        driver=driver,
    )
    scope = (
        trace_investigation("qwen", name="CyberSOC Workflow")
        if os.getenv("INVESTIGATION_LANGFUSE") == "1"
        else nullcontext()
    )
    completed = []
    state = {}
    async with scope:
        async for kind, update in workflow.astream(
            {**initial, "incident_summary": summary}, stream_mode=["updates", "values"]
        ):
            if kind == "values":
                state = update
            else:
                completed.extend(update)
    failures = {item.step: item.reason for item in state.get("failures", [])}
    report = Investigation.model_validate_json(state.get("investigation", ""))
    outcome: Outcome = "accepted" if report.hypotheses else "no_evidence"
    if "investigate" in failures:
        outcome = {"refused": "refused", "timeout": "timeout"}.get(
            failures["investigate"], "unavailable"
        )
    retrieval = state.get("retrieval")
    return InvestigationResult(
        alert=alert,
        mode="soc",
        report=report,
        completed_steps=[key for key in completed if key not in failures],
        source_urls={e.source_id: e.url for e in state.get("threat_evidence", [])}
        | search.urls,
        unknown_indicators=state.get("threat_unknown", []),
        hypothesis_status=outcome,
        model=MODEL,
        prompt_version=VERSION if report.facts else None,
        soc=SocResult(
            triage=state["triage"],
            response=state["response"],
            failures=failures,
            recommendation=state["assessment"].recommendation,
            requested_rag=rag_mode,
            document_query=search.document_query,
            rag_mode=retrieval.mode if retrieval else None,
            rag_evidence=[
                e.model_copy(update={"content": redact(e.content)})
                for e in retrieval.evidence
            ]
            if retrieval
            else [],
            rag_sources=[e.source_id for e in retrieval.evidence] if retrieval else [],
        ),
    )


def _clients(mode: Mode) -> tuple[LocalChatClient | None, LocalChatClient | None]:
    """Select the investigation and triage clients without changing global LoRA state."""
    if mode == "facts":
        return None, None
    if (
        os.getenv("INVESTIGATION_MA_INFERENCE") != "1"
        or os.getenv("SOC_MODEL") != "local"
    ):
        client = LocalChatClient(MODEL, port=11434, timeout_s=TIMEOUT)
        return client, client
    url = os.getenv("INFERENCE_URL", "http://inference:8080/v1")
    alias = os.getenv("SOC_MODEL_NAME", "cybersoc-qwen-triage")
    hypothesis = LocalChatClient.from_url(
        url, alias, timeout_s=TIMEOUT, without_lora=True
    )
    classifier = (
        LocalChatClient.from_url(url, alias, timeout_s=TIMEOUT)
        if mode == "soc"
        else None
    )
    return hypothesis, classifier


async def _run(
    request: Request, alert: GuideAlert, mode: Mode, rag_mode: RetrievalMode = "graph"
) -> InvestigationResult:
    # The shared Alert contract requires severity and asset. These neutral
    # placeholders are neither returned nor passed to the v2 model prompt.
    state: InvestigationState = {
        "alert": Alert.model_validate(
            dict(
                id=alert.id,
                observed_at=alert.first_seen,
                source="GUIDE",
                title="GUIDE",
                severity="low",
                asset="",
            )
        ),
        "last_seen": {alert.id: alert.last_seen},
        "threat_indicators": alert.technique_ids,
    }
    catalog = await asyncio.to_thread(_catalog)
    client, triage_client = _clients(mode)
    if mode == "soc":
        return await _soc(
            request,
            alert,
            state,
            catalog,
            client,
            rag_mode,
            triage_client=triage_client,
        )
    workflow = build_investigation(
        KnowledgeGraphAgent(GraphRetriever(request.app.state.guide_driver)),
        ThreatIntelligenceAgent(catalog, top_k=20),
        InvestigationAgent(client, timeout_s=TIMEOUT),
        driver=request.app.state.guide_driver,
    )
    completed = []
    outcome: Outcome = "not_requested"
    scope = (
        trace_investigation("qwen" if client else "preview")
        if os.getenv("INVESTIGATION_LANGFUSE") == "1"
        else nullcontext()
    )
    try:
        async with scope:
            async for update in workflow.astream(state.copy(), stream_mode="updates"):
                for name, fields in update.items():
                    state.update(fields)
                    completed.append(name)
    except (OutputRefused, OSError, HTTPError, RuntimeError) as exc:
        # Only recover after the timeline was delivered. Never substitute a
        # missing graph, an unverified catalog or an inconsistent timeline.
        if not client or "timeline" not in completed or "investigate" in completed:
            raise
        if isinstance(exc, OutputRefused):
            outcome = "refused"
        elif isinstance(exc, TimeoutError):
            outcome = "timeout"
        else:
            outcome = "unavailable"
        state.update(await InvestigationAgent()(state))
    report = Investigation.model_validate_json(state["investigation"])
    if client and "investigate" in completed:
        outcome = "accepted" if report.hypotheses else "no_evidence"
    attempted = mode == "qwen" and outcome != "no_evidence"
    return InvestigationResult(
        alert=alert,
        mode=mode,
        completed_steps=completed,
        report=report,
        source_urls={e.source_id: e.url for e in state["threat_evidence"]},
        unknown_indicators=state["threat_unknown"],
        hypothesis_status=outcome,
        model=MODEL if attempted else None,
        prompt_version=VERSION if attempted else None,
    )


@router.post(
    "/alerts/{alert_id}/investigation",
    responses={
        404: {"description": "Alerte GUIDE introuvable"},
        429: {"description": "Modèle local occupé"},
        503: {"description": "Source indisponible ou incohérente"},
        504: {"description": "Délai de lecture dépassé"},
    },
)
async def investigate(
    request: Request,
    response: Response,
    alert_id: GuideId,
    mode: Mode = "facts",
    rag_mode: RetrievalMode | None = None,
) -> InvestigationResult:
    """Return cited facts and optionally an A8-checked hypothesis from a local model."""
    response.headers["Cache-Control"] = "no-store"
    if rag_mode is not None and mode != "soc":
        raise HTTPException(422, "Le choix RAG nécessite le mode SOC.")
    try:
        async with asyncio.timeout(15):
            alert = await find_alert(request, alert_id)
        if mode == "facts":
            return await _run(request, alert, mode)
        lock = request.app.state.qwen_lock
        if lock.locked():
            raise HTTPException(429, "Qwen est déjà occupé. Réessayez plus tard.")
        async with lock:
            return await _run(request, alert, mode, rag_mode or "graph")
    except TimeoutError:
        raise HTTPException(504, "Délai de lecture dépassé") from None
    except (DriverError, Neo4jError, OSError, DocumentRejected, ValueError):
        raise HTTPException(
            503, "Sources d’investigation indisponibles ou incohérentes"
        ) from None
