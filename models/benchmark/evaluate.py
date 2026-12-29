"""Score triage predictions. The same script serves Qwen, Phi and the final model.

Predictions are JSONL, one line per incident:
    {"uid": "1-2", "raw_output": "...", "latency_s": 1.2, "ttft_s": 0.1, "new_tokens": 9}
Only uid and raw_output are required. This file only needs the standard library.
GPU memory cannot be computed afterwards: pass the value printed by the notebook.

Usage:
    python models/benchmark/evaluate.py --gold val.jsonl --pred phi.jsonl --out phi.json
        --vram-peak-gib 7.32

Add `--seen train.jsonl val.jsonl` to also score the incidents whose summary is absent
from these files.
"""

import argparse
import json
import re
from pathlib import Path
from statistics import mean, median

LABELS = ["BenignPositive", "FalsePositive", "TruePositive"]
INVALID = "Invalid"
_ID = re.compile(
    r"(?<![A-Z0-9])(?:CVE-\d{4}-\d{4,}|T\d{4}(?:\.\d{3})?)(?![A-Z0-9])", re.IGNORECASE
)
_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?!\w)")
_QUOTED = re.compile(r'"([^"\n]+)"')
_CAMEL_CASE = re.compile(r"\b[A-Z][a-z]+(?:[A-Z][a-z]+)+\b")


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


def cited_facts(text: str) -> tuple[set[str], set[str], set[str]]:
    """Return the ATT&CK/CVE IDs, numbers and named terms written in a text."""
    ids = {item.upper() for item in _ID.findall(text)}
    rest = _ID.sub(" ", text)
    names = {*_QUOTED.findall(rest), *_CAMEL_CASE.findall(rest)}
    names = {name.strip(" .,;:") for name in names} - {*LABELS, "triage", ""}
    return ids, {str(float(n)) for n in _NUMBER.findall(rest)}, names


def check_facts(raw: str, source: str) -> tuple[int, list[str]]:
    """Count the checkable facts in an answer and list those absent from the incident.

    The JSON answer is ignored. A last word without closing punctuation may be cut by
    the token limit: only a complete ID is kept from it, unless it is the beginning of
    a longer CVE of the incident. A parent technique is supported by its sub-technique.
    """
    text = re.sub(r"\{[^{}]*\}", " ", raw).rstrip()
    source_ids = {item.upper() for item in _ID.findall(source)}
    last_ids: set[str] = set()
    if text and not text.endswith((".", "!", "?", ";", ":", ")", "]", '"')):
        text, last = re.fullmatch(r"(.*?)(\S+)", text, re.DOTALL).groups()
        last_ids = {
            item.upper()
            for item in _ID.findall(last)
            if not any(
                known.startswith(item.upper()) and known != item.upper()
                for known in source_ids
                if known.startswith("CVE-")
            )
        }
    ids, numbers, names = cited_facts(text)
    ids |= last_ids
    source_ids |= {item.split(".")[0] for item in source_ids}
    # Digits inside a technique or CVE ID are not quantities.
    source_numbers = {
        str(float(n)) for n in re.findall(r"\d+(?:\.\d+)?", _ID.sub(" ", source))
    }
    unsupported = sorted(ids - source_ids) + sorted(numbers - source_numbers)
    unsupported += sorted(n for n in names if n.casefold() not in source.casefold())
    return len(ids) + len(numbers) + len(names), unsupported


def ratio(top: int, bottom: int) -> float:
    return top / bottom if bottom else 0.0


def measure_hallucination(gold: list[dict], by_uid: dict[str, dict]) -> dict:
    """Count answers that state a fact absent from their own incident."""
    checkable, wrong = 0, {}
    for item in gold:
        raw = by_uid.get(item["uid"], {}).get("raw_output", "")
        facts, unsupported = check_facts(raw, item["text"])
        checkable += bool(facts)
        if unsupported:
            wrong[item["uid"]] = unsupported
    return {
        "answers_with_checkable_facts": checkable,
        "answers_with_unsupported_facts": len(wrong),
        "rate_all_answers": ratio(len(wrong), len(gold)),
        "rate_checkable_answers": len(wrong) / checkable if checkable else None,
        "unsupported_facts": wrong,
    }


def evaluate(
    gold: list[dict], predictions: list[dict], *, vram_peak_gib: float | None = None
) -> dict:
    """Compare predictions with the labels. A missing answer counts as an error."""
    truth = {item["uid"]: item["label"] for item in gold}
    if len(truth) != len(gold):
        raise ValueError("Several incidents use the same uid.")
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
    if all("text" in item for item in gold):
        result["hallucination"] = measure_hallucination(gold, by_uid)
    # Performance is reported only when it was really measured.
    for name in ("latency_s", "ttft_s"):
        values = [p[name] for p in predictions if p.get(name) is not None]
        if values:
            result[name] = {"mean": mean(values), "median": median(values)}
    timed = [p for p in predictions if p.get("latency_s") and p.get("new_tokens")]
    if timed:
        tokens = sum(p["new_tokens"] for p in timed)
        result["tokens_per_s"] = tokens / sum(p["latency_s"] for p in timed)
    if vram_peak_gib is not None:
        result["vram_peak_gib"] = vram_peak_gib
    return result


def evaluate_unseen(
    gold: list[dict], predictions: list[dict], seen: list[dict]
) -> dict:
    """Score only the incidents whose summary is new, ignoring case and spacing."""

    def key(item: dict) -> str:
        return " ".join(item["text"].casefold().split())

    known = {key(item) for item in seen}
    new = [item for item in gold if key(item) not in known]
    uids = {item["uid"] for item in new}
    return evaluate(new, [p for p in predictions if p["uid"] in uids])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--pred", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--vram-peak-gib", type=float)
    parser.add_argument("--seen", type=Path, nargs="+", default=[])
    args = parser.parse_args()
    gold, predictions = read_jsonl(args.gold), read_jsonl(args.pred)
    result = evaluate(gold, predictions, vram_peak_gib=args.vram_peak_gib)
    if args.seen:
        seen = [item for path in args.seen for item in read_jsonl(path)]
        result["unseen_summaries"] = evaluate_unseen(gold, predictions, seen)
    report = json.dumps(result, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
