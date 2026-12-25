"""Validate a model assessment before it is shown, stored or used by an agent."""

import json
from collections.abc import Sequence

from pydantic import ConfigDict, Field, ValidationError

from app.contracts import Alert, Assessment, Evidence
from app.security.audit import redact
from app.threat_intel import find_indicators


class OutputRefused(Exception):
    """The model answer cannot be trusted as written."""


class _StrictAssessment(Assessment):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=4000)
    recommendation: str = Field(min_length=1, max_length=4000)


def check_assessment(
    raw: str, alert: Alert, evidence: Sequence[Evidence]
) -> Assessment:
    """Return a redacted assessment whose sources were really supplied.

    An ATT&CK or CVE identifier must appear in the alert title or in a source that
    the answer cites. A wrong conclusion written from real sources is not detected.
    """
    try:
        result = _StrictAssessment.model_validate_json(raw)
    except ValidationError as exc:
        raise OutputRefused("The answer does not respect the schema.") from exc
    supplied = {item.source_id for item in evidence}
    if set(result.evidence_ids) - supplied:
        raise OutputRefused("The answer cites a source that was not supplied.")
    if supplied and not result.evidence_ids:
        raise OutputRefused("The answer cites no source.")
    cited = [item for item in evidence if item.source_id in result.evidence_ids]
    context = json.dumps(
        [alert.title, *(f"{e.source_id} {e.content}" for e in cited)],
        ensure_ascii=False,
    )
    known = set(find_indicators(context))
    known |= {key.split(".")[0] for key in known}
    if set(find_indicators(f"{result.summary} {result.recommendation}")) - known:
        raise OutputRefused("The answer names a technique or CVE that is not cited.")
    return Assessment(
        summary=redact(result.summary),
        severity=result.severity,
        evidence_ids=result.evidence_ids,
        recommendation=redact(result.recommendation),
    )
