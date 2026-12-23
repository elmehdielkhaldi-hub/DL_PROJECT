"""Run the graph retriever locally with a GUIDE ID and sample alert metadata."""

import argparse
import asyncio
import os
from pathlib import Path

from neo4j import AsyncDriver, AsyncGraphDatabase

from app.contracts import Alert
from app.rag.graph import GraphRetriever
from app.rag.graph_evidence import graph_context


def local_driver() -> AsyncDriver:
    env_file = Path(__file__).resolve().parents[1] / ".env"
    lines = (
        env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    )
    config = dict(
        line.split("=", 1)
        for line in lines
        if line.startswith("NEO4J_") and "=" in line
    )
    config.update({k: v for k, v in os.environ.items() if k.startswith("NEO4J_")})
    if not config.get("NEO4J_PASSWORD"):
        raise ValueError("Set NEO4J_PASSWORD in .env or the environment.")
    uri = "bolt://127.0.0.1:" + config.get("NEO4J_BOLT_PORT", "7687")
    auth = (config.get("NEO4J_USERNAME", "neo4j"), config["NEO4J_PASSWORD"])
    return AsyncGraphDatabase.driver(uri, auth=auth, max_transaction_retry_time=0)


def demo_alert(alert_id: str) -> Alert:
    # Only the ID participates in the lookup. Other fields are demo placeholders.
    return Alert(
        id=alert_id,
        observed_at="2024-01-01T00:00:00Z",
        source="GUIDE",
        title="Demo",
        severity="low",
        asset="demo",
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alert-id", default="14-21517:670874")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--context", action="store_true", help="Show only the model input evidence"
    )
    parser.add_argument(
        "--query", default="", help="Prioritize named kinds of graph evidence"
    )
    args = parser.parse_args()
    alert = demo_alert(args.alert_id)
    async with local_driver() as driver:
        result = await GraphRetriever(driver).retrieve(
            alert, query=args.query, top_k=args.top_k
        )
        print(
            graph_context(result) if args.context else result.model_dump_json(indent=2)
        )


if __name__ == "__main__":
    asyncio.run(main())
