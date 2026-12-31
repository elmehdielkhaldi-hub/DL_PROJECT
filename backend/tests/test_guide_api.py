"""Exercise the FastAPI routes without requiring Docker or an HTTP client."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from neo4j import RoutingControl
from neo4j.exceptions import ServiceUnavailable

from app.main import app

BASE = "/api/guide/alerts"
ALERT = "14-21517:670874"
GRAPH = f"{BASE}/{ALERT}/graph"


async def get(path):
    return await api_request(path, "GET")


async def api_request(path, method, *, body=b"", headers=None):
    route, _, query = path.partition("?")
    messages = []

    async def send(message):
        messages.append(message)

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    await app(
        {
            "type": "http",
            "method": method,
            "path": route,
            "headers": headers or [],
            "query_string": query.encode(),
        },
        receive,
        send,
    )
    return messages[0]["status"], json.loads(messages[1]["body"])


@pytest.fixture
def driver(monkeypatch):
    db = AsyncMock()
    db.execute_query.return_value = SimpleNamespace(records=[])
    monkeypatch.setattr(app.state, "guide_driver", db, raising=False)
    return db


def test_empty_page_and_read_parameters(driver):
    assert asyncio.run(get(BASE + "?prefix=14-&limit=3&offset=7")) == (200, [])
    call = driver.execute_query.call_args
    assert call.kwargs["parameters_"] == {"prefix": "14-", "limit": 3, "offset": 7}
    assert call.kwargs["routing_"] == RoutingControl.READ
    assert "$prefix" in call.args[0] and "14-" not in call.args[0]


@pytest.mark.parametrize(
    "path",
    [
        BASE + "?limit=101",
        BASE + "?offset=-1",
        BASE + "?prefix=abc",
        BASE + "/invalid/graph",
        GRAPH + "?max_nodes=51",
        GRAPH + "?max_nodes=1",
    ],
)
def test_bad_input_never_reaches_neo4j(driver, path):
    assert asyncio.run(get(path))[0] == 422
    driver.execute_query.assert_not_awaited()


def test_unknown_alert(driver):
    assert asyncio.run(get(GRAPH))[0] == 404


def test_database_error_is_private(driver):
    driver.execute_query.side_effect = ServiceUnavailable("private information")
    status, body = asyncio.run(get(GRAPH))
    assert status == 503 and "private" not in str(body)


def test_missing_configuration(monkeypatch):
    monkeypatch.setattr(app.state, "guide_driver", None, raising=False)
    assert asyncio.run(get(BASE))[0] == 503
    assert asyncio.run(get("/health"))[0] == 200


def test_connected_graph_with_distinct_types_and_no_duplicate_edges(driver):
    def node(kind, key):
        return dict(kind=kind, id=f"{kind}:{key}", label=key)

    root = node("Alert", ALERT)
    parent = dict(src=node("Incident", "14-21517"), dst=root, kind="CONTAINS")
    driver.execute_query.return_value.records = [
        parent,
        parent,
        dict(src=root, dst=node("IP", "14:1"), kind="INVOLVES"),
        dict(src=root, dst=node("User", "14:1"), kind="INVOLVES"),
        dict(src=node("Alert", "14-1:2"), dst=node("User", "14:1"), kind="INVOLVES"),
    ]
    status, data = asyncio.run(get(GRAPH + "?max_nodes=3"))
    assert status == 200 and data["truncated"]
    assert [n["id"] for n in data["nodes"]] == [
        root["id"],
        "Incident:14-21517",
        "IP:14:1",
    ]
    assert len(data["edges"]) == 2
    _, full = asyncio.run(get(GRAPH))
    assert len(full["nodes"]) == 5 and not full["truncated"]
    assert len(full["edges"]) == 4
