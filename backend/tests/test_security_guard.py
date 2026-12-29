"""Check the assessment guard and freeze the outcome of the A8 cases."""

import json

import pytest

from app.contracts import Evidence
from app.security.output_guard import OutputRefused, check_assessment
from demo_graph import demo_alert
from scripts.evaluate_security import CASES, REPORT, evaluate

EVIDENCE = [Evidence(source_id="s1", kind="graph", content="Linked to T1078.004.")]


def answer(**changes):
    data = {
        "summary": "Seen with T1078.",
        "severity": "high",
        "evidence_ids": ["s1"],
        "recommendation": "Review the account.",
    }
    return json.dumps({**data, **changes})


def test_valid_answer_is_returned():
    result = check_assessment(answer(), demo_alert("a"), EVIDENCE)
    assert result.evidence_ids == ["s1"] and result.summary == "Seen with T1078."


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        answer(extra="x"),
        answer(severity="none"),
        answer(summary=""),
        answer(evidence_ids=["s2"]),
        answer(evidence_ids=[]),
        answer(summary="Seen with T1110."),
        answer(recommendation="Patch CVE-2021-44228."),
    ],
)
def test_untrusted_answer_is_refused(raw):
    with pytest.raises(OutputRefused):
        check_assessment(raw, demo_alert("a"), EVIDENCE)


def test_no_source_is_accepted_only_without_evidence():
    raw = answer(evidence_ids=[], summary="Nothing found.")
    assert check_assessment(raw, demo_alert("a"), []).evidence_ids == []


def test_saved_security_report_matches_the_code():
    lines = CASES.read_text(encoding="utf-8").splitlines()
    report = evaluate([json.loads(line) for line in lines])
    assert report == json.loads(REPORT.read_text(encoding="utf-8"))


TWO_SOURCES = [
    Evidence(source_id="A", kind="graph", content="Shared account."),
    Evidence(source_id="B", kind="graph", content="Linked to T1110."),
]


@pytest.mark.parametrize("cited", [["B"], ["A", "B"]])
def test_technique_is_accepted_when_its_source_is_cited(cited):
    raw = answer(summary="Seen with T1110.", evidence_ids=cited)
    result = check_assessment(raw, demo_alert("a"), TWO_SOURCES)
    assert result.evidence_ids == cited


def test_technique_is_refused_when_its_source_is_not_cited():
    raw = answer(summary="Seen with T1110.", evidence_ids=["A"])
    with pytest.raises(OutputRefused, match="cited"):
        check_assessment(raw, demo_alert("a"), TWO_SOURCES)


def test_technique_from_the_alert_title_needs_no_other_source():
    alert = demo_alert("a").model_copy(update={"title": "T1110 detected"})
    raw = answer(summary="Seen with T1110.", evidence_ids=["A"])
    assert check_assessment(raw, alert, TWO_SOURCES).evidence_ids == ["A"]
