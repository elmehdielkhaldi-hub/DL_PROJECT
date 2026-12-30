"""Separate observations from a single optional hypothesis."""

import asyncio
import logging
import math
from datetime import datetime
from typing import NotRequired, TypedDict

from pydantic import BaseModel, Field, TypeAdapter

from app.agents.threat_intelligence import ThreatIntelligenceState
from app.contracts import Alert, Evidence, RetrievalResult
from app.inference.client import InferenceClient
from app.llmops.langfuse import prompt_version
from app.security.audit import redact
from app.security.output_guard import check_assessment
from app.threat_intel import ThreatEvidence

from .prompt import MAX_TOKENS, SYSTEM, VERSION, build_prompt
from .timeline import Correlation, Event, SharedLink, correlate

logger = logging.getLogger(__name__)
_LINKS = TypeAdapter(list[SharedLink])
# Keep the prompt short: one passage holds up to 180 words.
MAX_PASSAGES = 2


class InvestigationState(ThreatIntelligenceState):
    first_seen: NotRequired[dict[str, datetime | str]]
    last_seen: NotRequired[dict[str, datetime | str]]
    shared_links: NotRequired[dict[str, list[SharedLink]]]
    investigation: NotRequired[str]


class InvestigationUpdate(TypedDict):
    investigation: str


class Observation(BaseModel):
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class Investigation(BaseModel):
    timeline: list[Event]
    correlations: list[Correlation] = Field(default_factory=list)
    facts: list[Observation]
    hypotheses: list[Observation]


def _sources(state: InvestigationState) -> list[Evidence]:
    sources = [
        Evidence.model_validate(item) for item in state.get("graph_evidence", [])
    ]
    if any(item.kind != "graph" for item in sources):
        raise ValueError("Expected graph evidence")
    sources.extend(
        ThreatEvidence.model_validate(item) for item in state.get("threat_evidence", [])
    )
    if retrieval := state.get("retrieval"):
        # Graph evidence of a hybrid search is already read by the graph agent.
        found = RetrievalResult.model_validate(retrieval).evidence
        sources.extend([e for e in found if e.kind == "vector"][:MAX_PASSAGES])
    if len({e.source_id for e in sources}) != len(sources):
        raise ValueError("Duplicate source ID")
    for entry in sources:
        key = entry.source_id
        if not key.strip() or not entry.content.strip() or redact(key) != key:
            raise ValueError("Invalid investigation evidence")
    return sources


def _observations(
    state: InvestigationState, alert: Alert, sources: list[Evidence]
) -> Investigation:
    starts = state.get("first_seen", {})
    ends = state.get("last_seen", {})
    anchor = Event(
        alert_id=alert.id, observed_at=alert.observed_at, last_seen=ends.get(alert.id)
    )
    events = [anchor]
    correlations = []
    org = alert.id.partition("-")[0]
    for source in sources:
        if source.kind != "graph" or not source.source_id.startswith("guide:alert:"):
            continue
        key = source.source_id.removeprefix("guide:alert:")
        if not key or key == alert.id or key.partition("-")[0] != org:
            raise ValueError("Invalid GUIDE neighbor")
        event = None
        if key in starts:
            event = Event(
                alert_id=key, observed_at=starts[key], last_seen=ends.get(key)
            )
            events.append(event)
        links = _LINKS.validate_python(state.get("shared_links", {}).get(key, []))
        if any(link.example_id.partition(":")[0] != org for link in links):
            raise ValueError("Entity outside the alert organization")
        correlations.append(correlate(anchor, event, key, links))
    return Investigation(
        timeline=sorted(events, key=lambda e: (e.observed_at, e.alert_id)),
        correlations=correlations,
        facts=[
            Observation(text=redact(e.content), evidence_ids=[e.source_id])
            for e in sources
        ],
        hypotheses=[],
    )


class InvestigationAgent:
    """Return a partial update. Only the optional hypothesis uses inference."""

    def __init__(self, client: InferenceClient | None = None, *, timeout_s: float = 15):
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("Invalid investigation timeout")
        self.timeout_s = timeout_s
        self.client = client

    async def __call__(self, state: InvestigationState) -> InvestigationUpdate:
        alert = Alert.model_validate(state["alert"])
        sources = _sources(state)
        report = _observations(state, alert, sources)
        logger.info(
            "Investigation: %d events, %d facts", len(report.timeline), len(sources)
        )
        if self.client is not None and sources:
            prompt = build_prompt(alert, report)
            logger.info("Investigation inference: %s", VERSION)
            try:
                async with asyncio.timeout(self.timeout_s) as deadline:
                    with prompt_version(VERSION, deadline=deadline):
                        raw = await self.client.generate(
                            prompt,
                            system_prompt=SYSTEM,
                            max_tokens=MAX_TOKENS,
                            temperature=0.0,
                        )
                checked = check_assessment(raw, alert, sources)
                report.hypotheses.append(
                    Observation(
                        text=checked.summary.strip(), evidence_ids=checked.evidence_ids
                    )
                )
            except Exception as exc:
                logger.error("Investigation failed (%s)", type(exc).__name__)
                raise
        return {"investigation": report.model_dump_json()}
