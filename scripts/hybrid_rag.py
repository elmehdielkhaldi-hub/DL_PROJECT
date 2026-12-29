"""Run the RAG agent on local ChromaDB and Neo4j with one retrieval mode."""

import argparse
import asyncio
import json
import os
from pathlib import Path

from app.agents.rag import RagAgent
from app.agents.rag.workflow import build_rag
from app.rag.base import Retriever
from app.rag.graph import GraphRetriever
from app.rag.hybrid import HybridRetriever
from app.rag.no_rag import NoRagRetriever
from app.rag.vector import ChromaVectorIndex, VectorRetriever
from app.rag.vector.embeddings import BgeEmbedder
from app.rag.vector.lexical import LexicalIndex
from app.rag.vector.ranking import DocumentRetriever
from demo_graph import demo_alert, local_driver

from scripts.vector_sources import (
    DEFAULT_MANIFEST,
    DEFAULT_PROCESSED,
    load_manifest,
    load_prepared_corpus,
)


def document_retriever(args: argparse.Namespace) -> DocumentRetriever:
    """Open the indexes built by `scripts.vector_rag index --strategy rrf`."""
    corpus = load_prepared_corpus(load_manifest(DEFAULT_MANIFEST), args.processed)
    embedder = BgeEmbedder(args.cache_dir, args.threads)
    collection = ChromaVectorIndex(args.url).open(corpus, embedder.identity)
    return DocumentRetriever(
        LexicalIndex(args.lexical_dir, corpus, embedder.identity),
        VectorRetriever(collection, embedder),
        args.candidates,
    )


async def run(args: argparse.Namespace) -> dict:
    """Open only the services required by the selected mode."""

    async def ask(retriever: Retriever) -> dict:
        # The first query may load the embedding model, hence the longer timeout.
        agent = RagAgent(retriever, query=args.query, top_k=args.top_k, timeout_s=60)
        return await build_rag(agent).ainvoke({"alert": demo_alert(args.alert_id)})

    if args.mode == "no_rag":
        return await ask(NoRagRetriever())
    documents = document_retriever(args) if args.mode != "graph" else None
    if args.mode == "vector":
        return await ask(documents)
    async with local_driver() as driver:
        graph = GraphRetriever(driver)
        if args.mode == "graph":
            return await ask(graph)
        return await ask(HybridRetriever(documents, graph, candidates=args.candidates))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", required=True)
    parser.add_argument("--alert-id", default="14-21517:670874")
    parser.add_argument(
        "--mode", choices=("no_rag", "vector", "graph", "hybrid"), default="hybrid"
    )
    parser.add_argument("--top-k", type=int, default=5, choices=range(1, 21))
    parser.add_argument("--candidates", type=int, default=25)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED)
    parser.add_argument(
        "--url", default=os.environ.get("CHROMA_URL", "http://127.0.0.1:8001")
    )
    parser.add_argument("--cache-dir", type=Path, default=Path(".local/models/vector"))
    parser.add_argument(
        "--lexical-dir", type=Path, default=Path(".local/indexes/vector")
    )
    parser.add_argument("--json", action="store_true", help="Print the full evidence")
    args = parser.parse_args()
    if args.candidates < args.top_k:
        parser.error("--candidates must be at least --top-k.")

    result = asyncio.run(run(args))
    if args.json:
        print(
            json.dumps(
                result["retrieval"].model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"Mode {args.mode} | {len(result['retrieval'].evidence)} preuves")
        print(result["rag_summary"])


if __name__ == "__main__":
    main()
