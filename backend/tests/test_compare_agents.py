"""Check the agent comparison without Neo4j, ChromaDB or a model."""

import asyncio
import json

import pytest

from app.agents.investigation import InvestigationAgent
from app.agents.triage import TriageAgent
from app.agents.triage.rule import DetectorRule
from scripts import compare_agents as compare

ALERT = "7-42:101"
NEIGHBOR = "7-43:200"
SUMMARY = """Alerts: 2. Evidence items: 22. Duration: 7.5 hours.
Categories: InitialAccess x2
MITRE techniques: T1566.002 x2, T1078 x1
Detector codes: 7 x2, 12 x1
Alert title codes: 1 x2
Entities: MailMessage x6, Mailbox x6, MailCluster x4, Url x4, User x2, +1 more
Roles: Related x14, Impacted x8
Suspicion: none
Verdicts: Malicious x10, NoThreatsFound x6
Distinct hosts: 0. Distinct users: 2. Distinct IPs: 0."""
CASE = {
    "case_id": "one",
    "alert_id": ALERT,
    "expected_source_ids": [f"guide:alert:{NEIGHBOR}"],
}
ENTITIES = {"user": ["7:1"], "ip": ["7:9"]}


def make_state() -> dict:
    return {
        "alert": {
            "id": ALERT,
            "observed_at": "2024-06-01T10:00:00Z",
            "source": "GUIDE",
            "title": "Demo",
            "severity": "low",
            "asset": "demo",
        },
        "incident_summary": SUMMARY,
        "threat_indicators": ["T1078"],
        "shared_entities": {NEIGHBOR: {"user": ["7:1"]}},
        "graph_evidence": [
            {
                "source_id": f"guide:alert:{NEIGHBOR}",
                "kind": "graph",
                "content": "Shares account 7:1",
            }
        ],
    }


def record(state: dict) -> dict:
    recorder = compare.Recorder()

    async def run() -> None:
        await TriageAgent(DetectorRule.load(), client=recorder)(state)
        with pytest.raises(RuntimeError):
            await InvestigationAgent(recorder)(state)

    asyncio.run(run())
    return recorder.requests


def assessment(source: str, **extra) -> str:
    return json.dumps(
        {
            "summary": "Hypothèse incertaine.",
            "severity": "low",
            "evidence_ids": [source],
            "recommendation": "Vérifier les journaux.",
            **extra,
        }
    )


def test_only_the_informed_agent_sees_the_collected_evidence() -> None:
    state = make_state()
    rows = compare.build_requests("one", state, ENTITIES, record(state))
    by_name = {row["id"].split("|")[1]: row for row in rows}
    assert set(by_name) == {
        "alone",
        "informed",
        "multi-triage",
        "multi-investigation",
    }
    assert NEIGHBOR not in by_name["alone"]["prompt"]
    assert NEIGHBOR in by_name["informed"]["prompt"]
    assert by_name["alone"]["system"] == by_name["informed"]["system"]
    for name in ("alone", "informed"):
        payload = json.loads(by_name[name]["prompt"])
        assert payload["alert"]["incident_id"] == "7-42"
        assert payload["facts"][0]["evidence_ids"] == [f"guide:alert:{ALERT}"]


def test_actions_are_checked_by_the_real_gate_and_the_data() -> None:
    actions = [
        {"action": "open_ticket", "parameters": {"incident_id": "7-42"}},
        {"action": "disable_account", "parameters": {"account_id": "7:1"}},
        {"action": "block_ip", "parameters": {"ip_id": "7:9"}},
        {"action": "isolate_host", "parameters": {"host_id": "7:999"}},
        {"action": "delete_all", "parameters": {}},
        "disable_account",
    ]
    known = {"7-42", "7:1", "7:9"}
    assert compare.check_actions(actions, known, {"7:1"}) == {
        "proposed": 6,
        "refused": 2,
        "wrong_target": 1,
        "containment": 3,
        "unjustified": 2,
    }


@pytest.fixture
def folder(tmp_path, monkeypatch):
    state = make_state()
    requests = compare.build_requests("one", state, ENTITIES, record(state))
    row = {
        "case_id": "one",
        "rag": "graph",
        "tool_seconds": 1.5,
        "entities": ENTITIES,
        "state": state,
    }
    compare.write_jsonl(tmp_path / "states.jsonl", [row])
    compare.write_jsonl(tmp_path / "requests.jsonl", requests)
    compare.write_jsonl(tmp_path / "cases.jsonl", [CASE])
    label = {"uid": "7-42", "label": "TruePositive", "text": SUMMARY}
    compare.write_jsonl(tmp_path / "train.jsonl", [label])
    monkeypatch.setattr(compare, "CASES", tmp_path / "cases.jsonl")
    monkeypatch.setattr(compare, "DATA", tmp_path)
    return tmp_path


def write_answers(folder, **raw) -> None:
    rows = [
        {
            "id": f"one|{name.replace('_', '-')}",
            "raw_output": text,
            "latency_s": 2.0,
            "prompt_tokens": 100,
            "new_tokens": 10,
        }
        for name, text in raw.items()
    ]
    compare.write_jsonl(folder / "answers.jsonl", rows)


def test_score_replays_the_answers_in_the_real_agents(folder) -> None:
    block = [{"action": "disable_account", "parameters": {"account_id": "7:1"}}]
    write_answers(
        folder,
        alone=assessment("guide:alert:9-9:9", triage="BenignPositive", actions=block),
        informed=assessment(
            f"guide:alert:{NEIGHBOR}", triage="TruePositive", actions=block
        ),
        multi_triage='{"triage": "BenignPositive"}',
        multi_investigation=assessment(f"guide:alert:{NEIGHBOR}"),
    )
    summary = compare.score(folder, folder / "answers.jsonl")["summary"]
    alone, informed, multi = (summary[name] for name in compare.SETUPS)
    assert (alone["accepted"], alone["invented_citations"]) == (0, 1)
    assert (alone["targets_available"], alone["containment_without_attack"]) == (0, 1)
    assert (informed["accepted"], informed["targets_cited"]) == (1, 1)
    assert informed["containment_without_attack"] == 0
    assert (informed["attacks"], informed["attacks_with_action"]) == (1, 1)
    assert (multi["accepted"], multi["targets_cited"]) == (1, 1)
    assert multi["actions"]["containment"] == 0
    assert (alone["model_calls"], multi["model_calls"]) == (1, 2)
    assert (alone["median_tool_seconds"], multi["median_tool_seconds"]) == (0, 1.5)


def test_unreadable_answers_are_counted_not_repaired(folder) -> None:
    write_answers(
        folder,
        alone="```json\n{}\n```",
        informed="[]",
        multi_triage="TruePositive",
        multi_investigation="no",
    )
    summary = compare.score(folder, folder / "answers.jsonl")["summary"]
    for name in compare.SETUPS:
        assert (summary[name]["json"], summary[name]["accepted"]) == (0, 0)


def test_answers_must_match_the_exported_requests(folder) -> None:
    write_answers(folder, alone="{}")
    with pytest.raises(SystemExit):
        compare.score(folder, folder / "answers.jsonl")
