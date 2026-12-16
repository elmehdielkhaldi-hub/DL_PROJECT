"""Exercise shared contracts without a retrieval backend or a language model."""

import asyncio

import pytest
from pydantic import ValidationError

from app.agents.state import AgentState
from app.contracts import Alert, Evidence, RetrievalMode, RetrievalResult
from app.inference.client import InferenceClient
from app.inference.fake import FakeInferenceClient
from app.rag.base import Retriever

VECTOR_EVIDENCE = Evidence(source_id="runbook", kind="vector", content="Review logs")
GRAPH_EVIDENCE = Evidence(source_id="demo-host", kind="graph", content="Related host")


@pytest.mark.parametrize(
    ("mode", "evidence"),
    [
        ("no_rag", []),
        ("vector", [VECTOR_EVIDENCE]),
        ("graph", [GRAPH_EVIDENCE]),
        ("hybrid", [GRAPH_EVIDENCE, VECTOR_EVIDENCE]),
        ("hybrid", [VECTOR_EVIDENCE]),
    ],
)
def test_retrieval_result_preserves_order_and_provenance(
    mode: RetrievalMode, evidence: list[Evidence]
) -> None:
    result = RetrievalResult(mode=mode, evidence=evidence)

    assert RetrievalResult.model_validate_json(result.model_dump_json()) == result
    assert result.evidence == evidence


@pytest.mark.parametrize("mode", ["no_rag", "vector", "graph", "hybrid"])
def test_retrieval_modes_allow_a_result_with_no_matches(mode: RetrievalMode) -> None:
    assert RetrievalResult(mode=mode).evidence == []


@pytest.mark.parametrize(
    ("mode", "item", "message"),
    [
        ("no_rag", GRAPH_EVIDENCE, "No-RAG results"),
        ("vector", GRAPH_EVIDENCE, "matching evidence kinds"),
        ("graph", VECTOR_EVIDENCE, "matching evidence kinds"),
    ],
)
def test_retrieval_modes_reject_incompatible_evidence(
    mode: RetrievalMode, item: Evidence, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        RetrievalResult(mode=mode, evidence=[item])


def test_future_nodes_can_use_both_interfaces_from_the_initial_state() -> None:
    alert = Alert.model_validate(
        {
            "id": "test-alert",
            "observed_at": "2026-12-16T19:00:00Z",
            "source": "fixture",
            "title": "Demo alert",
            "severity": "low",
            "asset": "demo-host",
        }
    )

    class FixtureRetriever:
        async def retrieve(
            self, alert: Alert, *, query: str, top_k: int
        ) -> RetrievalResult:
            assert (alert.id, query, top_k) == ("test-alert", "Review logs", 1)
            return RetrievalResult(mode="vector", evidence=[VECTOR_EVIDENCE])

    async def generate_text(
        state: AgentState, retriever: Retriever, client: InferenceClient
    ) -> str:
        state["retrieval"] = await retriever.retrieve(
            state["alert"], query="Review logs", top_k=1
        )
        return await client.generate(
            state["retrieval"].evidence[0].content,
            system_prompt="Summarize the evidence.",
            max_tokens=20,
            temperature=0.0,
        )

    state: AgentState = {"alert": alert}
    client = FakeInferenceClient("Synthetic analysis")

    assert AgentState.__required_keys__ == {"alert"}
    assert AgentState.__optional_keys__ == {"retrieval", "assessment"}
    assert asyncio.run(generate_text(state, FixtureRetriever(), client)) == (
        "Synthetic analysis"
    )
    assert state["retrieval"].evidence == [VECTOR_EVIDENCE]
    assert "assessment" not in state
    assert asyncio.run(client.generate("Another prompt")) == "Synthetic analysis"
