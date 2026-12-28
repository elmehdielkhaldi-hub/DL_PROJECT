"""Compare the model with the detector rule. The analyst always decides."""

import asyncio
import logging
import math
from http.client import HTTPException
from typing import Literal, NotRequired, TypedDict

from pydantic import BaseModel, ConfigDict, ValidationError

from app.agents.state import AgentState
from app.contracts import Alert
from app.inference.client import InferenceClient

from .prompt import MAX_TOKENS, SYSTEM, VERSION, build_prompt
from .rule import DetectorRule, Grade
from .summary import SummaryRefused, check_summary, main_detector

logger = logging.getLogger(__name__)

Status = Literal[
    "agreement",
    "disagreement",
    "rule_only",
    "model_only",
    "no_opinion",
    "summary_refused",
]
Priority = Literal["low", "medium", "high"]


class Triage(BaseModel):
    """A proposal. `grade` is never a final decision."""

    grade: Grade | None
    priority: Priority
    status: Status
    model_grade: Grade | None = None
    rule_grade: Grade | None = None
    model_error: Literal["invalid_answer", "unavailable"] | None = None
    prompt_version: str = VERSION
    reason: str


class TriageState(AgentState):
    """Local extension until the teams integrate the shared workflow."""

    incident_summary: NotRequired[str]
    triage: NotRequired[Triage]


class TriageUpdate(TypedDict):
    triage: Triage


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    triage: Grade


def _priority(model: Grade | None, rule: Grade | None) -> Priority:
    """One opinion of a real attack is enough to look at the incident first."""
    if "TruePositive" in (model, rule):
        return "high"
    return "low" if model is not None and model == rule else "medium"


def _decide(model: Grade | None, rule: Grade | None) -> tuple[Status, str]:
    if model is None and rule is None:
        return "no_opinion", "Aucun avis disponible. À classer par l’analyste."
    if model is None:
        return "rule_only", f"Règle du détecteur seule : {rule}."
    if rule is None:
        return "model_only", f"Détecteur inconnu, avis du modèle seul : {model}."
    if model == rule:
        return "agreement", f"Le modèle et la règle du détecteur proposent {rule}."
    return (
        "disagreement",
        f"Désaccord : le modèle propose {model}, la règle du détecteur {rule}. "
        "À vérifier par l’analyste.",
    )


class TriageAgent:
    """Single-pass node. The caller owns the optional model client."""

    def __init__(
        self,
        rule: DetectorRule,
        *,
        client: InferenceClient | None = None,
        timeout_s: float = 120,
    ) -> None:
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be finite and positive")
        self.rule = rule
        self.client = client
        self.timeout_s = timeout_s

    async def _ask_model(self, summary: str) -> tuple[Grade | None, str | None]:
        """Return the grade, or why there is none. A model failure is never hidden."""
        if self.client is None:
            return None, None
        try:
            async with asyncio.timeout(self.timeout_s):
                raw = await self.client.generate(
                    build_prompt(summary),
                    system_prompt=SYSTEM,
                    max_tokens=MAX_TOKENS,
                    temperature=0.0,
                )
        # TimeoutError is an OSError. A cut or invalid HTTP reply is an HTTPException.
        except (OSError, RuntimeError, HTTPException) as exc:
            logger.warning("Triage model unavailable (%s)", type(exc).__name__)
            return None, "unavailable"
        try:
            return _Answer.model_validate_json(raw.strip()).triage, None
        except ValidationError:
            logger.warning("Triage model answer refused")
            return None, "invalid_answer"

    async def __call__(self, state: TriageState) -> TriageUpdate:
        Alert.model_validate(state["alert"])
        try:
            summary = check_summary(state.get("incident_summary"))
        except SummaryRefused:
            logger.warning("Incident summary refused before inference")
            result = Triage(
                grade=None,
                priority="high",
                status="summary_refused",
                reason="Résumé absent ou non conforme : rien n’a été envoyé au modèle. "
                "À examiner par l’analyste.",
            )
            return {"triage": result}
        rule = self.rule.grade(main_detector(summary))
        model, error = await self._ask_model(summary)
        status, reason = _decide(model, rule)
        if error:
            cause = "indisponible" if error == "unavailable" else "illisible"
            reason = f"Modèle {cause}. {reason}"
        logger.info("Triage complete, status=%s", status)
        # The rule comes first because it scored higher than every tested model.
        result = Triage(
            grade=rule or model,
            priority=_priority(model, rule),
            status=status,
            model_grade=model,
            rule_grade=rule,
            model_error=error,
            reason=reason,
        )
        return {"triage": result}
