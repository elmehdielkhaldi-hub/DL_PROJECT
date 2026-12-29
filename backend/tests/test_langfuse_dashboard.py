"""Dashboard layout, real vs simulated scope and idempotency."""

from unittest.mock import patch

from scripts import langfuse_dashboard as panel
from app.llmops.langfuse import _start, _attr


def test_dashboard_layout():
    specs = panel.tiles()
    assert len({s["name"] for s in specs}) == len(specs) == 10
    occupied = set()
    for tile in panel.layout(range(len(specs))):
        for x in range(tile["x"], tile["x"] + tile["width"]):
            for y in range(tile["y"], tile["y"] + tile["height"]):
                assert 0 <= x < 12 and (x, y) not in occupied
                occupied.add((x, y))
    for spec in specs:
        assert any(
            f.get("key") == "mode"
            and f["value"] == "qwen"
            or f["column"] == "type"
            and f["value"] == "GENERATION"
            for f in spec["filters"]
        )


def test_mode_propagates_without_copying_private_attrs():
    root = _start("workflow", "chain")
    root["attributes"].extend(
        [
            _attr("langfuse.observation.metadata.mode", "fake"),
            _attr("private", "secret"),
        ]
    )
    agent = _start("agent", "agent", root)
    generation = _start("model", "generation", agent)
    for span in (agent, generation):
        assert span["attributes"][1:] == [
            _attr("langfuse.observation.metadata.mode", "fake")
        ]


def test_existing_dashboard_is_read_only():
    dashboard = dict(name=panel.TITLE, id="demo")
    with (
        patch.object(panel, "verify", return_value=True),
        patch.object(panel, "listing", return_value=[dashboard]),
        patch.object(panel, "_request", return_value=dashboard) as request,
    ):
        assert panel.provision({}) == dashboard
        request.assert_called_once_with({}, panel.DASHBOARDS + "/demo")
