import asyncio
import json

import pytest

from app import investigation_api as api
from app.security import review
from app.security.audit import verify
from test_guide_api import ALERT, BASE, api_request

TOKEN = "x" * 40
URL = f"{BASE}/{ALERT}/audit"


@pytest.fixture
def proposal(tmp_path, monkeypatch):
    key = tmp_path / "review.key"
    key.write_text(TOKEN)
    monkeypatch.setattr(review, "KEY_PATH", key)
    path = tmp_path / "events.jsonl"
    queue = review.ReviewQueue(path)
    monkeypatch.setattr(api, "_queue", queue)
    request = queue.propose(
        {"action": "open_ticket", "parameters": {"incident_id": "14-21517"}},
        alert_id=ALERT,
    )
    return path, request


def decide(request, choice="approve", token=TOKEN, alert=ALERT):
    return asyncio.run(
        api_request(
            f"{BASE}/{alert}/actions/{request}/decision",
            "POST",
            body=json.dumps({"decision": choice}).encode(),
            headers=[
                (b"authorization", b"Bearer " + token.encode()),
                (b"content-type", b"application/json"),
            ],
        )
    )


@pytest.mark.parametrize(
    "choice,event", [("approve", "action_approved"), ("reject", "action_rejected")]
)
def test_decision(proposal, choice, event):
    path, key = proposal
    assert decide(key, token="bad")[0] == 403
    assert decide(key, alert="3-4:5")[0] == 409
    assert decide(key, "execute")[0] == 422
    assert asyncio.run(api_request(URL, "GET"))[1]["events"][0]["pending"]
    status, data = decide(key, choice)
    assert status == 200
    assert data["events"][0]["event"] == event
    assert not any(e["pending"] for e in data["events"])
    assert "output" not in data["events"][1]
    assert decide(key, "reject")[0] == 409
    assert decide(key, "approve")[0] == 409
    assert verify(path)[0] == 2
    assert TOKEN not in path.read_text(encoding="utf-8")


def test_truncated(proposal):
    path, key = proposal
    path.write_bytes(b"")
    assert decide(key)[0] == 503
    assert asyncio.run(api_request(URL, "GET"))[0] == 503


def test_restart(proposal, monkeypatch):
    path, key = proposal
    monkeypatch.setattr(api, "_queue", review.ReviewQueue(path))
    assert decide(key)[0] == 409
    assert not asyncio.run(api_request(URL, "GET"))[1]["events"][0]["pending"]
