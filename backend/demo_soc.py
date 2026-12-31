"""Run the six agents on one GUIDE train alert, from triage to human approval.

Neo4j is required. Vector and hybrid searches also need the local ChromaDB index.
Without --approve, every action stays pending. Execution is always simulated.
"""

import argparse
import asyncio
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter

from app.agents.investigation import Investigation, InvestigationAgent
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.rag import RagAgent
from app.agents.response import ResponseAgent
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.triage import TriageAgent
from app.agents.triage.rule import DetectorRule
from app.agents.workflow import build_soc_workflow
from app.contracts import Alert
from app.inference.fake import FakeInferenceClient
from app.inference.local_chat import LocalChatClient
from app.llmops.langfuse import trace_investigation
from app.rag.base import Retriever
from app.rag.graph import GraphRetriever
from app.rag.hybrid import HybridRetriever
from app.rag.no_rag import NoRagRetriever
from app.security.audit import AuditedGate, AuditLog, verify
from app.security.tools import ActionGate
from app.threat_intel import ThreatCatalog
from demo_graph import demo_alert, local_driver
from demo_investigation import _ANCHOR, simulated_investigation
from demo_response import TRAIN, read

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / ".local/audit/soc_demo.jsonl"
OLLAMA_MODEL = "qwen2.5:3b-instruct-q4_K_M"


def open_retriever(mode: str, driver) -> Retriever:
    """Open only the services that the chosen mode needs."""
    if mode == "no_rag":
        return NoRagRetriever()
    if mode == "graph":
        return GraphRetriever(driver)
    # Imported here: fastembed is an optional dependency of the documentary search.
    sys.path.insert(0, str(ROOT))
    from scripts.hybrid_rag import document_retriever
    from scripts.vector_sources import DEFAULT_PROCESSED

    documents = document_retriever(
        argparse.Namespace(
            processed=DEFAULT_PROCESSED,
            cache_dir=ROOT / ".local/models/vector",
            lexical_dir=ROOT / ".local/indexes/vector",
            url="http://127.0.0.1:8001",
            threads=2,
            candidates=25,
        )
    )
    if mode == "vector":
        return documents
    return HybridRetriever(documents, GraphRetriever(driver))


async def initial_state(driver, alert_id: str) -> dict:
    uid = alert_id.partition(":")[0]
    summary = next((r["text"] for r in read(TRAIN) if r["uid"] == uid), None)
    async with asyncio.timeout(15):
        async with driver.session(
            database="neo4j", default_access_mode="READ"
        ) as session:
            rows = await (await session.run(_ANCHOR, anchor=alert_id)).data()
    if summary is None or not rows or not rows[0]["stamp"]:
        raise SystemExit("Alerte absente de GUIDE train ou de Neo4j.")
    row = rows[0]
    alert = {**demo_alert(alert_id).model_dump(), "observed_at": row["stamp"]}
    return {
        "alert": Alert.model_validate(alert),
        "incident_summary": summary,
        "threat_indicators": row["techniques"] or [],
        "last_seen": {alert_id: row["last_seen"]} if row["last_seen"] else {},
    }


def show(state: dict) -> None:
    triage, plan = state["triage"], state["response"]
    print(f"\nTriage : {triage.grade}, priorité {triage.priority}")
    print(f"  {triage.reason}")
    if found := state.get("retrieval"):
        print(f"\nRAG ({found.mode}) : {len(found.evidence)} preuves")
        for item in found.evidence:
            print(f"- [{item.source_id}] {item.content.splitlines()[0]}")
    if raw := state.get("investigation"):
        report = Investigation.model_validate_json(raw)
        print(
            f"\nInvestigation : {len(report.timeline)} alertes datées, "
            f"{len(report.facts)} faits"
        )
        for item in report.hypotheses:
            print(f"- {item.text} [{', '.join(item.evidence_ids)}]")
    print("\nConclusion")
    print(f"- {state['assessment'].summary}")
    print(f"- {state['assessment'].recommendation}")
    print("\nActions en attente d’un accord humain")
    for item in plan.pending_actions:
        print(f"- {item.action} {item.parameters} : {item.reason}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-id", default="507-58263:599600")
    parser.add_argument("--mode", choices=["fake", "ollama", "local"], default="fake")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument(
        "--rag", choices=["no_rag", "vector", "graph", "hybrid"], default="hybrid"
    )
    parser.add_argument("--langfuse", action="store_true")
    parser.add_argument("--approve", metavar="ANALYST", help="Approve every action")
    args = parser.parse_args()

    if args.mode == "fake":
        client = FakeInferenceClient(json.dumps({"triage": "TruePositive"}))
        investigation = simulated_investigation
    else:
        client = (
            LocalChatClient(OLLAMA_MODEL, port=11434, timeout_s=300)
            if args.mode == "ollama"
            else LocalChatClient(
                "Qwen/Qwen2.5-3B-Instruct", port=args.port, timeout_s=300
            )
        )
        investigation = InvestigationAgent(client, timeout_s=300)
    gate = AuditedGate(ActionGate(), AuditLog(AUDIT))
    trace = (
        trace_investigation(
            "fake" if args.mode == "fake" else "qwen", name="CyberSOC Workflow"
        )
        if args.langfuse
        else nullcontext()
    )
    async with local_driver() as driver:
        state = await initial_state(driver, args.alert_id)
        try:
            retriever = open_retriever(args.rag, driver)
        except (ImportError, OSError, ValueError) as exc:
            raise SystemExit(
                f"Index documentaire indisponible ({type(exc).__name__}). Suivre "
                "docs/vector-rag.md, démarrer ChromaDB, ou utiliser --rag graph."
            ) from exc
        workflow = build_soc_workflow(
            triage=TriageAgent(DetectorRule.load(), client=client, timeout_s=300),
            knowledge_graph=KnowledgeGraphAgent(GraphRetriever(driver)),
            threat_intelligence=ThreatIntelligenceAgent(ThreatCatalog.load()),
            rag=RagAgent(retriever, timeout_s=60),
            investigation=investigation,
            response=ResponseAgent(gate.propose),
            driver=driver,
        )
        print(f"Alerte {args.alert_id}, modèle : {args.mode}, RAG : {args.rag}\n")
        async with trace:
            start = perf_counter()
            async for kind, data in workflow.astream(
                state, stream_mode=["updates", "values"]
            ):
                if kind == "values":
                    state = data
                    continue
                for name, update in data.items():
                    failed = (update or {}).get("failures")
                    status = f"ÉCHEC ({failed[0].reason})" if failed else "ok"
                    print(f"{name:<20} {status:<18} {perf_counter() - start:7.2f} s")
                start = perf_counter()
    show(state)
    if args.approve:
        for item in state["response"].pending_actions:
            gate.approve(item.request_id, args.approve)
            result = gate.execute(item.request_id)
            print(f"  {result.action} : approuvée par {result.approver}, simulée")
    print(f"\nJournal vérifié : {verify(AUDIT)[0]} lignes")


if __name__ == "__main__":
    asyncio.run(main())
