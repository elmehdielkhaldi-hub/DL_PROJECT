"""Count which GUIDE val incidents would reach each step of the response policy.

Triage replays recorded model answers, as in evaluate_triage. Links between alerts
exist only for `train`, so this measures who is eligible, not the chosen entity.

Usage:
    PYTHONPATH=backend:. python -m scripts.evaluate_response --val datasets/processed/guide_v1/val.jsonl
        --pred outputs/qwen/qwen_val.jsonl --out experiments/results/response_policy_val.json
"""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from app.agents.response.policy import VERSION, confirmed_attack, select_actions
from models.benchmark.evaluate import read_jsonl
from scripts.evaluate_triage import alert, replay


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--val", type=Path, required=True)
    parser.add_argument("--pred", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = read_jsonl(args.val)
    if {row["split"] for row in rows} != {"val"}:
        raise SystemExit("Only the validation split is allowed here.")
    answers = {row["uid"]: row["raw_output"] for row in read_jsonl(args.pred)}
    results = asyncio.run(replay(rows, answers))
    truth = {row["uid"]: row["label"] for row in rows}
    groups = {
        "ticket": [u for u, t in results.items() if select_actions(alert(u), t, {})],
        "containment_eligible": [u for u, t in results.items() if confirmed_attack(t)],
        "containment_without_agreement": [
            u for u, t in results.items() if t.grade == "TruePositive"
        ],
    }
    report = {
        "policy_version": VERSION,
        "incidents": len(rows),
        **{
            name: {"incidents": len(uids), "labels": Counter(truth[u] for u in uids)}
            for name, uids in groups.items()
        },
    }
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
