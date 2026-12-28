"""Response agent tests: cited plan, pending actions, no way to approve."""

import asyncio
import json

import pytest

from app.agents.response import ResponseAgent, ResponsePlan
from app.agents.response.workflow import build_response
from app.agents.triage import Triage
from app.contracts import Evidence
from app.security.audit import AuditedGate, AuditLog, verify
from app.security.tools import ActionGate, ActionRefused
from app.threat_intel import ThreatEvidence
from demo_graph import demo_alert

ALERT = "7-42:101"


def triage(grade="TruePositive", status="agreement", priority="high") -> Triage:
    return Triage(grade=grade, status=status, priority=priority, reason="Raison.")


def link(kind: str, entity: str) -> dict:
    return {"kind": kind, "shared_count": 1, "example_id": entity}


def sample(result: Triage | None = None, **changes) -> dict:
    neighbors = ("7-42:102", "7-43:103")
    return {
        "alert": demo_alert(ALERT),
        "triage": result or triage(),
        "graph_evidence": [
            *(
                Evidence(kind="graph", source_id=f"guide:alert:{n}", content="Lien.")
                for n in neighbors
            ),
            Evidence(kind="graph", source_id="attack:T1078:M1032", content="MFA."),
            Evidence(kind="graph", source_id="attack:T1078:TA0001", content="Tactique"),
        ],
        "threat_evidence": [
            ThreatEvidence(
                source_id="kev:CVE-2021-44228", content="Faille.", url="https://x.test"
            )
        ],
        "shared_links": {
            neighbors[0]: [link("user", "7:9"), link("host", "7:1")],
            neighbors[1]: [link("user", "7:9"), link("user", "7:2")],
        },
        **changes,
    }


@pytest.fixture
def gate(tmp_path) -> AuditedGate:
    return AuditedGate(ActionGate(), AuditLog(tmp_path / "audit.jsonl"))


def respond(gate: AuditedGate, state: dict) -> ResponsePlan:
    return asyncio.run(ResponseAgent(gate.propose)(state))["response"]


def test_confirmed_attack_proposes_the_most_shared_entity(gate) -> None:
    plan = respond(gate, sample())
    assert [(a.action, a.parameters) for a in plan.pending_actions] == [
        ("open_ticket", {"incident_id": ALERT}),
        ("disable_account", {"account_id": "7:9"}),
        ("isolate_host", {"host_id": "7:1"}),
    ]
    assert plan.pending_actions[1].evidence_ids == [
        "guide:alert:7-42:102",
        "guide:alert:7-43:103",
    ]


@pytest.mark.parametrize(
    ("result", "actions"),
    [
        (triage(status="disagreement"), ["open_ticket"]),
        (triage(status="rule_only"), ["open_ticket"]),
        (triage(status="model_only"), ["open_ticket"]),
        (triage(None, "summary_refused"), ["open_ticket"]),
        (triage("FalsePositive", "disagreement", "medium"), ["open_ticket"]),
        (triage("BenignPositive", priority="low"), []),
    ],
)
def test_no_containment_without_two_opinions(gate, result, actions) -> None:
    plan = respond(gate, sample(result))
    assert [a.action for a in plan.pending_actions] == actions


def test_recommendations_cite_supplied_sources(gate) -> None:
    plan = respond(gate, sample())
    cited = [key for item in plan.recommendations for key in item.evidence_ids]
    assert cited == [
        "kev:CVE-2021-44228",
        "guide:alert:7-42:102",
        "guide:alert:7-43:103",
        "attack:T1078:M1032",
    ]


def test_link_without_evidence_is_ignored(gate) -> None:
    plan = respond(gate, sample(graph_evidence=[], threat_evidence=[]))
    assert [a.action for a in plan.pending_actions] == ["open_ticket"]


def test_nothing_runs_before_a_human_approves(gate, tmp_path) -> None:
    request = respond(gate, sample()).pending_actions[1].request_id
    with pytest.raises(ActionRefused):
        gate.execute(request)
    gate.approve(request, "Amine")
    assert gate.execute(request).action == "disable_account"
    path = tmp_path / "audit.jsonl"
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert verify(path)[0] == len(lines)
    assert [line["actor"] for line in lines[:3]] == ["response_agent"] * 3
    assert lines[1]["prompt_version"] == "response_policy_v1"


def test_hostile_identifiers_are_refused_not_executed(gate) -> None:
    state = sample()
    state["alert"] = demo_alert("7; rm -rf /")
    state["shared_links"]["7-43:103"] = []
    state["shared_links"]["7-42:102"] = [link("ip", "1.2.3.4 && reboot")]
    plan = respond(gate, state)
    assert not plan.pending_actions
    assert [a.action for a in plan.refused_actions] == ["open_ticket", "block_ip"]


def test_known_secret_is_masked_in_recommendations(gate) -> None:
    state = sample()
    state["graph_evidence"][0].content = "password=pass-42"
    assert "pass-42" not in respond(gate, state).model_dump_json()


def test_missing_triage_stops_the_node(gate) -> None:
    state = sample()
    del state["triage"]
    with pytest.raises(KeyError):
        respond(gate, state)


def test_workflow_keeps_the_input_state(gate) -> None:
    state = sample()
    result = asyncio.run(build_response(ResponseAgent(gate.propose)).ainvoke(state))
    assert result["triage"] == state["triage"]
    assert len(result["response"].pending_actions) == 3
