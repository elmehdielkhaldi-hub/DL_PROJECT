"""Shared state schema for the future SOC graph."""

from typing import NotRequired, TypedDict

from app.contracts import Alert, Assessment, RetrievalResult


class AgentState(TypedDict):
    """State for one alert investigation.

    The initial state requires only the alert. Later stages write the retrieval
    result and assessment as complete values. Keep model clients and service
    connections outside this data schema.
    """

    alert: Alert
    retrieval: NotRequired[RetrievalResult]
    assessment: NotRequired[Assessment]
