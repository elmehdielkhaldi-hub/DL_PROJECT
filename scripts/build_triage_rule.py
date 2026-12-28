"""Build the detector rule of the Triage agent from GUIDE train.

Same rule as models/benchmark/baselines.py: the most frequent grade of each detector,
in alphabetical order for equal counts.

Usage:
    PYTHONPATH=backend:. python -m scripts.build_triage_rule --data datasets/processed/guide_v1
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.agents.triage.rule import DATA
from app.agents.triage.summary import main_detector


def build(train: bytes) -> dict:
    grades = defaultdict(Counter)
    rows = [json.loads(line) for line in train.decode("utf-8").splitlines()]
    for row in rows:
        if detector := main_detector(row["text"]):
            grades[detector][row["label"]] += 1
    return {
        "source": "Microsoft GUIDE, guide_v1/train.jsonl",
        "train_sha256": hashlib.sha256(train).hexdigest(),
        "incidents": len(rows),
        "grades": {
            code: max(sorted(counts), key=counts.__getitem__)
            for code, counts in sorted(grades.items(), key=lambda item: int(item[0]))
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    table = build((args.data / "train.jsonl").read_bytes())
    DATA.write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(table['grades'])} detectors written to {DATA}")


if __name__ == "__main__":
    main()
