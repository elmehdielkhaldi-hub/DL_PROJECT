"""Explicit, read-only Y7 checks against a provisioned local project."""

import json
from pathlib import Path

import pytest

from scripts import langfuse_dashboard as panel
from scripts.langfuse_local import CONFIG, _request, verify


@pytest.fixture(scope="module")
def api():
    config = dict(
        line.split("=", 1)
        for line in CONFIG.read_text(encoding="utf8").splitlines()
        if line
    )
    if not verify(config):
        pytest.fail("Unexpected project", pytrace=False)
    return lambda path: _request(config, path)


def test_prompt_registry(api):
    path = Path(__file__).resolve().parents[2] / "configs/prompts/investigation.json"
    for number, spec in enumerate(json.loads(path.read_text(encoding="utf8")), 1):
        saved = api(f"v2/prompts/investigation?version={number}")
        assert saved and saved["version"] == number
        for key in ("name", "type", "config", "prompt"):
            assert saved[key] == spec[key]
        assert set(spec["labels"]) <= set(saved["labels"])
    assert api("v2/prompts/investigation?label=production")["version"] == 2


def test_saved_dashboard(api):
    dashboards = api(panel.DASHBOARDS)["data"]
    matches = [d for d in dashboards if d["name"] == panel.TITLE]
    assert len(matches) == 1
    dashboard = api(panel.DASHBOARDS + "/" + matches[0]["id"])
    tiles = dashboard["definition"]["widgets"]
    specs = {s["name"]: s for s in panel.tiles()}
    assert len(tiles) == len(specs) == 10
    for tile in tiles:
        widget = api(panel.WIDGETS + "/" + tile["widgetId"])
        spec = specs.pop(widget["name"])
        for key, value in spec.items():
            assert widget[key] == value


def test_recent_qwen_trace(api):
    fields = "core,basic,metadata,prompt,usage,io"
    recent = api(f"v2/observations?limit=100&fields={fields}")["data"]
    roots = []
    for row in recent:
        if (
            row["name"] == "CyberSOC Investigation"
            and row["metadata"].get("mode") == "qwen"
        ):
            roots.append(row)
    assert roots, "Run the real Y7.5 demo and wait for ingestion"
    root = max(roots, key=lambda r: r["startTime"])
    rows = api(f"v2/observations?traceId={root['traceId']}&fields={fields}")["data"]
    if any(r[k] is not None for r in recent + rows for k in ("input", "output")):
        pytest.fail("Unexpected input/output in local telemetry", pytrace=False)
    assert root["isRootObservation"]
    nodes = {r["name"]: r for r in rows}
    assert len(nodes) == len(rows) == 6
    for row in rows:
        assert row["level"] == "DEFAULT"
        assert row["metadata"]["mode"] == "qwen"
        assert row["endTime"] is not None
    for name in ("Knowledge Graph", "Threat Intelligence", "Timeline", "Investigation"):
        assert nodes[name]["parentObservationId"] == root["id"]
    model = nodes["Qwen2.5-3B-Instruct"]
    assert model["parentObservationId"] == nodes["Investigation"]["id"]
    assert model["type"] == "GENERATION"
    assert (model["promptName"], model["promptVersion"]) == ("investigation", 2)
    usage = model["usageDetails"]
    assert usage["input"] > 0 and usage["output"] > 0
    assert usage["input"] + usage["output"] == usage["total"]
