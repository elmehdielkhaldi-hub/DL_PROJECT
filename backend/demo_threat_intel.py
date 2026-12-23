"""Run the Threat Intelligence agent offline, or after the graph agent."""

import argparse
import asyncio

from app.agents.knowledge_graph import KnowledgeGraphAgent
from app.agents.threat_intelligence import ThreatIntelligenceAgent
from app.agents.threat_intelligence.workflow import build_threat_intelligence
from app.rag.graph import GraphRetriever
from app.threat_intel import ThreatCatalog
from app.threat_intel.guide import alert_techniques
from demo_graph import demo_alert, local_driver


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "indicators", nargs="*", help="ATT&CK technique or CVE identifiers"
    )
    parser.add_argument(
        "--alert-id", help="GUIDE alert: read its techniques from local Neo4j"
    )
    args = parser.parse_args()
    if not args.indicators and not args.alert_id:
        parser.error("Give at least one indicator or --alert-id")
    agent = ThreatIntelligenceAgent(ThreatCatalog.load())
    state = {
        "alert": demo_alert(args.alert_id or "demo"),
        "threat_indicators": args.indicators,
    }
    if args.alert_id:
        async with local_driver() as driver:
            state["threat_indicators"] += await alert_techniques(driver, args.alert_id)
            graph_agent = KnowledgeGraphAgent(GraphRetriever(driver))
            workflow = build_threat_intelligence(agent, graph_agent=graph_agent)
            result = await workflow.ainvoke(state)
    else:
        result = await build_threat_intelligence(agent).ainvoke(state)
    print(f"{len(result['threat_evidence'])} preuve(s)")
    print(result["threat_summary"])


if __name__ == "__main__":
    asyncio.run(main())
