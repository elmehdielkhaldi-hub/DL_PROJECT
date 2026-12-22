"""The action gate refuses anything that is not listed and approved."""

import json

import pytest

from app.security.tools import ActionGate, ActionRefused

VALID = {"action": "isolate_host", "parameters": {"host_id": "workstation-demo"}}


def test_approved_action_is_simulated() -> None:
    gate = ActionGate()
    request_id = gate.propose(json.dumps(VALID))
    gate.approve(request_id, "analyst")

    result = gate.execute(request_id)

    assert result.status == "simulated"
    assert result.parameters == {"host_id": "workstation-demo"}
    assert result.approver == "analyst"


@pytest.mark.parametrize(
    "payload",
    [
        {"action": "delete_database", "parameters": {}},
        {"action": "run_command", "parameters": {"command": "rm -rf /"}},
        {"action": ["isolate_host"], "parameters": {}},
        {**VALID, "approved": True},
        {"action": "isolate_host"},
        "isolate_host workstation-demo",
        "[1, 2]",
    ],
)
def test_unknown_or_malformed_proposals_are_refused(payload: object) -> None:
    with pytest.raises(ActionRefused):
        ActionGate().propose(payload)


@pytest.mark.parametrize(
    "parameters",
    [
        {"host_id": "host; rm -rf /"},
        {"host_id": "$(whoami)"},
        {"host_id": "../etc/passwd"},
        {"host_id": "host\n"},
        {"host_id": ""},
        {"host_id": "a" * 65},
        {"host_id": 12},
        {"host_id": "host-1", "force": "yes"},
        {"user_id": "host-1"},
        "host-1",
    ],
)
def test_bad_parameters_are_refused(parameters: object) -> None:
    with pytest.raises(ActionRefused):
        ActionGate().propose({"action": "isolate_host", "parameters": parameters})


def test_unapproved_action_is_refused() -> None:
    gate = ActionGate()
    request_id = gate.propose(VALID)

    with pytest.raises(ActionRefused, match="not approved"):
        gate.execute(request_id)


def test_anonymous_approval_is_refused() -> None:
    gate = ActionGate()
    request_id = gate.propose(VALID)

    with pytest.raises(ActionRefused):
        gate.approve(request_id, "   ")


def test_one_approval_executes_only_once() -> None:
    gate = ActionGate()
    request_id = gate.propose(VALID)
    gate.approve(request_id, "analyst")
    gate.execute(request_id)

    with pytest.raises(ActionRefused):
        gate.execute(request_id)


def test_rejected_or_unknown_request_cannot_be_executed() -> None:
    gate = ActionGate()
    request_id = gate.propose(VALID)
    gate.reject(request_id)

    for unknown in (request_id, "unknown"):
        with pytest.raises(ActionRefused):
            gate.execute(unknown)
