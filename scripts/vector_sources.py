"""Verify and prepare the approved source files for local vector indexing."""

import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.rag.vector.corpus import VectorCorpus
from scripts.vector_mitre import mitre_documents
from scripts.vector_pdf import pdf_documents

DEFAULT_MANIFEST = Path("datasets/rag/sources-v1.json")
DEFAULT_RAW = Path("datasets/raw/rag")
DEFAULT_PROCESSED = Path("datasets/processed/rag/soc-official-v1")


class ApprovedSource(BaseModel):
    """One publisher artifact pinned in the reviewed project manifest."""

    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,23}$")
    filename: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9. _-]*$")
    format: Literal["mitre-stix", "pdf"]
    title: str
    version: str
    url: HttpUrl
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prepared_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ApprovedManifest(BaseModel):
    """The source bundle version and independent publisher artifacts."""

    model_config = ConfigDict(extra="forbid")
    version: str
    sources: list[ApprovedSource] = Field(min_length=1)


def _checked_source(directory: Path, approved: ApprovedSource) -> bytes:
    """Read approved bytes without following a path outside the raw directory."""
    path = (directory / approved.filename).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError(
            f"Source resolves outside the raw directory: {approved.filename}"
        )
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != approved.sha256:
        raise ValueError(f"Source SHA-256 mismatch: {approved.filename}")
    return content


def _write_atomic(path: Path, content: bytes) -> None:
    """Replace a prepared source only after its new content is fully written."""
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load_manifest(path: Path) -> ApprovedManifest:
    """Validate the reviewed manifest and reject conflicting source IDs."""
    manifest = ApprovedManifest.model_validate_json(path.read_bytes())
    if len({item.id for item in manifest.sources}) != len(manifest.sources):
        raise ValueError("Approved source IDs must be unique.")
    return manifest


def prepare_sources(
    manifest: ApprovedManifest, raw: Path, processed: Path
) -> dict[str, dict[str, int | str]]:
    """Extract each approved source into its own file and report counts and hashes."""
    prepared = {}
    result = {}
    for source in manifest.sources:
        content = _checked_source(raw, source)
        if source.format == "mitre-stix":
            documents = mitre_documents(content, source.version)
        else:
            documents = pdf_documents(
                content,
                source_id=source.id,
                title=source.title,
                url=str(source.url),
                version=source.version,
            )
        corpus = VectorCorpus(version=manifest.version, documents=documents)
        payload = (corpus.model_dump_json() + "\n").encode()
        digest = hashlib.sha256(payload).hexdigest()
        if digest != source.prepared_sha256:
            raise ValueError(
                f"Prepared output differs from the approved revision: {source.id}"
            )
        prepared[source.id] = payload
        result[source.id] = {"documents": len(documents), "sha256": digest}

    # Check all raw and prepared inputs before changing any existing outputs.
    processed.mkdir(parents=True, exist_ok=True)
    for source_id, payload in prepared.items():
        _write_atomic(processed / f"{source_id}.json", payload)
    return result


def load_prepared_corpus(manifest: ApprovedManifest, processed: Path) -> VectorCorpus:
    """Load separate verified artifacts into the common logical corpus."""
    documents = []
    for source in manifest.sources:
        payload = (processed / f"{source.id}.json").read_bytes()
        if hashlib.sha256(payload).hexdigest() != source.prepared_sha256:
            raise ValueError(f"Prepared source integrity check failed: {source.id}")
        corpus = VectorCorpus.model_validate_json(payload)
        if corpus.version != manifest.version:
            raise ValueError(f"Unexpected prepared corpus version: {source.id}")
        documents.extend(corpus.documents)
    return VectorCorpus(version=manifest.version, documents=documents)
