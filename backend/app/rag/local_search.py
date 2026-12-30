"""Select the SOC retrieval strategy without loading BGE for graph-only runs."""

import asyncio
import os
from functools import lru_cache
from pathlib import Path

from app.contracts import Alert, RetrievalMode, RetrievalResult
from app.rag.graph import GraphRetriever
from app.rag.hybrid import HybridRetriever
from app.rag.no_rag import NoRagRetriever
from app.rag.vector import ChromaVectorIndex, VectorRetriever
from app.rag.vector.embeddings import BgeEmbedder
from app.rag.vector.lexical import LexicalIndex
from app.rag.vector.ranking import DocumentRetriever
from app.rag.vector.retriever import MAX_QUERY_CHARS
from app.threat_intel import find_indicators

ROOT = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def _embedding():
    return BgeEmbedder(ROOT / ".local/models/vector", local_only=True)


def open_documents():
    from scripts.vector_sources import (
        DEFAULT_MANIFEST,
        DEFAULT_PROCESSED,
        load_manifest,
        load_prepared_corpus,
    )

    corpus = load_prepared_corpus(
        load_manifest(ROOT / DEFAULT_MANIFEST), ROOT / DEFAULT_PROCESSED
    )
    model = _embedding()
    chroma = ChromaVectorIndex(os.getenv("CHROMA_URL", "http://127.0.0.1:8001"))
    collection = chroma.open(corpus, model.identity)
    retriever = DocumentRetriever(
        LexicalIndex(ROOT / ".local/indexes/vector", corpus, model.identity),
        VectorRetriever(collection, model),
        25,
    )
    urls = {
        doc.id: str(doc.source_url) + (f"#page={doc.page}" if doc.page else "")
        for doc in corpus.documents
    }
    titles = {
        doc.title.split()[0]: doc.title
        for doc in corpus.documents
        if doc.id.startswith("mitre-")
    }
    return retriever, urls, titles


class LocalSearch:
    """Open optional resources inside the recoverable LangGraph RAG step."""

    def __init__(self, mode: RetrievalMode, driver):
        self.mode = mode
        self.driver = driver
        self.urls: dict[str, str] = {}
        self.document_query: str | None = None

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        urls = {}
        if self.mode == "no_rag":
            engine = NoRagRetriever()
        elif self.mode == "graph":
            engine = GraphRetriever(self.driver)
        elif self.mode in ("hybrid", "vector"):
            documents, urls, titles = await asyncio.to_thread(open_documents)
            # "GUIDE" is a placeholder, not a useful documentary search term.
            keys = dict.fromkeys(find_indicators(query))
            query = " ".join(titles.get(key, key) for key in keys)[:MAX_QUERY_CHARS]
            self.document_query = query or "incident response investigation"
            query = self.document_query
            engine = (
                HybridRetriever(documents, GraphRetriever(self.driver))
                if self.mode == "hybrid"
                else documents
            )
        else:
            raise ValueError("Unknown retrieval mode")
        result = await engine.retrieve(alert, query=query, top_k=top_k)
        if result.mode != self.mode:
            raise ValueError("Unexpected retrieval mode")
        self.urls = {
            item.source_id: urls[item.source_id.split(":")[1]]
            for item in result.evidence
            if item.kind == "vector"
        }
        return result
