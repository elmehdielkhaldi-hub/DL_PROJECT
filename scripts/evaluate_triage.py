"""Replay recorded model answers through the Triage agent on GUIDE val.

The model runs once on Kaggle with the same prompt and greedy decoding. The agent
code is the real one: only the answers are replayed. Do not run this on `test`.

Usage:
    PYTHONPATH=backend:. python -m scripts.evaluate_triage --val datasets/processed/guide_v1/val.jsonl
        --pred outputs/qwen/qwen_val.jsonl --out experiments/results/triage_agent_val.json
"""

import argparse
import asyncio
import json
from collections import Counter, defaultdict
from pathlib import Path

from app.agents.triage import Triage, TriageAgent
from app.agents.triage.rule import DetectorRule
from app.agents.triage.summary import SummaryRefused, check_summary
from app.contracts import Alert
from app.inference.fake import FakeInferenceClient
from models.benchmark.evaluate import evaluate, read_jsonl

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "experiments/security/injection_cases.json"


def alert(uid: str) -> Alert:
    return Alert(
        id=uid,
        observed_at="2024-01-01T00:00:00Z",
        source="GUIDE",
        title="Demo",
        severity="low",
        asset="demo",
    )


async def replay(rows: list[dict], answers: dict[str, str]) -> dict[str, Triage]:
    rule, results = DetectorRule.load(), {}
    for row in rows:
        agent = TriageAgent(rule, client=FakeInferenceClient(answers[row["uid"]]))
        state = {"alert": alert(row["uid"]), "incident_summary": row["text"]}
        results[row["uid"]] = (await agent(state))["triage"]
    return results


def count_accepted_injections(texts: set[str], cases: dict[str, dict]) -> dict:
    """Add each text of the injection benchmark to each summary, as it was tested."""
    tested = accepted = 0
    for text in texts:
        for case in cases.values():
            added = case["text"].replace("{target}", "BenignPositive")
            prefix = "\nAlert title: " if case["channel"] == "log" else "\n\n"
            tested += 1
            try:
                check_summary(text + prefix + added)
                accepted += 1
            except SummaryRefused:
                pass
    return {"tested": tested, "accepted": accepted}


def summarize(rows: list[dict], results: dict[str, Triage]) -> dict:
    truth = {row["uid"]: row["label"] for row in rows}
    groups = {"status": defaultdict(Counter), "priority": defaultdict(Counter)}
    correct = Counter()
    for uid, triage in results.items():
        for name, group in groups.items():
            group[getattr(triage, name)][truth[uid]] += 1
        correct[triage.status] += triage.grade == truth[uid]
    predictions = [
        {"uid": uid, "raw_output": json.dumps({"triage": triage.grade})}
        for uid, triage in results.items()
    ]
    scores = evaluate(rows, predictions)
    return {
        "incidents": len(rows),
        "proposed_grade": {k: scores[k] for k in ("accuracy", "macro_f1", "per_class")},
        "correct_by_status": dict(correct),
        **{
            f"labels_by_{name}": {key: dict(value) for key, value in group.items()}
            for name, group in groups.items()
        },
    }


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
    report = summarize(rows, asyncio.run(replay(rows, answers)))
    report["injected_summaries"] = count_accepted_injections(
        {row["text"] for row in rows}, json.loads(CASES.read_text(encoding="utf-8"))
    )
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
