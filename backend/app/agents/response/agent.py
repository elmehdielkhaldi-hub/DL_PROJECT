"""Prepare a response plan. Every action stays pending until a human decides."""

import logging
from collections.abc import Sequence
from typing import NotRequired, Protocol, TypedDict

from pydantic import BaseModel, TypeAdapter

from app.agents.investigation import InvestigationState
from app.agents.triage import Triage
from app.contracts import Alert, Evidence, RetrievalResult
from app.security.audit import redact
from app.security.tools import ActionRefused
from app.threat_intel import ThreatEvidence

from .entities import SharedEntities
from .policy import VERSION, Proposal, Recommendation, recommend, select_actions

logger = logging.getLogger(__name__)
_SHARED = TypeAdapter(SharedEntities)


class Propose(Protocol):
    """`AuditedGate.propose`. The agent never receives `approve` or `execute`."""

    def __call__(
        self,
        payload: str | dict,
        *,
        alert_id: str,
        prompt_version: str | None = None,
        evidence_ids: Sequence[str] = (),
        actor: str = "model",
    ) -> str: ...


class PendingAction(Proposal):
    request_id: str


class ResponsePlan(BaseModel):
    policy_version: str = VERSION
    recommendations: list[Recommendation]
    pending_actions: list[PendingAction]
    refused_actions: list[Proposal]


class ResponseState(InvestigationState):
    """Local extension until the teams integrate the shared workflow."""

    triage: NotRequired[Triage]
    shared_entities: NotRequired[SharedEntities]
    response: NotRequired[ResponsePlan]


class EntitiesUpdate(TypedDict):
    shared_entities: SharedEntities


class ResponseUpdate(TypedDict):
    response: ResponsePlan


class ResponseAgent:
    """Deterministic node. Running it twice creates two sets of requests."""

    def __init__(self, propose: Propose) -> None:
        self.propose = propose

    async def __call__(self, state: ResponseState) -> ResponseUpdate:
        alert = Alert.model_validate(state["alert"])
        triage = Triage.model_validate(state["triage"])
        evidence: list[Evidence] = [
            Evidence.model_validate(item) for item in state.get("graph_evidence", [])
        ]
        evidence += [
            ThreatEvidence.model_validate(item)
            for item in state.get("threat_evidence", [])
        ]
        if retrieval := state.get("retrieval"):
            found = RetrievalResult.model_validate(retrieval).evidence
            evidence += [item for item in found if item.kind == "vector"]
        known = {item.source_id for item in evidence}
        # Contain an entity only if the plan can cite another alert that shares it.
        shared = {
            neighbor: entities
            for neighbor, entities in _SHARED.validate_python(
                state.get("shared_entities", {})
            ).items()
            if neighbor != alert.id and f"guide:alert:{neighbor}" in known
        }
        pending, refused = [], []
        for item in select_actions(alert, triage, shared):
            try:
                request_id = self.propose(
                    {"action": item.action, "parameters": item.parameters},
                    alert_id=alert.id,
                    prompt_version=VERSION,
                    evidence_ids=item.evidence_ids,
                    actor="response_agent",
                )
            except ActionRefused:
                logger.warning("Response action refused (%s)", item.action)
                refused.append(item)
                continue
            pending.append(PendingAction(**item.model_dump(), request_id=request_id))
        recommendations = [
            Recommendation(text=redact(item.text), evidence_ids=item.evidence_ids)
            for item in recommend(triage, evidence)
        ]
        logger.info("Response plan ready, %d pending actions", len(pending))
        plan = ResponsePlan(
            recommendations=recommendations,
            pending_actions=pending,
            refused_actions=refused,
        )
        return {"response": plan}
