"""Build and evaluate the local Vector RAG collection using reviewed inputs."""

import argparse
import asyncio
import json
import os
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from statistics import fmean
from time import perf_counter

from app.contracts import Alert
from app.rag.base import Retriever
from app.rag.vector import ChromaVectorIndex, VectorRetriever
from app.rag.vector.corpus import index_name
from app.rag.vector.embeddings import BgeEmbedder
from app.rag.vector.lexical import LexicalIndex
from app.rag.vector.ranking import (
    RERANK_MODEL,
    RERANK_REVISION,
    RRF_CONSTANT,
    DocumentRetriever,
    PassageReranker,
)
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from scripts.vector_sources import (
    DEFAULT_MANIFEST,
    DEFAULT_PROCESSED,
    DEFAULT_RAW,
    load_manifest,
    load_prepared_corpus,
    prepare_sources,
)


class RetrievalCase(BaseModel):
    """A reviewed query with relevant document IDs."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    relevant: set[str] = Field(min_length=1)


def retrieval_scores(expected: set[str], ranked: list[str]) -> tuple[float, float]:
    """Return document recall and reciprocal rank within the retrieved chunks."""
    documents = [chunk_id.split(":")[1] for chunk_id in ranked]
    retrieved = expected.intersection(documents)
    reciprocal_rank = next(
        (1 / rank for rank, doc in enumerate(documents, 1) if doc in expected),
        0.0,
    )
    return len(retrieved) / len(expected), reciprocal_rank


async def evaluate(
    retriever: Retriever, cases: list[RetrievalCase], top_k: int
) -> dict:
    """Evaluate retrieval alone, without generating answers or using GUIDE labels."""
    results = []
    for case in cases:
        alert = _retrieval_context(case.id)
        start = perf_counter()
        response = await retriever.retrieve(alert, query=case.query, top_k=top_k)
        latency_ms = (perf_counter() - start) * 1000
        ranked = [evidence.source_id for evidence in response.evidence]
        recall, reciprocal_rank = retrieval_scores(case.relevant, ranked)
        results.append(
            {
                "case_id": case.id,
                "latency_ms": latency_ms,
                "relevant": sorted(case.relevant),
                "retrieved": ranked,
                "recall": recall,
                "reciprocal_rank": reciprocal_rank,
            }
        )
    return {
        "cases": len(results),
        "top_k": top_k,
        "recall_at_k": fmean(result["recall"] for result in results),
        "mrr_at_k": fmean(result["reciprocal_rank"] for result in results),
        "p95_latency_ms": sorted(row["latency_ms"] for row in results)[
            ceil(0.95 * len(results)) - 1
        ],
        "per_case": results,
    }


def _retrieval_context(identifier: str) -> Alert:
    # Standalone retrieval has no live alert. Keep that context explicit while
    # exercising the same interface the agent will call.
    return Alert(
        id=identifier,
        observed_at=datetime(2026, 1, 1, tzinfo=UTC),
        source="vector-rag-cli",
        title="Document retrieval",
        severity="medium",
        asset="none",
    )


def main() -> None:
    """Prepare, index, query or evaluate the approved corpus."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "index", "query", "evaluate"))
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED)
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--query")
    parser.add_argument(
        "--url", default=os.environ.get("CHROMA_URL", "http://127.0.0.1:8001")
    )
    parser.add_argument("--cache-dir", type=Path, default=Path(".local/models/vector"))
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument(
        "--strategy", choices=("dense", "bm25", "rrf", "rerank"), default="dense"
    )
    parser.add_argument(
        "--lexical-dir", type=Path, default=Path(".local/indexes/vector")
    )
    parser.add_argument("--candidates", type=int, default=25)
    args = parser.parse_args()
    if args.candidates < 1 or (
        args.strategy in {"rrf", "rerank"} and args.candidates < args.top_k
    ):
        parser.error(
            "Use a positive --candidates budget at least as large as fused --top-k."
        )
    if args.top_k < 1 or args.threads < 1:
        parser.error("--top-k and --threads must be positive.")

    manifest = load_manifest(args.manifest)
    if args.action == "prepare":
        print(json.dumps(prepare_sources(manifest, args.raw, args.processed), indent=2))
        return
    if args.action == "query" and not args.query:
        parser.error("query requires --query.")
    if args.action == "evaluate" and args.cases is None:
        parser.error("evaluate requires a reviewed --cases JSON file.")

    corpus = load_prepared_corpus(manifest, args.processed)
    if args.action == "evaluate":
        cases = TypeAdapter(list[RetrievalCase]).validate_json(args.cases.read_bytes())
        document_ids = {doc.id for doc in corpus.documents}
        if not cases or len({case.id for case in cases}) != len(cases):
            parser.error("Provide a non-empty evaluation set with unique case IDs.")
        if any(case.relevant - document_ids for case in cases):
            parser.error("An evaluation case references an unknown corpus document.")

    name = index_name(corpus, BgeEmbedder.identity)
    lexical = LexicalIndex(args.lexical_dir, corpus, BgeEmbedder.identity)
    index = ChromaVectorIndex(args.url)
    embedder = (
        None if args.strategy == "bm25" else BgeEmbedder(args.cache_dir, args.threads)
    )
    report = {
        "collection": name,
        "strategy": args.strategy,
        "corpus_version": corpus.version,
        "embedding": embedder.identity if embedder else None,
        "threads": args.threads,
    }
    if args.strategy in {"rrf", "rerank"}:
        report.update(candidates=args.candidates, rrf_constant=RRF_CONSTANT)
    if args.strategy == "rerank":
        report["reranker"] = f"{RERANK_MODEL}@{RERANK_REVISION}"
    if args.action == "index":
        if embedder:
            index.build(corpus, embedder)
        if args.strategy != "dense":
            lexical.build()
    else:
        dense = (
            VectorRetriever(index.open(corpus, embedder.identity), embedder)
            if embedder
            else None
        )
        reranker = (
            PassageReranker(args.cache_dir, args.threads)
            if args.strategy == "rerank"
            else None
        )
        retriever = (
            dense
            if args.strategy == "dense"
            else DocumentRetriever(lexical, dense, args.candidates, reranker)
        )
        if args.action == "query":
            response = asyncio.run(
                retriever.retrieve(
                    _retrieval_context("query"), query=args.query, top_k=args.top_k
                )
            )
            report["result"] = response.model_dump(mode="json")
        else:
            report.update(asyncio.run(evaluate(retriever, cases, args.top_k)))
    report["documents"] = len(corpus.documents)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
