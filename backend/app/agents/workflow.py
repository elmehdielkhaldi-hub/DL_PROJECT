"""The six SOC agents in one LangGraph run, from the alert to pending actions.

Triage and Response must succeed. Any other step may fail: the failure is recorded,
and the next steps continue with the evidence that was really collected.
"""

import logging
import operator
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from neo4j import AsyncDriver
from pydantic import BaseModel

from app.contracts import Alert, Assessment
from app.llmops.langfuse import observe
from app.security.output_guard import OutputRefused

from .investigation import Investigation, InvestigationAgent, InvestigationState
from .investigation.agent import InvestigationUpdate
from .investigation.workflow import neighbor_ids, read_timeline
from .knowledge_graph import KnowledgeGraphAgent
from .rag import RagAgent, RagState
from .response import ResponseAgent, ResponseState
from .response.entities import read_shared_entities
from .threat_intelligence import ThreatIntelligenceAgent
from .triage import TriageAgent, TriageState

logger = logging.getLogger(__name__)


class StepFailure(BaseModel):
    """What failed, without the error message: it may quote the alert."""

    step: str
    reason: Literal["refused", "timeout", "failed"]
    error: str


class SocState(ResponseState, RagState, TriageState):
    """Every field of the six agents. `failures` is empty for a complete run."""

    failures: NotRequired[Annotated[list[StepFailure], operator.add]]


class ConclusionUpdate(TypedDict):
    assessment: Assessment


Node = Callable[[SocState], Awaitable[dict]]
Investigate = Callable[[InvestigationState], Awaitable[InvestigationUpdate]]


def _failure(step: str, exc: Exception) -> StepFailure:
    reason = "failed"
    if isinstance(exc, OutputRefused):
        reason = "refused"
    elif isinstance(exc, TimeoutError):
        reason = "timeout"
    logger.warning("SOC step %s: %s (%s)", step, reason, type(exc).__name__)
    return StepFailure(step=step, reason=reason, error=type(exc).__name__)


def _optional(step: str, node: Node, fallback: Node | None = None) -> Node:
    """Record a failure instead of losing the results of the other agents."""

    async def run(state: SocState) -> dict:
        try:
            return await node(state)
        except Exception as exc:
            update = {"failures": [_failure(step, exc)]}
        if fallback is not None:
            try:
                update |= await fallback(state)
            except Exception as exc:
                update["failures"].append(_failure(f"{step}_fallback", exc))
        return update

    return run


def conclude(state: SocState) -> ConclusionUpdate:
    """Fill the shared Assessment without any model, so that it adds no claim."""
    triage, plan = state["triage"], state["response"]
    summary, sources = triage.reason, []
    if raw := state.get("investigation"):
        report = Investigation.model_validate_json(raw)
        for item in report.hypotheses:
            summary += f" Hypothèse à vérifier : {item.text}"
            sources += item.evidence_ids
    sources += [key for item in plan.recommendations for key in item.evidence_ids]
    if failures := state.get("failures"):
        steps = ", ".join(dict.fromkeys(item.step for item in failures))
        summary += f" Analyse incomplète, étapes en échec : {steps}."
    count = len(plan.pending_actions)
    recommendation = (
        f"Valider ou rejeter {count} action(s) proposée(s)."
        if count
        else "Aucune action proposée. Relire les recommandations."
    )
    return {
        "assessment": Assessment(
            summary=summary,
            severity=triage.priority,
            evidence_ids=list(dict.fromkeys(sources)),
            recommendation=recommendation,
        )
    }


def build_soc_workflow(
    *,
    triage: TriageAgent,
    knowledge_graph: KnowledgeGraphAgent,
    threat_intelligence: ThreatIntelligenceAgent,
    rag: RagAgent,
    investigation: Investigate,
    response: ResponseAgent,
    driver: AsyncDriver,
    database: str = "neo4j",
) -> CompiledStateGraph:
    """Compile one linear pass. The caller owns the driver and the approval gate.

    The initial state needs `alert`, and `incident_summary` for a complete triage.
    The run ends before any human decision.
    """

    @observe("Triage")
    async def classify(state: SocState) -> dict:
        return await triage(state)

    @observe("Knowledge Graph")
    async def search_graph(state: SocState) -> dict:
        return await knowledge_graph(state)

    @observe("Threat Intelligence")
    async def enrich(state: SocState) -> dict:
        return await threat_intelligence(state)

    @observe("RAG")
    async def search_documents(state: SocState) -> dict:
        return await rag(state)

    @observe("Timeline", "tool")
    async def timeline(state: SocState) -> dict:
        return await read_timeline(state, driver, database)

    @observe("Investigation")
    async def investigate(state: SocState) -> dict:
        return await investigation(state)

    @observe("Shared entities", "tool")
    async def read_entities(state: SocState) -> dict:
        alert_id = Alert.model_validate(state["alert"]).id
        ids = [key for key in neighbor_ids(state) if key != alert_id]
        shared = await read_shared_entities(driver, alert_id, ids, database=database)
        return {"shared_entities": shared}

    @observe("Response")
    async def respond(state: SocState) -> dict:
        return await response(state)

    async def close(state: SocState) -> ConclusionUpdate:
        return conclude(state)

    steps: list[tuple[str, Node]] = [
        ("triage_incident", classify),
        ("knowledge_graph", _optional("knowledge_graph", search_graph)),
        ("threat_intelligence", _optional("threat_intelligence", enrich)),
        ("rag", _optional("rag", search_documents)),
        ("timeline", _optional("timeline", timeline)),
        # A refused answer keeps the facts: only the hypothesis is lost.
        ("investigate", _optional("investigate", investigate, InvestigationAgent())),
        ("read_entities", _optional("read_entities", read_entities)),
        ("respond", respond),
        ("conclude", close),
    ]
    builder = StateGraph(SocState)
    previous = START
    for name, node in steps:
        builder.add_node(name, node)
        builder.add_edge(previous, name)
        previous = name
    builder.add_edge(previous, END)
    return builder.compile()
