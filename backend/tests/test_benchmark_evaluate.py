"""Check the shared triage scoring rules on small hand-made cases."""

import pytest

from models.benchmark.evaluate import evaluate, parse_output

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
