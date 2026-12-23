"""Check the guide_v1 dataset and print a summary that can go in the report."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "datasets/processed/guide_v1")
SPLITS = ["train", "val", "test", "smoke"]
LABELS = ["BenignPositive", "FalsePositive", "TruePositive"]


def read(split: str) -> list[dict]:
    path = DATA / f"{split}.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(name: str, ok: bool) -> bool:
    print(f"[{'OK' if ok else 'FAIL'}] {name}")
    return ok


data = {split: read(split) for split in SPLITS}
manifest = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))

print("| split | incidents | " + " | ".join(LABELS) + " |")
print("|---|---:|" + "---:|" * len(LABELS))
for split in SPLITS:
    counts = Counter(item["label"] for item in data[split])
    cells = " | ".join(str(counts[label]) for label in LABELS)
    print(f"| {split} | {len(data[split])} | {cells} |")
print()

uids = [item["uid"] for split in SPLITS for item in data[split]]
leaks = [
    item
    for split in SPLITS
    for item in data[split]
    if re.search(r"TruePositive|FalsePositive|BenignPositive|Grade", item["text"])
]
train_counts = Counter(item["label"] for item in data["train"])
hashes_ok = all(
    sha256(DATA / name) == info["sha256"] for name, info in manifest["files"].items()
)

results = [
    check("no incident appears in two splits", len(uids) == len(set(uids))),
    check("no label appears in any text", not leaks),
    check("train is balanced", len(set(train_counts.values())) == 1),
    check("files match the SHA-256 of manifest.json", hashes_ok),
]
print("\nExample of a text given to the model:\n")
print(data["smoke"][0]["text"])
sys.exit(0 if all(results) else 1)
