"""Write the predictions of two simple rules that the language model should beat.

majority: always answer BenignPositive, the most frequent grade in GUIDE.
detector: answer the most frequent training grade of the incident's main detector.

Usage:
    python models/benchmark/baselines.py --data datasets/processed/guide_v1 --split val
"""

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

DEFAULT = "BenignPositive"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def main_detector(text: str) -> str:
    match = re.search(r"^Detector codes: (\d+)", text, re.MULTILINE)
    return match.group(1) if match else ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--split", choices=["val", "test"], default="val")
    parser.add_argument("--out", type=Path, default=Path("outputs/baselines"))
    args = parser.parse_args()

    grades = defaultdict(Counter)
    for item in read_jsonl(args.data / "train.jsonl"):
        grades[main_detector(item["text"])][item["label"]] += 1
    rules = {
        "majority": lambda text: DEFAULT,
        "detector": lambda text: max(
            sorted(grades[main_detector(text)]),
            key=lambda grade: grades[main_detector(text)][grade],
            default=DEFAULT,
        ),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rule in rules.items():
        path = args.out / f"{name}_{args.split}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as stream:
            for item in read_jsonl(args.data / f"{args.split}.jsonl"):
                answer = json.dumps({"triage": rule(item["text"])})
                row = {"uid": item["uid"], "raw_output": answer}
                stream.write(json.dumps(row) + "\n")
        print(path)


if __name__ == "__main__":
    main()
