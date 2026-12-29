"""Validate corpus construction and the shared retrieval contract without a GPU."""

import asyncio
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.contracts import Alert
from app.rag.vector import ChromaVectorIndex, VectorRetriever
from app.rag.vector.corpus import (
    CHUNK_WORDS,
    OVERLAP_WORDS,
    VectorCorpus,
    index_name,
    make_chunks,
)
from app.rag.vector.lexical import LexicalIndex
from scripts.vector_rag import RetrievalCase, retrieval_scores
from scripts.vector_mitre import mitre_documents
from scripts.vector_sources import (
    ApprovedManifest,
    load_prepared_corpus,
    prepare_sources,
)

COLLECTION_ID = "886c2333-8ede-4af5-a8fa-faecb7bd9fd2"


class StubEmbedder:
    """Return fixed vectors while recording the input presented to the embedder."""

    identity = "fixture-embedder"

    def __init__(self) -> None:
        self.indexed = []
        self.queries = []

    def passages(self, texts):
        self.indexed.extend(texts)
        return [[1.0, 0.0] for _ in texts]

    def query(self, text):
        self.queries.append(text)
        return [1.0, 0.0]


@pytest.fixture
def alert():
    return Alert(
        id="test-vector",
        observed_at=datetime(2026, 1, 1, tzinfo=UTC),
        source="fixture",
        title="Synthetic alert",
        severity="medium",
        asset="fixture-asset",
    )


@pytest.fixture
def corpus():
    return VectorCorpus.model_validate(
        {
            "version": "fixture-v1",
            "documents": [
                {
                    "id": "fixture",
                    "title": "Fixture",
                    "source_url": "https://example.org/report.pdf",
                    "source_version": "v1",
                    "page": 12,
                    "text": "Defensive evidence fixture.",
                },
                {
                    "id": "another",
                    "title": "Another fixture",
                    "source_url": "https://example.org/",
                    "text": "Additional evidence.",
                },
            ],
        }
    )


def test_chunk_windows_keep_overlap_and_sources(corpus):
    document = corpus.documents[0]
    document.text = " ".join(f"word-{i}" for i in range(CHUNK_WORDS + 1))
    first, second, *_ = make_chunks(corpus)
    assert first.text.split()[-OVERLAP_WORDS:] == second.text.split()[:OVERLAP_WORDS]
    assert len(second.text.split()) == OVERLAP_WORDS + 1
    assert first.document_id == second.document_id == document.id
    assert first.url == second.url == str(document.source_url)
    assert first.page == second.page == 12
    assert first.id != second.id


def test_collection_name_changes_with_content_or_embedder(corpus):
    name = index_name(corpus, "embedder")
    assert name == index_name(corpus, "embedder")
    assert name != index_name(corpus, "another-embedder")
    corpus.documents[0].text += " Additional evidence."
    assert name != index_name(corpus, "embedder")


def test_duplicate_documents_and_empty_annotations_are_rejected(corpus):
    corpus = corpus.model_dump()
    corpus["documents"].append(corpus["documents"][0])
    with pytest.raises(ValidationError, match="IDs must be unique"):
        VectorCorpus.model_validate(corpus)
    with pytest.raises(ValidationError, match="relevant"):
        RetrievalCase(id="fixture", query="Question?", relevant=set())


def test_build_resumes_partial_index_then_reuses_completed_collection(
    monkeypatch, corpus
):
    embedder = StubEmbedder()
    index = ChromaVectorIndex("http://localhost:8001")
    records = {"vector:fixture:000000"}

    def request(path, payload=None):
        if path == "":
            assert payload["configuration"]["hnsw"]["space"] == "cosine"
            return {
                "id": COLLECTION_ID,
                "name": payload["name"],
                "metadata": payload["metadata"],
            }
        if path.endswith("/count"):
            return len(records)
        assert path.endswith("/upsert")
        assert len(payload["ids"]) == len(payload["embeddings"])
        assert all(
            meta["source_url"].startswith("https://") for meta in payload["metadatas"]
        )
        records.update(payload["ids"])

    monkeypatch.setattr(index, "_request", request)
    name = index.build(corpus, embedder)
    assert records == {chunk.id for chunk in make_chunks(corpus)}
    assert len(embedder.indexed) == len(records)
    assert index.build(corpus, embedder) == name
    assert len(embedder.indexed) == len(records)


def test_open_and_retrieve_preserve_provenance_and_limit(monkeypatch, alert, corpus):
    index = ChromaVectorIndex("http://localhost:8001")
    embedder = StubEmbedder()
    corpus.documents.pop()
    chunk = make_chunks(corpus)[0]
    name = index_name(corpus, embedder.identity)
    hit = {
        "title": chunk.title,
        "source_url": chunk.url,
        "page": chunk.page,
        "source_version": chunk.source_version,
    }
    content = [chunk.text]

    def request(path, payload=None):
        if path.startswith("/soc-vector-"):
            return {
                "id": COLLECTION_ID,
                "name": name,
                "metadata": {"embedding": embedder.identity, "chunks": 1},
            }
        if path.endswith("/count"):
            return 1
        assert path.endswith("/query")
        assert payload["n_results"] == 1
        return {
            "ids": [["vector:fixture:000000"]],
            "documents": [content],
            "metadatas": [[hit]],
            "distances": [[0.25]],
        }

    monkeypatch.setattr(index, "_request", request)
    with pytest.raises(ValueError, match="incomplete or incompatible"):
        index.open(corpus, "different-embedder")
    retriever = VectorRetriever(index.open(corpus, embedder.identity), embedder)
    result = asyncio.run(
        retriever.retrieve(alert, query="  suspicious sign-in  ", top_k=5)
    )
    assert result.mode == "vector"
    assert result.evidence[0].source_id == "vector:fixture:000000"
    assert result.evidence[0].score == 0.75
    assert (
        "Source: https://example.org/report.pdf#page=12 (PDF page 12)"
        in result.evidence[0].content
    )
    assert embedder.queries == ["suspicious sign-in"]
    with pytest.raises(ValueError, match="top_k"):
        asyncio.run(retriever.retrieve(alert, query="sign-in", top_k=0))
    with pytest.raises(ValueError, match="Query"):
        asyncio.run(retriever.retrieve(alert, query=" ", top_k=5))
    content[0] = "Altered passage"
    with pytest.raises(ValueError, match="differs from the approved corpus"):
        asyncio.run(retriever.retrieve(alert, query="sign-in", top_k=1))
    content[0] = chunk.text
    hit["source_url"] = "https://example.org/changed.pdf"
    with pytest.raises(ValueError, match="differs from the approved corpus"):
        asyncio.run(retriever.retrieve(alert, query="sign-in", top_k=1))


def test_eval_counts_unique_documents_and_actual_chunk_rank():
    expected = {"incident-evidence", "phishing-email"}
    ranked = [
        "vector:other:000000",
        "vector:incident-evidence:000000",
        "vector:incident-evidence:000150",
    ]
    assert retrieval_scores(expected, ranked) == (0.5, 0.5)
    assert retrieval_scores(expected, []) == (0.0, 0.0)


def test_source_integrity_for_raw_and_prepared_artifacts(tmp_path, corpus, monkeypatch):
    original = b"original source bytes"
    prepared = (corpus.model_dump_json() + "\n").encode()
    manifest = ApprovedManifest.model_validate(
        {
            "version": corpus.version,
            "sources": [
                {
                    "id": "fixture",
                    "filename": "fixture.pdf",
                    "format": "pdf",
                    "title": "Fixture",
                    "version": "v1",
                    "url": "https://example.org/report.pdf",
                    "sha256": hashlib.sha256(original).hexdigest(),
                    "prepared_sha256": hashlib.sha256(prepared).hexdigest(),
                }
            ],
        }
    )
    raw_path = tmp_path / "fixture.pdf"
    output = tmp_path / "processed"
    monkeypatch.setattr(
        "scripts.vector_sources.pdf_documents", lambda *args, **kwargs: corpus.documents
    )
    raw_path.write_bytes(original)
    assert prepare_sources(manifest, tmp_path, output)["fixture"]["documents"] == 2
    assert load_prepared_corpus(manifest, output) == corpus
    raw_path.write_bytes(b"tampered raw file")
    with pytest.raises(ValueError, match="Source SHA-256 mismatch"):
        prepare_sources(manifest, tmp_path, output)
    assert load_prepared_corpus(manifest, output) == corpus
    (output / "fixture.json").write_bytes(b"tampered prepared file")
    with pytest.raises(ValueError, match="Prepared source integrity"):
        load_prepared_corpus(manifest, output)


def test_mitre_import_keeps_active_technique_and_defensive_links():
    technique = {
        "id": "technique",
        "type": "attack-pattern",
        "name": "Test technique",
        "external_references": [
            {
                "source_name": "mitre-attack",
                "external_id": "T1000.001",
                "url": "https://example.org/technique",
            }
        ],
    }
    mitigation = {
        "id": "mitigation",
        "type": "course-of-action",
        "name": "Mitigation title",
        "description": "Mitigation description.",
    }
    bundle = {
        "type": "bundle",
        "objects": [
            {
                "id": "release",
                "type": "x-mitre-collection",
                "name": "Enterprise ATT&CK",
                "x_mitre_version": "20.1",
            },
            technique,
            {**technique, "id": "retired", "revoked": True},
            mitigation,
            {
                "id": "link",
                "type": "relationship",
                "relationship_type": "mitigates",
                "source_ref": "mitigation",
                "target_ref": "technique",
            },
            {
                "id": "unrelated",
                "type": "relationship",
                "relationship_type": "uses",
                "source_ref": "mitigation",
                "target_ref": "technique",
            },
        ],
    }
    payload = json.dumps(bundle).encode()
    (document,) = mitre_documents(payload, "ATT&CK 20.1")
    assert document.id == "mitre-t1000-001"
    assert document.text.count("Mitigation description.") == 1
    with pytest.raises(ValueError, match="differs from the approved release"):
        mitre_documents(payload, "ATT&CK 20.2")


def test_lexical_index_matches_literal_identifiers_and_preserves_citations(
    tmp_path, corpus
):
    corpus.documents[0].text = "Reference T1078.001. Review policy."
    corpus.documents[1].text = "Reference T1078.002."
    index = LexicalIndex(tmp_path, corpus, "fixture")
    with pytest.raises(FileNotFoundError):
        index.search("policy", 2)
    index.build()
    index.build()
    for query in ('"T1078.001"*', "policy"):
        matches = index.search(query, 5)
        assert [m.source_id for m in matches] == ["vector:fixture:000000"]
        assert "#page=12" in matches[0].content
    assert index.search("***", 5) == []
    assert index.search("T1078.003", 5) == []


@pytest.mark.parametrize("column", ["body", "url"])
def test_lexical_rejects_changed_passage_at_same_id_and_count(tmp_path, corpus, column):
    index = LexicalIndex(tmp_path, corpus, "fixture")
    index.build()
    with closing(sqlite3.connect(index.path)) as connection, connection:
        connection.execute(
            f"UPDATE passages SET {column} = ? WHERE id = ?",
            ("altered", "vector:fixture:000000"),
        )
    with pytest.raises(ValueError, match="differs from the approved corpus"):
        index.search("defensive", 2)


def test_fused_retrieval_deduplicates_and_respects_rerank_budget(
    tmp_path, corpus, alert
):
    from app.contracts import RetrievalResult
    from app.rag.vector.ranking import DocumentRetriever

    index = LexicalIndex(tmp_path, corpus, "fixture")
    index.build()
    matches = index.search("evidence", 2)

    class Dense:
        async def retrieve(self, alert, *, query, top_k):
            return RetrievalResult(mode="vector", evidence=[matches[-1]])

    class ReverseRanking:
        def rank(self, query, candidates):
            assert [c.source_id for c in candidates] == [
                matches[-1].source_id,
                matches[0].source_id,
            ]
            return candidates[::-1]

    retriever = DocumentRetriever(index, Dense(), 2, ReverseRanking())
    response = asyncio.run(retriever.retrieve(alert, query="evidence", top_k=1))
    assert [e.source_id for e in response.evidence] == [matches[0].source_id]
    with pytest.raises(ValueError, match="budget"):
        asyncio.run(retriever.retrieve(alert, query="evidence", top_k=3))
