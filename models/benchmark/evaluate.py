"""Score triage predictions. The same script serves Qwen, Phi and the final model.

Predictions are JSONL, one line per incident:
    {"uid": "1-2", "raw_output": "...", "latency_s": 1.2, "ttft_s": 0.1, "new_tokens": 9}
Only uid and raw_output are required. This file only needs the standard library.

Usage:
    python models/benchmark/evaluate.py --gold val.jsonl --pred phi.jsonl --out phi.json
"""

import argparse
import json
import re
from pathlib import Path
from statistics import mean, median

LABELS = ["BenignPositive", "FalsePositive", "TruePositive"]
INVALID = "Invalid"


def read_jsonl(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def extract_label(text: str) -> str | None:
    """Return the predicted grade if the text is an object with a known grade."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    label = data.get("triage") if isinstance(data, dict) else None
    return label if isinstance(label, str) and label in LABELS else None


def parse_output(raw: str) -> tuple[str, bool]:
    """Return the grade and whether the whole answer respects the JSON format.

    A correct object surrounded by extra text still gives a grade, but it counts as
    a format error. An answer without a usable object is Invalid.
    """
    label = extract_label(raw.strip())
    if label:
        return label, True
    for candidate in re.findall(r"\{[^{}]*\}", raw):
        label = extract_label(candidate)
        if label:
            return label, False
    return INVALID, False


def ratio(top: int, bottom: int) -> float:
    return top / bottom if bottom else 0.0


def evaluate(gold: list[dict], predictions: list[dict]) -> dict:
    """Compare predictions with the labels. A missing answer counts as an error."""
    truth = {item["uid"]: item["label"] for item in gold}
    by_uid = {item["uid"]: item for item in predictions}
    if len(by_uid) != len(predictions):
        raise ValueError("Several predictions use the same uid.")
    if by_uid.keys() - truth.keys():
        raise ValueError("Some predictions do not belong to this split.")

    matrix = {t: dict.fromkeys([*LABELS, INVALID], 0) for t in LABELS}
    valid = 0
    for uid, label in truth.items():
        raw = by_uid.get(uid, {}).get("raw_output", "")
        predicted, is_json = parse_output(raw)
        matrix[label][predicted] += 1
        valid += is_json

    per_class = {}
    for label in LABELS:
        hits = matrix[label][label]
        precision = ratio(hits, sum(matrix[t][label] for t in LABELS))
        recall = ratio(hits, sum(matrix[label].values()))
        f1 = ratio(2 * precision * recall, precision + recall)
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1}

    result = {
        "incidents": len(truth),
        "missing_predictions": len(truth.keys() - by_uid.keys()),
        "accuracy": ratio(sum(matrix[c][c] for c in LABELS), len(truth)),
        "macro_precision": mean(c["precision"] for c in per_class.values()),
        "macro_recall": mean(c["recall"] for c in per_class.values()),
        "macro_f1": mean(c["f1"] for c in per_class.values()),
        "json_valid_rate": ratio(valid, len(truth)),
        "per_class": per_class,
        "confusion_matrix": matrix,
    }
    # Performance is reported only when it was really measured.
    for name in ("latency_s", "ttft_s"):
        values = [p[name] for p in predictions if p.get(name) is not None]
        if values:
            result[name] = {"mean": mean(values), "median": median(values)}
    timed = [p for p in predictions if p.get("latency_s") and p.get("new_tokens")]
    if timed:
        tokens = sum(p["new_tokens"] for p in timed)
        result["tokens_per_s"] = tokens / sum(p["latency_s"] for p in timed)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--pred", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(
        evaluate(read_jsonl(args.gold), read_jsonl(args.pred)), indent=2
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
