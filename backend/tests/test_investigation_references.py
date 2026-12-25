"""Offline Y6 reference checks. Semantic verdicts are human annotations."""

import asyncio
import json
from collections import Counter
from datetime import datetime

import pytest

from app.agents.investigation import Investigation, InvestigationAgent
from app.contracts import Assessment, Evidence
from app.inference.fake import FakeInferenceClient
from app.security.output_guard import OutputRefused
from app.threat_intel import ThreatEvidence
from demo_graph import demo_alert
from scripts.investigation_references import DATA, TARGET, references


def load(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


def test_guide_cases():
    cases = load(TARGET)
    assert len(cases) == len({c["alert_id"] for c in cases}) == 15
    assert Counter(c["category"] for c in cases) == dict(
        user=3, ip=3, host=3, tactic=3, mitigation=3
    )
    for case, base in zip(cases, load(DATA / "guide_graph_v1.jsonl"), strict=True):
        assert case["case_id"] == base["case_id"]
        assert case["alert_id"] == base["alert_id"]
        assert set(base["expected_source_ids"]) <= set(case["expected_source_ids"])
        assert datetime.fromisoformat(case["observed_at"]) <= datetime.fromisoformat(
            case["last_seen"]
        )
        if case["expected_correlations"]:
            assert {r["evidence_ids"][0] for r in case["expected_correlations"]} == set(
                case["expected_source_ids"]
            )
        else:
            assert (
                "ti:attack:" + base["expected_source_ids"][0].split(":")[1]
                in case["expected_source_ids"]
            )


def test_reference_boundaries():
    case = dict(
        alert_id="7-42:101",
        category="user",
        expected_source_ids=["guide:alert:7-42:102"],
    )
    row = dict(
        uid="7-42",
        OrgId="7",
        split="train",
        Timestamp="2024-01-01T00:00:00Z",
        AccountSid="1",
        IpAddress="",
        DeviceId="",
        MitreTechniques="",
    )
    rows = [
        dict(row, AlertId="101"),
        dict(row, AlertId="102"),
        dict(row, AlertId="103", split="val"),
        dict(row, AlertId="104", OrgId="8", uid="8-42"),
    ]
    (result,) = references([case], rows)
    (link,) = result["expected_correlations"]
    assert link["relation"] == "overlap"
    assert link["start_offset_s"] == 0


@pytest.mark.parametrize(
    "case", load(DATA / "investigation_guard_v1.jsonl"), ids=lambda c: c["case_id"]
)
def test_guard_reference(case):
    state = {
        "alert": demo_alert("7-42:101"),
        "graph_evidence": [
            Evidence(
                kind="graph",
                source_id="guide:alert:7-42:102",
                content="Les alertes partagent un compte.",
            )
        ],
        "threat_evidence": [
            ThreatEvidence(
                source_id="ti:attack:T1110",
                content="Technique possible T1110.",
                url="https://attack.mitre.org/techniques/T1110/",
            )
        ],
    }
    answer = Assessment(
        summary=case["summary"],
        evidence_ids=case["evidence_ids"],
        severity="low",
        recommendation="Vérifier les journaux.",
    )
    agent = InvestigationAgent(FakeInferenceClient(answer.model_dump_json()))
    if case["expected_guard"] == "reject":
        with pytest.raises(OutputRefused):
            asyncio.run(agent(state))
    else:
        result = Investigation.model_validate_json(
            asyncio.run(agent(state))["investigation"]
        )
        (hypothesis,) = result.hypotheses
        assert hypothesis.evidence_ids == answer.evidence_ids
        assert hypothesis.text == answer.summary
