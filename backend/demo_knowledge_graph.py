"""Run one Knowledge Graph agent step against local Neo4j."""

import argparse
import asyncio
import json
import logging

from app.agents.knowledge_graph import KnowledgeGraphAgent, KnowledgeGraphState
from app.agents.knowledge_graph.workflow import build_knowledge_graph
from app.rag.graph import GraphRetriever
from demo_graph import demo_alert, local_driver


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-id", default="14-21517:670874")
    parser.add_argument("--query", default="")
    parser.add_argument("--top-k", type=int, default=5, choices=range(1, 21))
    parser.add_argument(
        "--json", action="store_true", help="Print the full state update"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    state: KnowledgeGraphState = {"alert": demo_alert(args.alert_id)}
    async with local_driver() as driver:
        node = KnowledgeGraphAgent(
            GraphRetriever(driver), query=args.query, top_k=args.top_k
        )
        workflow = build_knowledge_graph(node)
        update = await workflow.ainvoke(state)
    if args.json:
        print(
            json.dumps(
                {
                    "graph_summary": update["graph_summary"],
                    "graph_evidence": [
                        e.model_dump() for e in update["graph_evidence"]
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"Alerte {args.alert_id} | {len(update['graph_evidence'])} preuves")
        print(update["graph_summary"])


if __name__ == "__main__":
    asyncio.run(main())
