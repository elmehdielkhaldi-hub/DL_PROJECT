"""Verify the prompt registry and opt-in trace linkage without live services."""

import asyncio
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.agents.investigation.prompt import MAX_TOKENS, SYSTEM, VERSION
from app.llmops.langfuse import generation, prompt_version, trace_investigation
from scripts import langfuse_local as lf

SOURCE = Path(__file__).resolve().parents[2] / "configs/prompts/investigation.json"


def test_registry_matches_runtime():
    v1, v2 = json.loads(SOURCE.read_text(encoding="utf8"))
    assert v1["config"]["alert_fields"] == ["id", "title"]
    assert "production" not in v1["labels"]
    assert v2["config"]["alert_fields"] == ["id"]
    assert v2["config"]["version"] == VERSION == "investigation_v2"
    assert v2["config"]["max_tokens"] == MAX_TOKENS
    assert v2["prompt"] == [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "{{investigation_json}}"},
    ]
    assert "production" in v2["labels"]


def test_sync_creates_only_missing_versions_and_rejects_drift():
    saved = {}

    def request(config, path, body=None):
        if body:
            number = len(saved) + 1
            saved[number] = {**body, "version": number}
            return saved[number]
        if path.endswith("latest"):
            return saved.get(len(saved))
        return saved.get(int(path.split("=")[-1]))

    with (
        patch.object(lf, "verify", return_value=True),
        patch.object(lf, "_request", side_effect=request),
    ):
        lf.sync_prompts({})
        lf.sync_prompts({})
        assert len(saved) == 2
        saved[2]["prompt"] = []
        with pytest.raises(ValueError, match="mismatch"):
            lf.sync_prompts({})
        assert len(saved) == 2


def test_only_generation_inside_prompt_context_is_linked():
    async def run():
        async with trace_investigation("qwen"):
            with prompt_version(VERSION), generation("local"):
                pass
            with generation("local"):
                pass

    with patch("app.llmops.langfuse._export") as export:
        asyncio.run(run())
    _, linked, unlinked = export.call_args.args[0]
    attrs = {item["key"]: item["value"] for item in linked["attributes"]}
    assert attrs["langfuse.observation.prompt.name"] == {"stringValue": "investigation"}
    assert attrs["langfuse.observation.prompt.version"] == {"intValue": "2"}
    assert "prompt" not in json.dumps(unlinked)
    assert SYSTEM not in json.dumps(linked, ensure_ascii=False)
