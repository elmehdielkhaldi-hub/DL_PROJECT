"""Run Y5, A5 and Y6 with optional local inference."""

import argparse
import asyncio
import json
import sys
from contextlib import nullcontext

from app.agents.investigation import Investigation, InvestigationAgent
from app.agents.investigation.prompt import SYSTEM, build_prompt
from app.agents.investigation.agent import InvestigationState, InvestigationUpdate
from app.agents.investigation.workflow import build_investigation, neighbor_ids
from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.contracts import Alert, Assessment
from app.inference.fake import FakeInferenceClient
from app.inference.local_chat import LocalChatClient
from app.llmops.langfuse import trace_investigation
from app.rag.graph import GraphRetriever
from app.threat_intel import ThreatCatalog
from demo_graph import demo_alert, local_driver

_ANCHOR = """
MATCH (:Incident {split:'train'})-[:CONTAINS]->(a:Alert {id:$anchor})
RETURN DISTINCT a.id AS id, a.first_seen AS stamp, a.last_seen AS last_seen,
                a.technique_ids AS techniques
"""


async def simulated_investigation(state: InvestigationState) -> InvestigationUpdate:
    ids = neighbor_ids(state)
    client = None
    if ids:
        fixture = Assessment(
            summary="Hypothèse simulée : les deux alertes pourraient relever de la même activité.",
            severity="low",
            evidence_ids=[f"guide:alert:{ids[0]}"],
            recommendation="Comparer les événements dans leurs journaux d’origine.",
        )
        client = FakeInferenceClient(fixture.model_dump_json())
    return await InvestigationAgent(client)(state)


async def run(
    alert_id: str,
    *,
    mode: str = "fake",
    port: int = 8081,
    trace: bool = False,
    langfuse: bool = False,
    client: LocalChatClient | None = None,
) -> Investigation:
    if mode == "fake":
        agent = simulated_investigation
    elif mode == "preview":
        agent = InvestigationAgent()
    elif mode == "qwen":
        agent = InvestigationAgent(
            client or LocalChatClient("Qwen/Qwen2.5-3B-Instruct", port=port),
            timeout_s=client.timeout_s if client else 120,
        )
    else:
        raise ValueError("Unknown investigation mode")

    scope = trace_investigation(mode) if langfuse else nullcontext()
    async with scope as trace_id, local_driver() as driver:
        if trace_id:
            print(f"Langfuse trace ID: {trace_id}", file=sys.stderr)
        async with asyncio.timeout(15):
            async with driver.session(
                database="neo4j", default_access_mode="READ"
            ) as session:
                rows = await (await session.run(_ANCHOR, anchor=alert_id)).data()
        if not rows or not rows[0]["stamp"]:
            raise ValueError("Missing GUIDE alert or timestamp")
        row = rows[0]
        payload = demo_alert(alert_id).model_dump()
        payload["observed_at"] = row["stamp"]
        initial: InvestigationState = {
            "alert": Alert.model_validate(payload),
            "threat_indicators": row["techniques"] or [],
            "last_seen": {alert_id: row["last_seen"]} if row["last_seen"] else {},
        }
        workflow = build_investigation(
            KnowledgeGraphAgent(GraphRetriever(driver)),
            ThreatIntelligenceAgent(ThreatCatalog.load(), top_k=20),
            agent,
            driver=driver,
        )
        if trace:
            async for kind, data in workflow.astream(
                initial, stream_mode=["updates", "values"]
            ):
                if kind == "updates":
                    for name, fields in data.items():
                        print(f"{name} -> {', '.join(fields)}", file=sys.stderr)
                else:
                    state = data
        else:
            state = await workflow.ainvoke(initial)
    report = Investigation.model_validate_json(state["investigation"])
    if mode == "preview":
        print(
            json.dumps(
                {
                    "system": SYSTEM,
                    "user": json.loads(build_prompt(state["alert"], report)),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-id", default="14-21517:670874")
    parser.add_argument("--mode", choices=["fake", "preview", "qwen"], default="fake")
    parser.add_argument("--port", type=int, default=8081)
    parser.add_argument(
        "--ollama", action="store_true", help="Use local Qwen 3B Q4_K_M on port 11434"
    )
    parser.add_argument(
        "--langfuse", action="store_true", help="Export local OTLP observations"
    )
    parser.add_argument(
        "--trace",
        action="store_true",
        help="Show completed nodes and field names on stderr",
    )
    args = parser.parse_args()
    if args.ollama and args.mode != "qwen":
        parser.error("--ollama requires --mode qwen")
    local_model = (
        LocalChatClient("qwen2.5:3b-instruct-q4_K_M", port=11434, timeout_s=300)
        if args.ollama
        else None
    )
    print(f"Mode Y6 : {args.mode}", file=sys.stderr)
    try:
        result = asyncio.run(
            run(
                args.alert_id,
                mode=args.mode,
                port=args.port,
                trace=args.trace,
                langfuse=args.langfuse,
                client=local_model,
            )
        )
    except ConnectionRefusedError:
        parser.error("Serveur local inaccessible. Vérifier le service et le port.")
    if args.mode != "preview":
        print(result.model_dump_json(indent=2))
