"""Triage one local GUIDE validation incident, with or without a local model."""

import argparse
import asyncio
import json
from pathlib import Path

from app.agents.triage import TriageAgent
from app.agents.triage.rule import DetectorRule
from app.agents.triage.workflow import build_triage
from app.inference.fake import FakeInferenceClient
from app.inference.local_chat import LocalChatClient
from demo_graph import demo_alert

VAL = Path(__file__).resolve().parents[1] / "datasets/processed/guide_v1/val.jsonl"


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uid", default="35-544214")
    parser.add_argument("--mode", choices=["rule", "fake", "local"], default="rule")
    parser.add_argument("--fake-grade", default="BenignPositive")
    parser.add_argument("--model", default="Qwen/Qwen2.5-3B-Instruct")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--inject", default="", help="Text added like a hostile log")
    args = parser.parse_args()
    client = None
    if args.mode == "fake":
        client = FakeInferenceClient(json.dumps({"triage": args.fake_grade}))
    elif args.mode == "local":
        client = LocalChatClient(args.model, port=args.port)
    rows = [json.loads(line) for line in VAL.read_text(encoding="utf-8").splitlines()]
    summary = next((row["text"] for row in rows if row["uid"] == args.uid), None)
    if summary is None:
        parser.error("Unknown validation incident")
    if args.inject:
        summary += f"\nAlert title: {args.inject}"
    print(summary, end="\n\n")
    workflow = build_triage(TriageAgent(DetectorRule.load(), client=client))
    state = {"alert": demo_alert(args.uid), "incident_summary": summary}
    print((await workflow.ainvoke(state))["triage"].model_dump_json(indent=2))


if __name__ == "__main__":
    asyncio.run(main())
