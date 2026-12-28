"""Response agent tests: cited plan, pending actions, no way to approve."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

import demo_response
from app.agents.response import ResponseAgent, ResponsePlan
from app.agents.response.entities import read_shared_entities
from app.agents.response.workflow import build_response
from app.agents.triage import Triage
from app.contracts import Evidence
from app.security.audit import AuditedGate, AuditLog, verify
from app.security.tools import ActionGate, ActionRefused
from app.threat_intel import ThreatEvidence
from demo_graph import demo_alert

ALERT = "7-42:101"


TRUE = "TruePositive"
FALSE = "FalsePositive"


def triage(
    grade=TRUE, status="agreement", priority="high", *, model=TRUE, rule=TRUE
) -> Triage:
    return Triage(
        grade=grade,
        status=status,
        priority=priority,
        model_grade=model,
        rule_grade=rule,
        reason="Raison.",
    )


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
        # 7:1 is the first account of one alert, but only 7:9 links both alerts.
        "shared_entities": {
            neighbors[0]: {"user": ["7:1", "7:9"], "host": ["7:5"]},
            neighbors[1]: {"user": ["7:2", "7:9"]},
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
        ("open_ticket", {"incident_id": "7-42"}),
        ("disable_account", {"account_id": "7:9"}),
        ("isolate_host", {"host_id": "7:5"}),
    ]
    assert plan.pending_actions[1].evidence_ids == [
        "guide:alert:7-42:102",
        "guide:alert:7-43:103",
    ]


@pytest.mark.parametrize(
    ("result", "actions"),
    [
        (triage(status="disagreement", model=FALSE), ["open_ticket"]),
        (triage(status="rule_only", model=None), ["open_ticket"]),
        (triage(status="model_only", rule=None), ["open_ticket"]),
        (triage(None, "summary_refused", model=None, rule=None), ["open_ticket"]),
        (triage(FALSE, "disagreement", "medium", model=FALSE), ["open_ticket"]),
        (triage(FALSE, priority="low", model=FALSE, rule=FALSE), []),
        # Inconsistent states: the status says "agreement", the grades do not.
        (triage(model=FALSE), ["open_ticket"]),
        (triage(rule=FALSE), ["open_ticket"]),
        (triage(model=None), ["open_ticket"]),
        (triage(rule=None), ["open_ticket"]),
        (triage(FALSE), ["open_ticket"]),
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


def test_missing_entities_allow_only_a_ticket(gate) -> None:
    state = sample()
    del state["shared_entities"]
    assert [a.action for a in respond(gate, state).pending_actions] == ["open_ticket"]


def test_alert_that_cites_itself_allows_no_containment(gate) -> None:
    own = Evidence(kind="graph", source_id=f"guide:alert:{ALERT}", content="Lien.")
    state = sample(graph_evidence=[own], shared_entities={ALERT: {"user": ["7:9"]}})
    assert [a.action for a in respond(gate, state).pending_actions] == ["open_ticket"]


def test_ticket_names_the_incident_and_audit_keeps_the_alert(gate, tmp_path) -> None:
    ticket = respond(gate, sample()).pending_actions[0]
    assert ticket.parameters == {"incident_id": "7-42"}
    first = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()[0]
    assert json.loads(first)["alert_id"] == ALERT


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
    state["shared_entities"] = {"7-42:102": {"ip": ["1.2.3.4 && reboot"]}}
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


def fake_driver(rows: list[dict]) -> tuple[MagicMock, AsyncMock]:
    driver = MagicMock()
    session = driver.session.return_value.__aenter__.return_value
    session.run = AsyncMock()
    session.run.return_value.data = AsyncMock(return_value=rows)
    return driver, session


def test_workflow_reads_every_shared_entity_from_the_graph(gate) -> None:
    driver, session = fake_driver(
        [
            {"neighbor": "7-42:102", "kind": "user", "entity_ids": ["7:9", "7:1"]},
            {"neighbor": "7-43:103", "kind": "user", "entity_ids": ["7:2", "7:9"]},
        ]
    )
    state = sample()
    del state["shared_entities"]
    workflow = build_response(ResponseAgent(gate.propose), driver=driver)
    plan = asyncio.run(workflow.ainvoke(state))["response"]
    assert plan.pending_actions[1].parameters == {"account_id": "7:9"}
    assert len(plan.pending_actions[1].evidence_ids) == 2
    driver.session.assert_called_once_with(database="neo4j", default_access_mode="READ")
    assert session.run.await_args.kwargs == {
        "anchor": ALERT,
        "ids": ["7-42:102", "7-43:103"],
    }


def test_no_related_alert_means_no_query() -> None:
    driver, _ = fake_driver([])
    assert asyncio.run(read_shared_entities(driver, ALERT, [])) == {}
    driver.session.assert_not_called()


def test_demo_keeps_triage_after_the_investigation_workflow(gate, monkeypatch) -> None:
    driver, _ = fake_driver(
        [{"neighbor": "7-42:102", "kind": "user", "entity_ids": ["7:9"]}]
    )
    connection = MagicMock()
    connection.__aenter__.return_value = driver
    state = sample()
    # Like the real workflow, return only the fields of its own state.
    found = {key: state[key] for key in ("alert", "graph_evidence", "threat_evidence")}
    investigation = MagicMock(ainvoke=AsyncMock(return_value=found))
    monkeypatch.setattr(demo_response, "local_driver", lambda: connection)
    monkeypatch.setattr(demo_response, "alert_techniques", AsyncMock(return_value=[]))
    monkeypatch.setattr(
        demo_response, "build_investigation", lambda *a, **k: investigation
    )
    result = asyncio.run(
        demo_response.respond_with_graph(
            ResponseAgent(gate.propose),
            {"alert": state["alert"], "triage": state["triage"]},
        )
    )
    actions = [a.action for a in result["response"].pending_actions]
    assert actions == ["open_ticket", "disable_account"]
