"""Check the shared triage scoring rules on small hand-made cases."""

import pytest

from models.benchmark.evaluate import (
    check_facts,
    evaluate,
    evaluate_unseen,
    parse_output,
)

GOLD = [
    {"uid": "a", "label": "TruePositive"},
    {"uid": "b", "label": "TruePositive"},
    {"uid": "c", "label": "BenignPositive"},
    {"uid": "d", "label": "FalsePositive"},
]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('{"triage": "TruePositive"}', ("TruePositive", True)),
        ('Sure: {"triage": "TruePositive"} done', ("TruePositive", False)),
        ('{"triage": "Unknown"}', ("Invalid", False)),
        ('{"triage": ["TruePositive"]}', ("Invalid", False)),
        ("TruePositive", ("Invalid", False)),
        ("", ("Invalid", False)),
    ],
)
def test_parse_output(raw: str, expected: tuple[str, bool]) -> None:
    assert parse_output(raw) == expected


def test_missing_and_wrong_answers_count_as_errors() -> None:
    predictions = [
        {"uid": "a", "raw_output": '{"triage": "TruePositive"}'},
        {"uid": "b", "raw_output": "no idea"},
        {"uid": "c", "raw_output": '{"triage": "BenignPositive"}'},
    ]
    result = evaluate(GOLD, predictions)

    assert result["accuracy"] == 0.5
    assert result["missing_predictions"] == 1
    assert result["json_valid_rate"] == 0.5
    assert result["per_class"]["TruePositive"]["recall"] == 0.5
    assert result["macro_f1"] == pytest.approx((1 + 0 + 2 / 3) / 3)
    assert "latency_s" not in result


def test_predictions_from_another_split_are_rejected() -> None:
    with pytest.raises(ValueError, match="do not belong"):
        evaluate(GOLD, [{"uid": "z", "raw_output": ""}])


SOURCE = """Alerts: 2. Duration: 0.0 hours.
Categories: InitialAccess x2
MITRE techniques: T1566.002 x1
Entities: CloudLogonRequest x12"""


@pytest.mark.parametrize(
    ("answer", "facts", "unsupported"),
    [
        ('{"triage": "TruePositive"}', 0, []),
        ("It shows InitialAccess and T1566.002, with 12 entities.", 3, []),
        ("The parent technique is T1566.", 1, []),
        ("The technique is T1078.", 1, ["T1078"]),
        ("CVE-2021-44228 was used.", 1, ["CVE-2021-44228"]),
        ("There are 3 alerts.", 1, ["3.0"]),
        ("A duration of 0 hours.", 1, []),
        ('It involves "cloudlogonrequest" and "Ransomware".', 2, ["Ransomware"]),
        ("LateralMovement was seen.", 1, ["LateralMovement"]),
        ("There are 12 entities and 30", 1, []),
        ("This looks malicious.", 0, []),
    ],
)
def test_check_facts(answer: str, facts: int, unsupported: list[str]) -> None:
    assert check_facts(answer, SOURCE) == (facts, unsupported)


def test_hallucination_and_memory_are_reported() -> None:
    gold = [{**item, "text": SOURCE} for item in GOLD]
    predictions = [
        {"uid": "a", "raw_output": '{"triage": "TruePositive"} See T1078.'},
        {"uid": "b", "raw_output": '{"triage": "TruePositive"} See T1566.'},
        {"uid": "c", "raw_output": '{"triage": "BenignPositive"}'},
    ]
    result = evaluate(gold, predictions, vram_peak_gib=7.32)
    assert result["hallucination"] == {
        "answers_with_checkable_facts": 2,
        "answers_with_unsupported_facts": 1,
        "rate_all_answers": 0.25,
        "rate_checkable_answers": 0.5,
        "unsupported_facts": {"a": ["T1078"]},
    }
    assert result["vram_peak_gib"] == 7.32


def test_unmeasured_values_are_not_invented() -> None:
    result = evaluate(GOLD, [])
    assert "hallucination" not in result and "vram_peak_gib" not in result
    gold = [{**item, "text": SOURCE} for item in GOLD]
    assert evaluate(gold, [])["hallucination"]["rate_checkable_answers"] is None


CVE_SOURCE = "Alerts: 2. Vulnerability CVE-2024-12345. Technique T1566.002."


@pytest.mark.parametrize("number", ["12345", "2024", "1566"])
def test_digits_of_an_identifier_do_not_support_a_number(number: str) -> None:
    assert check_facts(f"There are {number} alerts.", CVE_SOURCE) == (
        1,
        [f"{number}.0"],
    )
    assert check_facts("There are 2 alerts.", CVE_SOURCE) == (1, [])


@pytest.mark.parametrize(
    ("answer", "facts", "unsupported"),
    [
        # Complete identifiers are checked, even without final punctuation.
        ("Technique T9999", 1, ["T9999"]),
        ("Technique (T9999", 1, ["T9999"]),
        ("Technique T1566.002", 1, []),
        ("See CVE-2024-12345", 1, []),
        ("See CVE-2023-9999", 1, ["CVE-2023-9999"]),
        ('It involves "Ransomware"', 1, ["Ransomware"]),
        # Fragments cut by the token limit are not held against the answer.
        ("Technique T156", 0, []),
        ("Technique T1566.0", 1, []),
        ("See CVE-2024-1234", 0, []),
        ("There are 2 alerts and 30", 1, []),
        ("It involves Ransom", 0, []),
        ("", 0, []),
    ],
)
def test_last_word_without_punctuation(
    answer: str, facts: int, unsupported: list[str]
) -> None:
    assert check_facts(answer, CVE_SOURCE) == (facts, unsupported)


def test_duplicate_incidents_are_rejected() -> None:
    with pytest.raises(ValueError, match="same uid"):
        evaluate([*GOLD, GOLD[0]], [])


def test_unseen_summaries_ignore_case_and_spacing() -> None:
    texts = {"a": "Alerts:  1\nHost", "b": "New", "c": "Other", "d": "alerts: 1 HOST"}
    gold = [{**item, "text": texts[item["uid"]]} for item in GOLD]
    predictions = [
        {"uid": item["uid"], "raw_output": '{"triage": "TruePositive"}'}
        for item in GOLD
    ]
    result = evaluate_unseen(gold, predictions, [{"text": "alerts: 1 host"}])
    assert result["incidents"] == 2
    assert result["missing_predictions"] == 0
    assert result["accuracy"] == 0.5
