"""Local model telemetry must not change inference or expose prompt content."""

import asyncio
import json
from unittest.mock import patch

import pytest

from app.inference.local_chat import LocalChatClient
from app.llmops.langfuse import _usage, observe, trace_investigation


@pytest.mark.parametrize("mode", ["fake", "preview", "unknown"])
def test_simulation_with_local_client_excludes_generation(mode):
    client = LocalChatClient("qwen2.5:3b-instruct-q4_K_M")
    response = {
        "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 1},
    }

    async def run():
        async with trace_investigation(mode):
            return await client.generate("input")

    with (
        patch.object(client, "_post", return_value=response),
        patch("app.llmops.langfuse._export") as export,
    ):
        assert asyncio.run(run()) == "ok"
    (root,) = export.call_args.args[0]
    assert "usage_details" not in json.dumps(root)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        "private",
        {"prompt_tokens": 1, "completion_tokens": False},
        {"prompt_tokens": -1, "completion_tokens": 2},
        {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 99},
    ],
)
def test_unavailable_usage(bad):
    assert _usage(bad) is None


@pytest.mark.parametrize("reason", ["stop", "length"])
def test_generation_usage(reason):
    client = LocalChatClient("qwen2.5:3b-instruct-q4_K_M")
    response = {
        "choices": [
            {"finish_reason": reason, "message": {"content": "private answer"}}
        ],
        "usage": {
            "prompt_tokens": 32,
            "completion_tokens": 9,
            "total_tokens": 41,
            "extra": "private",
        },
    }

    @observe("Investigation")
    async def node(state):
        return {"investigation": await client.generate("private prompt")}

    async def run():
        async with trace_investigation("qwen"):
            return await node({})

    with (
        patch.object(client, "_post", return_value=response),
        patch("app.llmops.langfuse._export") as export,
    ):
        if reason == "stop":
            assert asyncio.run(run())["investigation"] == "private answer"
        else:
            with pytest.raises(RuntimeError, match="Incomplete"):
                asyncio.run(run())
    spans = export.call_args.args[0]
    root, agent, model = spans
    assert model["parentSpanId"] == agent["spanId"]
    assert root["traceId"] == model["traceId"]
    assert model["status"]["code"] == (1 if reason == "stop" else 2)
    attrs = {a["key"]: a["value"]["stringValue"] for a in model["attributes"]}
    assert attrs["langfuse.observation.type"] == "generation"
    assert json.loads(attrs["langfuse.observation.usage_details"]) == {
        "input": 32,
        "output": 9,
        "total": 41,
    }
    assert "private" not in json.dumps(spans)
    assert _usage({"prompt_tokens": 0, "completion_tokens": 2}) == {
        "input": 0,
        "output": 2,
        "total": 2,
    }
