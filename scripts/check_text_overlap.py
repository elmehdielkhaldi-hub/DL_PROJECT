"""Measure how many incident summaries are repeated in train, val and test."""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "datasets/processed/guide_v1")


def read(split: str) -> list[dict]:
    path = DATA / f"{split}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


train = read("train")
labels_by_text: dict[str, Counter] = defaultdict(Counter)
for item in train:
    labels_by_text[item["text"]][item["label"]] += 1

conflicts = sum(len(labels) > 1 for labels in labels_by_text.values())
print(f"train: {len(train)} incidents, {len(labels_by_text)} distinct texts")
print(f"train texts that appear with several different labels: {conflicts}")

for split in ("val", "test"):
    items = read(split)
    seen = [item for item in items if item["text"] in labels_by_text]
    # Answer with the most frequent train label of the identical text.
    correct = sum(
        labels_by_text[item["text"]].most_common(1)[0][0] == item["label"]
        for item in seen
    )
    print(f"{split}: {len(seen)} of {len(items)} texts also appear in train")
    print(f"{split}: on those texts, copying the train label is right {correct} times")
