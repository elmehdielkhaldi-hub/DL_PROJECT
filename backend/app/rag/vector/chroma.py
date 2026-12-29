"""Store and search versioned vector collections through ChromaDB REST."""

import json
from itertools import islice
from math import isfinite
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import UUID

from pydantic import BaseModel

from app.contracts import Evidence
from app.rag.vector.citations import cited_evidence
from app.rag.vector.corpus import VectorChunk, VectorCorpus, index_name, make_chunks
from app.rag.vector.embeddings import Embedder

BATCH_SIZE = 32
COLLECTIONS = "/api/v2/tenants/default_tenant/databases/default_database/collections"


class _Collection(BaseModel):
    id: UUID
    name: str
    metadata: dict[str, str | int]


class _Provenance(BaseModel):
    title: str
    source_url: str
    source_version: str | None = None
    page: int | None = None


class _Matches(BaseModel):
    ids: list[list[str]]
    documents: list[list[str]]
    metadatas: list[list[_Provenance]]
    distances: list[list[float]]


class ChromaVectorIndex:
    """Use Chroma's pinned v2 HTTP API without adding a second database client."""

    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self._base = url.rstrip("/") + COLLECTIONS
        self._timeout = timeout

    def _request(self, suffix: str, payload: dict | None = None) -> object:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            self._base + suffix, data=body, headers={"Content-Type": "application/json"}
        )
        with urlopen(request, timeout=self._timeout) as response:
            data = response.read()
        return json.loads(data) if data else None

    def _count(self, collection: _Collection) -> int:
        count = self._request(f"/{collection.id}/count")
        if type(count) is not int or count < 0:
            raise ValueError("Invalid Chroma collection count.")
        return count

    def build(self, corpus: VectorCorpus, embedder: Embedder) -> str:
        """Build a versioned collection in batches, safely resuming a partial build."""
        chunks = make_chunks(corpus)
        name = index_name(corpus, embedder.identity)
        metadata = {"embedding": embedder.identity, "chunks": len(chunks)}
        collection = _Collection.model_validate(
            self._request(
                "",
                {
                    "name": name,
                    "get_or_create": True,
                    "metadata": metadata,
                    "configuration": {"hnsw": {"space": "cosine"}},
                },
            )
        )
        if collection.name != name or collection.metadata != metadata:
            raise ValueError("Existing collection metadata differs from the corpus.")
        count = self._count(collection)
        if count > len(chunks):
            raise ValueError(f"Chroma collection {name} contains unexpected records.")
        if count == len(chunks):
            return name
        # Stable IDs and upsert make retries safe after a failed batch.
        remaining = iter(chunks)
        while batch := list(islice(remaining, BATCH_SIZE)):
            vectors = embedder.passages(
                [f"{item.title}\n{item.text}" for item in batch]
            )
            if len(vectors) != len(batch):
                raise ValueError("Embedding provider returned the wrong batch size.")
            self._request(
                f"/{collection.id}/upsert",
                {
                    "ids": [item.id for item in batch],
                    "documents": [item.text for item in batch],
                    "embeddings": vectors,
                    "metadatas": [
                        {
                            "document_id": item.document_id,
                            "title": item.title,
                            "source_url": item.url,
                            **(
                                {"source_version": item.source_version}
                                if item.source_version
                                else {}
                            ),
                            **({"page": item.page} if item.page is not None else {}),
                        }
                        for item in batch
                    ],
                },
            )
        if self._count(collection) != len(chunks):
            raise RuntimeError(f"Chroma collection {name} did not finish indexing.")
        return name

    def open(self, corpus: VectorCorpus, embedding_identity: str) -> "VectorCollection":
        """Resolve and validate the collection once before serving requests."""
        name = index_name(corpus, embedding_identity)
        reference = {chunk.id: chunk for chunk in make_chunks(corpus)}
        collection = _Collection.model_validate(
            self._request(f"/{quote(name, safe='')}")
        )
        count = collection.metadata.get("chunks")
        if (
            collection.name != name
            or collection.metadata.get("embedding") != embedding_identity
            or type(count) is not int
            or count != len(reference)
            or self._count(collection) != count
        ):
            raise ValueError(f"Chroma collection {name} is incomplete or incompatible.")
        return VectorCollection(self, collection.id, reference)


class VectorCollection:
    """A validated collection handle reused across requests."""

    def __init__(
        self,
        index: ChromaVectorIndex,
        identifier: UUID,
        reference: dict[str, VectorChunk],
    ) -> None:
        self._index = index
        self._id = identifier
        self._reference = reference

    def search(self, vector: list[float], top_k: int) -> list[Evidence]:
        """Convert Chroma's cosine distances to similarities and retain source URLs."""
        matches = _Matches.model_validate(
            self._index._request(
                f"/{self._id}/query",
                {
                    "query_embeddings": [vector],
                    "n_results": min(top_k, len(self._reference)),
                    "include": ["documents", "metadatas", "distances"],
                },
            )
        )
        (ids,) = matches.ids
        (documents,) = matches.documents
        (metadata,) = matches.metadatas
        (distances,) = matches.distances
        evidence = []
        for source_id, document, meta, distance in zip(
            ids, documents, metadata, distances, strict=True
        ):
            if not isfinite(distance):
                raise ValueError("Chroma returned a non-finite cosine distance.")
            evidence.append(
                cited_evidence(
                    self._reference,
                    source_id,
                    meta.title,
                    document,
                    meta.source_url,
                    meta.source_version,
                    meta.page,
                    max(-1.0, min(1.0, 1.0 - distance)),
                )
            )
        return evidence
