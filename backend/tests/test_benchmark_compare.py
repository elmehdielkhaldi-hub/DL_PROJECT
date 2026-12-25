"""Check the paired comparison on hand-made cases."""

import pytest

from models.benchmark.compare import compare, exact_mcnemar

GOLD = [{"uid": u, "label": "TruePositive"} for u in "abcd"]


def answers(correct: str) -> list[dict]:
    grade = {True: "TruePositive", False: "FalsePositive"}
    return [
        {"uid": u, "raw_output": f'{{"triage": "{grade[u in correct]}"}}'}
        for u in "abcd"
    ]


@pytest.mark.parametrize(
    ("only_a", "only_b", "expected"),
    [(0, 0, 1.0), (5, 5, 1.0), (0, 5, 0.0625), (5, 0, 0.0625), (1, 9, 0.021484375)],
)
def test_exact_mcnemar(only_a: int, only_b: int, expected: float) -> None:
    assert exact_mcnemar(only_a, only_b) == pytest.approx(expected)


def test_compare_counts_each_kind_of_agreement() -> None:
    assert compare(GOLD, answers("ab"), answers("acd")[::-1], ("x", "y")) == {
        "incidents": 4,
        "both_right": 1,
        "only_x_right": 1,
        "only_y_right": 2,
        "both_wrong": 0,
        "accuracy_difference": 0.25,
        "mcnemar_exact_p": 1.0,
    }


def test_compare_rejects_a_missing_answer() -> None:
    with pytest.raises(ValueError, match="one answer per incident"):
        compare(GOLD, answers("a"), answers("a")[:3], ("x", "y"))


def test_compare_rejects_a_duplicate_incident() -> None:
    gold = [*GOLD, {"uid": "a", "label": "FalsePositive"}]
    with pytest.raises(ValueError, match="same uid"):
        compare(gold, answers("a"), answers("a"), ("x", "y"))


def test_repeated_summary_counts_once() -> None:
    texts = {"a": "same", "b": "same", "c": "same", "d": "other"}
    gold = [{**item, "text": texts[item["uid"]]} for item in GOLD]
    result = compare(gold, answers("d"), answers("abc"), ("x", "y"))
    assert (result["only_x_right"], result["only_y_right"]) == (1, 3)
    assert result["by_summary"] == {
        "distinct_summaries": 2,
        "x_better": 1,
        "y_better": 1,
        "ties": 0,
        "sign_test_exact_p": 1.0,
    }
