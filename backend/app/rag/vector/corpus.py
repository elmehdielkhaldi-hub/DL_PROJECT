"""Validate the versioned defensive corpus and build stable document chunks."""

import hashlib
import json
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

CHUNK_WORDS = 180
OVERLAP_WORDS = 30
INDEX_FORMAT = 2


class VectorDocument(BaseModel):
    """A reviewed passage with its canonical public reference."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,63}$")
    title: str = Field(min_length=1, max_length=250)
    source_url: HttpUrl
    source_version: str | None = None
    page: int | None = Field(default=None, ge=1)
    text: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_https_source(self) -> "VectorDocument":
        """Keep only HTTPS references without embedded credentials."""
        if self.source_url.scheme != "https" or self.source_url.username is not None:
            raise ValueError("Document sources must be HTTPS URLs without credentials.")
        return self


class VectorCorpus(BaseModel):
    """A reviewed source collection whose version is supplied by the project."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,23}$")
    documents: list[VectorDocument] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_documents(self) -> "VectorCorpus":
        """Reject duplicate document IDs that could overwrite evidence."""
        if len({doc.id for doc in self.documents}) != len(self.documents):
            raise ValueError("Vector corpus document IDs must be unique.")
        return self


@dataclass(frozen=True)
class VectorChunk:
    """Indexable text and its original document provenance."""

    id: str
    document_id: str
    title: str
    url: str
    text: str
    source_version: str | None
    page: int | None


def make_chunks(corpus: VectorCorpus) -> list[VectorChunk]:
    """Split normalized prose into deterministic overlapping word windows."""
    chunks = []
    for document in corpus.documents:
        words = document.text.split()
        for start in range(0, len(words), CHUNK_WORDS - OVERLAP_WORDS):
            end = start + CHUNK_WORDS
            chunks.append(
                VectorChunk(
                    id=f"vector:{document.id}:{start:06d}",
                    document_id=document.id,
                    title=document.title,
                    url=str(document.source_url),
                    text=" ".join(words[start:end]),
                    source_version=document.source_version,
                    page=document.page,
                )
            )
            if end >= len(words):
                break
    return chunks


def index_name(corpus: VectorCorpus, embedding_identity: str) -> str:
    """Bind the collection to corpus content, chunking and embedding settings."""
    specification = {
        "format": INDEX_FORMAT,
        "chunk_words": CHUNK_WORDS,
        "overlap_words": OVERLAP_WORDS,
        "embedder": embedding_identity,
        "corpus": corpus.model_dump(mode="json"),
    }
    serialized = json.dumps(specification, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(serialized.encode()).hexdigest()[:24]
    return f"soc-vector-{corpus.version}-{digest}"
