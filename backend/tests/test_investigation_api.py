"""Real LangGraph execution with an isolated retrieval and model boundary."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import investigation_api as api
from app.contracts import Evidence, RetrievalResult
from app.rag import local_search
from app.main import app
from app.security.rag_integrity import DocumentRejected
from test_guide_api import ALERT, BASE, api_request
from test_triage_agent import SUMMARY

URL = f"{BASE}/{ALERT}/investigation"


@pytest.fixture
def soc(setup, monkeypatch, tmp_path):
    gate = api.ReviewQueue(tmp_path / "audit.jsonl")
    monkeypatch.setattr(api, "_gate", lambda: gate)
    monkeypatch.setattr(api, "_summaries", lambda: {"14-21517": SUMMARY})
    monkeypatch.setattr(
        api.DetectorRule, "load", lambda: api.DetectorRule({"7": "TruePositive"})
    )
    setup[2].side_effect = ['{"triage":"FalsePositive"}', json.dumps(ANSWER)]
    return setup


def test_soc_end_to_end(soc):
    status, body = launch("?mode=soc")
    assert status == 200
    result = body["soc"]
    assert body["completed_steps"] == [
        "triage_incident",
        "knowledge_graph",
        "threat_intelligence",
        "rag",
        "timeline",
        "investigate",
        "read_entities",
        "respond",
        "conclude",
    ]
    assert result["triage"]["status"] == "disagreement"
    assert result["rag_mode"] == "graph" and not result["failures"]
    assert body["hypothesis_status"] == "accepted"
    assert [a["action"] for a in result["response"]["pending_actions"]] == [
        "open_ticket"
    ]
    assert "incident_summary" not in body and SUMMARY not in str(body)
    assert soc[2].await_count == 2


def test_soc_refusal_preserves_response_and_facts(soc):
    soc[2].side_effect = [TimeoutError(), "private"]
    soc[1].side_effect = [
        RetrievalResult(mode="graph", evidence=[]),
        RuntimeError("private"),
    ]
    status, body = launch("?mode=soc")
    assert status == 200
    assert body["soc"]["failures"] == {"rag": "failed", "investigate": "refused"}
    assert body["soc"]["triage"]["model_error"] == "unavailable"
    assert body["hypothesis_status"] == "refused"
    assert "respond" in body["completed_steps"] and "rag" not in body["completed_steps"]
    assert body["report"]["facts"] and not body["report"]["hypotheses"]
    assert "private" not in str(body)


def test_soc_missing_incident(soc, monkeypatch):
    monkeypatch.setattr(api, "_summaries", lambda: {})
    assert launch("?mode=soc")[0] == 503
    soc[2].assert_not_awaited()


@pytest.mark.parametrize("mode", ["no_rag", "graph", "vector", "hybrid"])
def test_soc_retrieval_modes(soc, monkeypatch, mode):
    vector = [
        Evidence(
            kind="vector", source_id=f"vector:nist-p0{i}:000000", content=f"NIST {i}"
        )
        for i in range(3)
    ]
    urls = {
        f"nist-p0{i}": f"https://nvlpubs.nist.gov/source.pdf#page={i + 1}"
        for i in range(3)
    }
    documents = AsyncMock()
    documents.retrieve.return_value = RetrievalResult(mode="vector", evidence=vector)
    monkeypatch.setattr(
        local_search,
        "open_documents",
        lambda: (documents, urls, {"T1595": "T1595 Active Scanning"}),
    )
    status, body = launch("?mode=soc&rag_mode=" + mode)
    assert status == 200
    result = body["soc"]
    assert result["rag_mode"] == result["requested_rag"] == mode
    assert not result["failures"]
    assert soc[1].await_count == (2 if mode in ("hybrid", "graph") else 1)
    if mode in ("vector", "hybrid"):
        documents.retrieve.assert_awaited_once()
        assert result["document_query"] == "T1595 Active Scanning"
        assert documents.retrieve.await_args.kwargs["query"] == result["document_query"]
        assert result["rag_sources"] == [item.source_id for item in vector]
        assert len(result["rag_evidence"]) == 3
        assert body["source_urls"][vector[2].source_id].endswith("#page=3")
        assert (
            sum(
                f["evidence_ids"][0].startswith("vector:")
                for f in body["report"]["facts"]
            )
            == 2
        )
    else:
        documents.retrieve.assert_not_awaited()
        assert result["rag_evidence"] == []


def test_unavailable_index_does_not_fall_back_to_graph(soc, monkeypatch):
    def missing():
        raise FileNotFoundError("private-index")

    monkeypatch.setattr(local_search, "open_documents", missing)
    status, body = launch("?mode=soc&rag_mode=hybrid")
    assert status == 200
    assert body["soc"]["failures"] == {"rag": "failed"}
    assert body["soc"]["rag_mode"] is None and not body["soc"]["rag_evidence"]
    assert body["soc"]["requested_rag"] == "hybrid"
    assert "private-index" not in str(body)
    assert body["report"]["facts"] and "respond" in body["completed_steps"]


def test_reject_unknown_and_unused_search_modes(setup):
    assert launch("?mode=soc&rag_mode=custom")[0] == 422
    assert launch("?mode=facts&rag_mode=hybrid")[0] == 422
    setup[2].assert_not_awaited()


SOURCE = "ti:attack:T1595"
ANSWER = {
    "summary": "Hypothèse à vérifier pour T1595.",
    "severity": "low",
    "recommendation": "Vérifier les journaux.",
    "evidence_ids": [SOURCE],
}


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.delenv("INVESTIGATION_LANGFUSE", raising=False)
    db = AsyncMock()
    db.execute_query.return_value = SimpleNamespace(
        records=[
            dict(
                id=ALERT,
                incident_id="14-21517",
                org_id="14",
                technique_ids=["T1595"],
                first_seen="2024-06-01T00:00:00Z",
                last_seen="2024-06-01T00:00:01Z",
            )
        ]
    )
    monkeypatch.setattr(app.state, "guide_driver", db, raising=False)
    monkeypatch.setattr(app.state, "qwen_lock", asyncio.Lock(), raising=False)
    retrieve = AsyncMock(return_value=RetrievalResult(mode="graph", evidence=[]))
    monkeypatch.setattr(api.GraphRetriever, "retrieve", retrieve)
    generate = AsyncMock(return_value=json.dumps(ANSWER))
    monkeypatch.setattr(api.LocalChatClient, "generate", generate)
    return db, retrieve, generate


def launch(suffix="?mode=qwen"):
    return asyncio.run(api_request(URL + suffix, "POST"))


def test_facts_only_by_default(setup):
    status, body = launch("")
    assert status == 200 and body["mode"] == "facts"
    assert body["completed_steps"] == [
        "knowledge_graph",
        "threat_intelligence",
        "timeline",
        "investigate",
    ]
    assert body["report"]["timeline"][0]["alert_id"] == ALERT
    assert body["report"]["facts"][0]["evidence_ids"] == [SOURCE]
    assert body["source_urls"][SOURCE].startswith("https://")
    assert body["hypothesis_status"] == "not_requested"
    assert body["report"]["hypotheses"] == [] and body["model"] is None
    setup[2].assert_not_awaited()


def test_verified_response_and_prompt(setup):
    status, body = launch()
    assert status == 200 and body["hypothesis_status"] == "accepted"
    assert body["report"]["hypotheses"] == [
        {"text": ANSWER["summary"], "evidence_ids": [SOURCE]}
    ]
    assert body["prompt_version"] == "investigation_v2"
    assert json.loads(setup[2].call_args.args[0])["alert"] == {"id": ALERT}


@pytest.mark.parametrize(
    "failure,expected",
    [
        (TimeoutError("private"), "timeout"),
        (ConnectionRefusedError("private"), "unavailable"),
        (RuntimeError("private"), "unavailable"),
        ("private", "refused"),
        (
            json.dumps({**ANSWER, "summary": "private", "evidence_ids": ["inconnue"]}),
            "refused",
        ),
    ],
)
def test_failure_keeps_only_verified_facts(setup, failure, expected):
    generate = setup[2]
    if isinstance(failure, str):
        generate.return_value = failure
    else:
        generate.side_effect = failure
    status, body = launch()
    assert status == 200 and body["hypothesis_status"] == expected
    assert body["completed_steps"][-1] == "timeline"
    assert body["report"]["facts"] and body["report"]["timeline"]
    assert not body["report"]["hypotheses"] and "private" not in str(body)
    generate.assert_awaited_once()


def test_no_evidence_skips_generation(setup):
    setup[0].execute_query.return_value.records[0]["technique_ids"] = []
    status, body = launch()
    assert status == 200 and body["hypothesis_status"] == "no_evidence"
    setup[2].assert_not_awaited()


def test_wrong_prefix_and_invalid_mode(setup):
    assert launch("?mode=other")[0] == 422
    assert asyncio.run(api_request(BASE + "/bad/investigation", "POST"))[0] == 422
    setup[0].execute_query.assert_not_awaited()
    setup[0].execute_query.return_value.records[0]["id"] += "1"
    assert launch()[0] == 404
    setup[2].assert_not_awaited()


def test_busy_model_does_not_block_facts(setup):
    asyncio.run(app.state.qwen_lock.acquire())
    assert launch()[0] == 429
    assert launch("")[0] == 200
    setup[2].assert_not_awaited()


def test_no_partial_report_on_graph_timeout(setup):
    setup[1].side_effect = TimeoutError("private")
    status, body = launch()
    assert status == 504 and "private" not in str(body)
    setup[2].assert_not_awaited()


def test_no_partial_report_on_integrity_failure(setup, monkeypatch):
    def reject():
        raise DocumentRejected("private")

    monkeypatch.setattr(api, "_catalog", reject)
    status, body = launch()
    assert status == 503 and "private" not in str(body)
    setup[2].assert_not_awaited()


def test_ma_inference_keeps_generation_and_classification_separate(monkeypatch):
    monkeypatch.setenv("INVESTIGATION_MA_INFERENCE", "1")
    monkeypatch.setenv("SOC_MODEL", "local")
    monkeypatch.setenv("INFERENCE_URL", "http://inference:8080/v1")
    monkeypatch.setenv("SOC_MODEL_NAME", "cybersoc-qwen-triage")
    assert api._clients("facts") == (None, None)
    hypothesis, triage = api._clients("soc")
    assert hypothesis is not None and triage is not None
    assert hypothesis.host == triage.host == "inference"
    assert hypothesis.without_lora and not triage.without_lora
