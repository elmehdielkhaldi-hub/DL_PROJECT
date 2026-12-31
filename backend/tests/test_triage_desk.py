"""Drive the triage page API without a database, a model or the network."""

import json
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.agents.triage.summary import check_summary
from app.desk import routes
from app.desk.service import Desk, QueueItem, load_queue, open_desk, read_summary
from app.inference.local_chat import LocalChatClient
from app.main import app
from test_soc_workflow import ALERT, SUMMARY, Setup

PATH = "/api/triage"


@pytest.fixture
def soc(tmp_path) -> Setup:
    return Setup(tmp_path)


@pytest.fixture
def client(soc):
    item = QueueItem(alert=soc.state()["alert"], summary=SUMMARY)
    desk = Desk(
        soc.build(),
        soc.gate,
        soc.path,
        queue={ALERT: item},
        train=soc.path.with_name("missing.jsonl"),
        model="simulated",
    )
    app.dependency_overrides[routes.get_desk] = lambda: desk
    yield TestClient(app)
    app.dependency_overrides.clear()


def start(client, **options) -> dict:
    response = client.post(f"{PATH}/runs", json={"alert_id": ALERT, **options})
    assert response.status_code == 200
    return response.json()


def decide(client, request_id, decision="approve", analyst="Hammam K."):
    return client.post(
        f"{PATH}/actions/{request_id}", json={"decision": decision, "analyst": analyst}
    )


def events(soc) -> list[str]:
    lines = soc.path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line)["event"] for line in lines]


def test_run_shows_the_proposals_and_executes_nothing(client, soc) -> None:
    assert client.get(f"{PATH}/queue").json()["model"] == "simulated"
    run = start(client)
    assert run["triage"]["status"] == "agreement"
    assert [a["action"] for a in run["actions"]] == ["open_ticket", "disable_account"]
    assert {a["status"] for a in run["actions"]} == {"pending"}
    cited = set(run["actions"][1]["evidence_ids"])
    assert cited and cited <= {item["source_id"] for item in run["evidence"]}
    assert set(events(soc)) == {"action_proposed"}


def test_each_action_gets_one_decision(client, soc) -> None:
    ticket, account = (a["request_id"] for a in start(client)["actions"])
    assert decide(client, ticket).json()["actions"][0]["status"] == "simulated"
    run = decide(client, account, "reject").json()
    assert (run["actions"][1]["status"], run["actions"][1]["analyst"]) == (
        "rejected",
        "Hammam K.",
    )
    for request_id in (ticket, account):
        assert decide(client, request_id).status_code == 409
    assert events(soc)[2:] == [
        "action_approved",
        "execution_requested",
        "action_executed",
        "action_rejected",
    ]


@pytest.mark.parametrize("name", ["", "   ", "42", "a\nb", "<b>", "x" * 65])
def test_a_decision_needs_a_readable_name(client, soc, name) -> None:
    request_id = start(client)["actions"][0]["request_id"]
    assert decide(client, request_id, analyst=name).status_code == 422
    assert set(events(soc)) == {"action_proposed"}


def test_opening_again_does_not_propose_twice(client, soc) -> None:
    assert start(client) == start(client)
    assert len(events(soc)) == 2


def test_restart_cancels_the_old_proposals(client, soc) -> None:
    old = start(client)["actions"][0]["request_id"]
    new = start(client, restart=True)["actions"][0]["request_id"]
    assert decide(client, old).status_code == 404
    assert events(soc).count("action_rejected") == 2
    # A decision is final: the alert can no longer be analyzed again.
    assert decide(client, new).status_code == 200
    body = {"alert_id": ALERT, "restart": True}
    assert client.post(f"{PATH}/runs", json=body).status_code == 409


def test_unknown_alert_and_action(client) -> None:
    body = {"alert_id": "1-1:1"}
    assert client.post(f"{PATH}/runs", json=body).status_code == 404
    assert decide(client, "unknown").status_code == 404


def test_errors_do_not_reveal_their_cause(client, soc) -> None:
    soc.gate._log.append = MagicMock(side_effect=OSError("private detail"))
    response = client.post(f"{PATH}/runs", json={"alert_id": ALERT})
    assert response.status_code == 503
    assert "private" not in response.text


def test_no_execution_when_the_log_is_down(client, soc) -> None:
    request_id = start(client)["actions"][0]["request_id"]
    soc.gate._log.append = MagicMock(side_effect=OSError("disk full"))
    assert decide(client, request_id).status_code == 503
    assert start(client)["actions"][0]["status"] == "pending"


def test_audit_view_is_verified(client, soc) -> None:
    assert client.get(f"{PATH}/audit", params={"alert_id": ALERT}).json() == {
        "lines": 0,
        "entries": [],
    }
    decide(client, start(client)["actions"][0]["request_id"])
    view = client.get(f"{PATH}/audit", params={"alert_id": ALERT}).json()
    assert view["lines"] == len(view["entries"]) == 5
    assert view["entries"][2]["actor"] == "Hammam K."
    soc.path.write_text(
        soc.path.read_text(encoding="utf-8").replace("Hammam K.", "Someone"),
        encoding="utf-8",
    )
    response = client.get(f"{PATH}/audit", params={"alert_id": ALERT})
    assert response.status_code == 503


def test_queue_file_is_usable(tmp_path) -> None:
    queue = load_queue()
    assert check_summary(queue["demo-001"].summary)
    guide = [item for item in queue.values() if item.alert.source == "GUIDE"]
    assert guide and all(item.summary is None for item in guide)
    train = tmp_path / "train.jsonl"
    assert read_summary(guide[0], train) is None
    uid = guide[0].alert.id.partition(":")[0]
    rows = [{"uid": "0-0", "text": "other"}, {"uid": uid, "text": SUMMARY}]
    train.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    assert read_summary(guide[0], train) == SUMMARY


def test_settings(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    assert open_desk().model == "none"
    monkeypatch.setenv("SOC_MODEL", "local")
    monkeypatch.setenv("INFERENCE_URL", "http://inference:8080/v1")
    assert open_desk().model == "local"
    monkeypatch.setenv("SOC_MODEL", "other")
    with pytest.raises(ValueError):
        open_desk()


def test_chat_client_accepts_local_servers_only() -> None:
    client = LocalChatClient.from_url("http://inference:8080/v1", "qwen")
    assert (client.host, client.port) == ("inference", 8080)
    for url in ("http://example.com/v1", "https://inference/v1", "http://inference/x"):
        with pytest.raises(ValueError):
            LocalChatClient.from_url(url, "qwen")
