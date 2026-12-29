"""Fuse dense and lexical ranks and optionally re-score the candidate passages."""

import asyncio
from collections import Counter
from math import isfinite
from pathlib import Path

from app.contracts import Alert, Evidence, RetrievalResult
from app.rag.vector.lexical import LexicalIndex
from app.rag.vector.retriever import VectorRetriever, validate_query

RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"
RERANK_REVISION = "a09144355adeed5f58c8ed011d209bf8ee5a1fec"
RRF_CONSTANT = 60


def fuse(*rankings: list[Evidence]) -> list[Evidence]:
    """Sum reciprocal ranks by stable passage ID, resolving ties deterministically."""
    scores: Counter[str] = Counter()
    evidence = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item.source_id] += 1 / (RRF_CONSTANT + rank)
            evidence[item.source_id] = item
    return [
        evidence[key].model_copy(update={"score": scores[key]})
        for key in sorted(scores, key=lambda key: (-scores[key], key))
    ]


class PassageReranker:
    """Score query/passage pairs with the pinned CPU cross-encoder."""

    def __init__(self, cache_dir: Path, threads: int) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        from huggingface_hub import snapshot_download

        path = snapshot_download(
            RERANK_MODEL,
            revision=RERANK_REVISION,
            allow_patterns=["*.json", "vocab.txt", "onnx/model.onnx"],
            cache_dir=cache_dir,
            max_workers=1,
            token=False,
        )
        self.model = TextCrossEncoder(
            model_name=RERANK_MODEL,
            specific_model_path=path,
            local_files_only=True,
            threads=threads,
        )

    def rank(self, query: str, candidates: list[Evidence]) -> list[Evidence]:
        """Rank by model score, retaining original citations and fusion order on ties."""
        if not candidates:
            return []
        passages = [item.content.rsplit("\nSource: ", 1)[0] for item in candidates]
        scored = []
        for item, score in zip(
            candidates, self.model.rerank(query, passages), strict=True
        ):
            if not isfinite(score):
                raise ValueError("Non-finite cross-encoder score.")
            scored.append(item.model_copy(update={"score": float(score)}))
        return sorted(scored, key=lambda item: item.score, reverse=True)


class DocumentRetriever:
    """Search BM25 alone or concurrently with a dense retriever, using shared contracts."""

    def __init__(
        self,
        lexical: LexicalIndex,
        dense: VectorRetriever | None = None,
        candidates: int = 25,
        reranker: PassageReranker | None = None,
    ) -> None:
        if candidates < 1 or (reranker is not None and dense is None):
            raise ValueError(
                "Reranking requires fused candidates and a positive candidate limit."
            )
        self.lexical = lexical
        self.dense = dense
        self.candidates = candidates
        self.reranker = reranker

    async def retrieve(
        self, alert: Alert, *, query: str, top_k: int
    ) -> RetrievalResult:
        """Return the best cited passages after the configured ranking stages."""
        query = validate_query(query, top_k)
        if self.dense is None:
            hits = await asyncio.to_thread(self.lexical.search, query, top_k)
        else:
            if top_k > self.candidates:
                raise ValueError(
                    "top_k exceeds the configured fusion candidate budget."
                )
            dense, lexical = await asyncio.gather(
                self.dense.retrieve(alert, query=query, top_k=self.candidates),
                asyncio.to_thread(self.lexical.search, query, self.candidates),
            )
            hits = fuse(dense.evidence, lexical)[: self.candidates]
            if self.reranker:
                hits = await asyncio.to_thread(self.reranker.rank, query, hits)
        return RetrievalResult(mode="vector", evidence=hits[:top_k])
