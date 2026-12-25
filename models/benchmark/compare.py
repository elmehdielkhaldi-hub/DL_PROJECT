"""Compare two models on the same incidents with the exact McNemar test.

Repeated summaries are not independent observations, so the same exact test is also
given with one observation per distinct summary.

Usage:
    python models/benchmark/compare.py --gold val.jsonl --a phi_val.jsonl \
        --b qwen_val.jsonl --names Phi Qwen --out phi_vs_qwen_val.json
"""

import argparse
import json
import sys
from collections import Counter
from math import comb
from pathlib import Path

# Also works when the file is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from models.benchmark.evaluate import parse_output, read_jsonl  # noqa: E402


def exact_mcnemar(only_a: int, only_b: int) -> float:
    """Two-sided exact binomial p-value on the cases where one model does better."""
    total = only_a + only_b
    tail = sum(comb(total, k) for k in range(min(only_a, only_b) + 1))
    return min(1.0, 2 * tail / 2**total)


def compare_by_summary(
    gold: list[dict], a: dict[str, bool], b: dict[str, bool], names: tuple[str, str]
) -> dict:
    """Give one vote to each distinct summary, for the model with more right answers."""
    margin: Counter = Counter()
    for item in gold:
        margin[item["text"]] += b[item["uid"]] - a[item["uid"]]
    better_a = sum(value < 0 for value in margin.values())
    better_b = sum(value > 0 for value in margin.values())
    return {
        "distinct_summaries": len(margin),
        f"{names[0]}_better": better_a,
        f"{names[1]}_better": better_b,
        "ties": len(margin) - better_a - better_b,
        "sign_test_exact_p": exact_mcnemar(better_a, better_b),
    }


def compare(
    gold: list[dict], a: list[dict], b: list[dict], names: tuple[str, str]
) -> dict:
    """Count agreements by uid. Both files must cover exactly the same incidents."""
    truth = {item["uid"]: item["label"] for item in gold}
    if len(truth) != len(gold):
        raise ValueError("Several incidents use the same uid.")
    right = []
    for predictions in (a, b):
        answers = {item["uid"]: item["raw_output"] for item in predictions}
        if len(answers) != len(predictions) or answers.keys() != truth.keys():
            raise ValueError("Each file needs one answer per incident of the split.")
        right.append({u: parse_output(answers[u])[0] == truth[u] for u in truth})
    pairs = [(right[0][u], right[1][u]) for u in truth]
    only_a, only_b = pairs.count((True, False)), pairs.count((False, True))
    result = {
        "incidents": len(pairs),
        "both_right": pairs.count((True, True)),
        f"only_{names[0]}_right": only_a,
        f"only_{names[1]}_right": only_b,
        "both_wrong": pairs.count((False, False)),
        "accuracy_difference": (only_b - only_a) / len(pairs),
        "mcnemar_exact_p": exact_mcnemar(only_a, only_b),
    }
    if all("text" in item for item in gold):
        result["by_summary"] = compare_by_summary(gold, *right, names)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--a", type=Path, required=True)
    parser.add_argument("--b", type=Path, required=True)
    parser.add_argument("--names", nargs=2, default=["a", "b"])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = compare(
        read_jsonl(args.gold), read_jsonl(args.a), read_jsonl(args.b), tuple(args.names)
    )
    report = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report)


if __name__ == "__main__":
    main()
