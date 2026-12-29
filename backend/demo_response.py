"""Run Triage, Investigation and Response on one GUIDE train alert.

With --offline, the links come from the versioned Y6 references instead of Neo4j.
Without --approve, every action stays pending. Execution is always simulated.
"""

import argparse
import asyncio
import json
from pathlib import Path

from app.agents.investigation import InvestigationAgent
from app.agents.investigation.workflow import build_investigation
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.response import ResponseAgent
from app.agents.response.workflow import build_response
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.triage import TriageAgent
from app.agents.triage.rule import DetectorRule
from app.agents.triage.workflow import build_triage
from app.inference.fake import FakeInferenceClient
from app.inference.local_chat import LocalChatClient
from app.rag.graph import GraphRetriever
from app.rag.graph_evidence import ENTITY_LABELS, neighbor_evidence
from app.security.audit import AuditedGate, AuditLog, verify
from app.security.tools import ActionGate
from app.threat_intel import ThreatCatalog
from app.threat_intel.guide import alert_techniques
from demo_graph import demo_alert, local_driver

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT / "datasets/processed/guide_v1/train.jsonl"
REFERENCES = ROOT / "experiments/evaluation/investigation_v1.jsonl"
AUDIT = ROOT / ".local/audit/response_demo.jsonl"


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def offline_links(alert_id: str) -> dict:
    case = next((c for c in read(REFERENCES) if c["alert_id"] == alert_id), None)
    if case is None:
        raise SystemExit("This alert is not a Y6 reference. Start Neo4j instead.")
    links = {c["related_id"]: c["link"] for c in case["expected_correlations"]}
    return {
        # One example is the complete list only when a single entity is shared.
        "shared_entities": {
            key: {link["kind"]: [link["example_id"]]}
            for key, link in links.items()
            if link["shared_count"] == 1
        },
        "graph_evidence": [
            neighbor_evidence(
                alert_id,
                key,
                [f"{ENTITY_LABELS[link['kind']][0]} {link['example_id']}"],
            )
            for key, link in links.items()
        ],
    }


async def respond_with_graph(agent: ResponseAgent, state: dict) -> dict:
    async with local_driver() as driver:
        state["threat_indicators"] = await alert_techniques(driver, state["alert"].id)
        workflow = build_investigation(
            KnowledgeGraphAgent(GraphRetriever(driver)),
            ThreatIntelligenceAgent(ThreatCatalog.load()),
            InvestigationAgent(),
            driver=driver,
        )
        # The investigation workflow drops the fields it does not know, like triage.
        state |= await workflow.ainvoke(state)
        return await build_response(agent, driver=driver).ainvoke(state)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-id", default="507-58263:599600")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--mode", choices=["fake", "local"], default="fake")
    parser.add_argument("--fake-grade", default="TruePositive")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument("--approve", metavar="ANALYST", help="Approve every action")
    args = parser.parse_args()

    uid = args.alert_id.partition(":")[0]
    summary = next((r["text"] for r in read(TRAIN) if r["uid"] == uid), None)
    if summary is None:
        parser.error("Unknown training incident")
    client = (
        FakeInferenceClient(json.dumps({"triage": args.fake_grade}))
        if args.mode == "fake"
        else LocalChatClient("Qwen/Qwen2.5-3B-Instruct", port=args.port)
    )
    alert = demo_alert(args.alert_id)
    state = {"alert": alert, "incident_summary": summary}
    triage = build_triage(TriageAgent(DetectorRule.load(), client=client))
    grade = (await triage.ainvoke(state))["triage"]
    gate = AuditedGate(ActionGate(), AuditLog(AUDIT))
    agent = ResponseAgent(gate.propose)
    state = {"alert": alert, "triage": grade}
    if args.offline:
        state |= offline_links(alert.id)
        result = await build_response(agent).ainvoke(state)
    else:
        result = await respond_with_graph(agent, state)
    plan = result["response"]

    print(f"Alerte {alert.id} : {grade.grade}, priorité {grade.priority}")
    print("\nRecommandations")
    for item in plan.recommendations:
        sources = f" [{', '.join(item.evidence_ids)}]" if item.evidence_ids else ""
        print(f"- {item.text}{sources}")
    print("\nActions en attente d’un accord humain")
    for item in plan.pending_actions:
        print(f"- {item.action} {item.parameters} : {item.reason}")
        if args.approve:
            gate.approve(item.request_id, args.approve)
            result = gate.execute(item.request_id)
            print(f"  approuvée par {result.approver}, exécution : {result.status}")
    print(f"\nJournal vérifié : {verify(AUDIT)[0]} lignes")


if __name__ == "__main__":
    asyncio.run(main())
