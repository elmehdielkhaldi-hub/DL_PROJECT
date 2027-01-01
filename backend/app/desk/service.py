"""Keep the runs and the approval gate in memory, for one API process.

The workflow only proposes. `decide` is the human route: agents never reach it.
"""

import asyncio
import json
import logging
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Literal

from langgraph.graph.state import CompiledStateGraph
from neo4j import AsyncGraphDatabase
from pydantic import BaseModel, Field, TypeAdapter

from app.agents.investigation import InvestigationAgent
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.rag import RagAgent
from app.agents.response import ResponseAgent
from app.agents.response.agent import PendingAction
from app.agents.response.policy import Recommendation
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.triage import TriageAgent
from app.agents.triage.agent import Triage
from app.agents.triage.rule import DetectorRule
from app.agents.workflow import StepFailure, build_soc_workflow
from app.contracts import Alert, Assessment, RetrievalMode
from app.inference.fake import FakeInferenceClient
from app.inference.local_chat import LocalChatClient
from app.rag.graph import GraphRetriever
from app.rag.local_search import LocalSearch
from app.security.audit import AuditedGate, AuditLog, verify
from app.security.tools import ActionGate
from app.threat_intel import ThreatCatalog

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
QUEUE = Path(__file__).with_name("queue.json")
Model = Literal["none", "simulated", "local"]


class DeskError(Exception):
    """The request conflicts with a decision that was already taken."""


class QueueItem(BaseModel):
    """A demo alert. GUIDE summaries stay in the local dataset, outside Git."""

    alert: Alert
    last_seen: datetime | None = None
    techniques: list[str] = Field(default_factory=list)
    summary: str | None = None


class Source(BaseModel):
    source_id: str
    kind: str
    content: str


class DeskAction(PendingAction):
    # "approved": the approval is in the log, the execution is still to finish.
    status: Literal["pending", "approved", "simulated", "rejected", "cancelled"] = (
        "pending"
    )
    analyst: str | None = None


class Run(BaseModel):
    """What the analyst needs to decide. Every action starts as pending."""

    alert: Alert
    model: Model
    requested_rag: RetrievalMode
    rag_mode: RetrievalMode | None
    rag_sources: list[str]
    duration_ms: int
    triage: Triage
    assessment: Assessment
    evidence: list[Source]
    recommendations: list[Recommendation]
    actions: list[DeskAction]
    failures: list[StepFailure]


class AuditEntry(BaseModel):
    at: datetime
    event: str
    actor: str
    request_id: str | None = None
    result: str | None = None


class AuditView(BaseModel):
    """`lines` counts the whole verified log, `entries` only one alert."""

    lines: int
    entries: list[AuditEntry]


def load_queue(path: Path = QUEUE) -> dict[str, QueueItem]:
    items = TypeAdapter(list[QueueItem]).validate_json(path.read_bytes())
    return {item.alert.id: item for item in items}


def read_summary(item: QueueItem, train: Path) -> str | None:
    """Find the GUIDE summary of the incident, or None without the dataset."""
    if item.summary or not train.is_file():
        return item.summary
    uid = item.alert.id.partition(":")[0]
    with train.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["uid"] == uid:
                return row["text"]
    return None


class Desk:
    """Own the only gate of the application. Use one process, like the audit log."""

    def __init__(
        self,
        workflow: CompiledStateGraph,
        gate: AuditedGate,
        audit: Path,
        *,
        queue: dict[str, QueueItem],
        train: Path,
        model: Model = "none",
        workflow_for: Callable[[RetrievalMode], CompiledStateGraph] | None = None,
    ) -> None:
        self.workflow = workflow
        self.workflow_for = workflow_for
        self.gate = gate
        self.audit_path = audit
        self.queue = queue
        self.train = train
        self.model = model
        self.runs: dict[str, Run] = {}
        self._locks = {key: asyncio.Lock() for key in queue}

    async def run(
        self, alert_id: str, *, restart: bool = False, rag_mode: RetrievalMode = "graph"
    ) -> Run:
        """Return the known run, or start one. A restart cancels pending actions."""
        item = self.queue[alert_id]
        async with self._locks[alert_id]:
            previous = self.runs.get(alert_id)
            if previous and not restart:
                return previous
            workflow = self.workflow
            if rag_mode != "graph":
                if self.workflow_for is None:
                    raise DeskError("Mode de recherche indisponible.")
                workflow = self.workflow_for(rag_mode)
            if previous:
                self._cancel(previous)
            started = perf_counter()
            state = {
                "alert": item.alert,
                "threat_indicators": item.techniques,
                "last_seen": {alert_id: item.last_seen} if item.last_seen else {},
            }
            summary = await asyncio.to_thread(read_summary, item, self.train)
            if summary:
                state["incident_summary"] = summary
            result = await workflow.ainvoke(state)
            elapsed = round((perf_counter() - started) * 1000)
            self.runs[alert_id] = self._view(item.alert, result, rag_mode, elapsed)
            return self.runs[alert_id]

    def _cancel(self, run: Run) -> None:
        if any(item.status not in ("pending", "cancelled") for item in run.actions):
            raise DeskError("Une décision existe déjà pour cette alerte.")
        # The run stays until the end, so a failed cancellation can be retried.
        for item in run.actions:
            if item.status == "pending":
                self.gate.reject(item.request_id, "system")
                item.status = "cancelled"
        del self.runs[run.alert.id]

    def _view(
        self, alert: Alert, state: dict, requested: RetrievalMode, elapsed: int
    ) -> Run:
        found = [*state.get("graph_evidence", []), *state.get("threat_evidence", [])]
        if retrieval := state.get("retrieval"):
            found += retrieval.evidence
        sources = {
            item.source_id: Source.model_validate(item.model_dump(include=_SOURCE))
            for item in found
        }
        plan = state["response"]
        return Run(
            alert=alert,
            model=self.model,
            requested_rag=requested,
            rag_mode=retrieval.mode if retrieval else None,
            rag_sources=[e.source_id for e in retrieval.evidence] if retrieval else [],
            duration_ms=elapsed,
            triage=state["triage"],
            assessment=state["assessment"],
            evidence=list(sources.values()),
            recommendations=plan.recommendations,
            actions=[DeskAction(**a.model_dump()) for a in plan.pending_actions],
            failures=state.get("failures", []),
        )

    def decide(self, request_id: str, *, approve: bool, analyst: str) -> Run:
        """Record the analyst's decision. An approved action is only simulated.

        If the log fails after the approval, the action stays "approved". Approving
        it again finishes the execution and keeps the first analyst.
        """
        for run in self.runs.values():
            for item in run.actions:
                if item.request_id == request_id:
                    self._decide(item, approve, analyst)
                    return run
        raise KeyError(request_id)

    def _decide(self, item: DeskAction, approve: bool, analyst: str) -> None:
        # Each status changes only once its line is in the log.
        if item.status == "pending":
            if not approve:
                self.gate.reject(item.request_id, analyst)
                item.status, item.analyst = "rejected", analyst
                return
            self.gate.approve(item.request_id, analyst)
            item.status, item.analyst = "approved", analyst
        elif item.status != "approved" or not approve:
            raise DeskError("Cette action a déjà reçu une décision.")
        try:
            self.gate.execute(item.request_id)
        except OSError:
            # The approval is recorded: report it instead of an undecided action.
            logger.exception("Execution not finished")
        else:
            item.status = "simulated"

    def audit(self, alert_id: str) -> AuditView:
        """Check the whole log before showing any line of it."""
        if not self.audit_path.exists():
            return AuditView(lines=0, entries=[])
        lines, _ = verify(self.audit_path)
        entries = map(
            json.loads, self.audit_path.read_text(encoding="utf-8").splitlines()
        )
        return AuditView(
            lines=lines,
            entries=[
                AuditEntry.model_validate(item)
                for item in entries
                if item["alert_id"] == alert_id
            ],
        )


_SOURCE = set(Source.model_fields)


def open_desk() -> Desk:
    """Read the settings. Neo4j may be down: the workflow records the failure."""
    env = os.environ
    model = TypeAdapter(Model).validate_python(env.get("SOC_MODEL", "none"))
    client = None
    if model == "simulated":
        client = FakeInferenceClient('{"triage": "TruePositive"}')
    elif model == "local":
        client = LocalChatClient.from_url(
            env.get("INFERENCE_URL", "http://127.0.0.1:8081/v1"),
            env.get("SOC_MODEL_NAME", "Qwen/Qwen2.5-3B-Instruct"),
        )
    driver = AsyncGraphDatabase.driver(
        env.get("NEO4J_URI", "bolt://127.0.0.1:7687"),
        auth=(env.get("NEO4J_USERNAME", "neo4j"), env.get("NEO4J_PASSWORD", "")),
        connection_timeout=3,
        max_transaction_retry_time=0,
    )
    audit = Path(env.get("AUDIT_LOG", ROOT.parent / ".local/audit/web.jsonl"))
    gate = AuditedGate(ActionGate(), AuditLog(audit))
    graph = GraphRetriever(driver)
    # A classifier trained on GUIDE verdicts cannot supply free-text hypotheses.
    investigate = model == "local" and env.get("SOC_TRIAGE_ONLY") != "1"
    rule = DetectorRule.load()
    catalog = ThreatCatalog.load()

    def workflow_for(mode: RetrievalMode) -> CompiledStateGraph:
        """Isolate each search's mutable citation metadata, sharing the audit gate."""
        return build_soc_workflow(
            triage=TriageAgent(rule, client=client),
            knowledge_graph=KnowledgeGraphAgent(graph),
            threat_intelligence=ThreatIntelligenceAgent(catalog),
            # The first documentary query opens the CPU embedding session.
            rag=RagAgent(
                graph if mode == "graph" else LocalSearch(mode, driver),
                timeout_s=45 if mode in ("vector", "hybrid") else 15,
            ),
            investigation=InvestigationAgent(client if investigate else None),
            response=ResponseAgent(gate.propose),
            driver=driver,
        )

    train = Path(
        env.get("GUIDE_TRAIN", ROOT.parent / "datasets/processed/guide_v1/train.jsonl")
    )
    return Desk(
        workflow_for("graph"),
        gate,
        audit,
        queue=load_queue(),
        train=train,
        model=model,
        workflow_for=workflow_for,
    )
