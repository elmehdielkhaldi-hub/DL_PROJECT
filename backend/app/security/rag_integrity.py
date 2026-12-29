"""RAG document integrity: allowed source and expected SHA-256.

Only documents listed in the manifest are read. The manifest must be versioned
in Git and reviewed like code.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

ALLOWED_SOURCES = frozenset(
    {"mitre_attack", "nvd", "cwe", "cisa_kev", "nist", "internal"}
)


class DocumentRejected(Exception):
    """The document must not enter the knowledge base."""


@dataclass(frozen=True)
class TrustedDocument:
    name: str
    source: str
    sha256: str
    content: bytes


def _read_inside(root: Path, name: str) -> bytes:
    """Read a file only if it stays inside the allowed folder."""
    base = root.resolve()
    path = (base / name).resolve()
    if not path.is_relative_to(base):
        raise DocumentRejected(f"Path outside the allowed folder: {name}")
    if not path.is_file():
        raise DocumentRejected(f"Missing file: {name}")
    return path.read_bytes()


def build_manifest(root: Path, sources: dict[str, str]) -> dict:
    """Build the manifest from reviewed documents: {relative path: source}."""
    documents = {}
    for name, source in sorted(sources.items()):
        if source not in ALLOWED_SOURCES:
            raise DocumentRejected(f"Source not allowed: {source}")
        digest = hashlib.sha256(_read_inside(root, name)).hexdigest()
        documents[name] = {"source": source, "sha256": digest}
    return {"documents": documents}


def load_manifest(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_document(root: Path, name: str, manifest: dict) -> TrustedDocument:
    """Return verified content. Index these bytes without reading the file again."""
    entry = manifest["documents"].get(name)
    if entry is None:
        raise DocumentRejected(f"Unknown document: {name}")
    if entry["source"] not in ALLOWED_SOURCES:
        raise DocumentRejected(f"Source not allowed: {entry['source']}")
    content = _read_inside(root, name)
    digest = hashlib.sha256(content).hexdigest()
    if digest != entry["sha256"]:
        raise DocumentRejected(f"Modified document: {name}")
    return TrustedDocument(name, entry["source"], digest, content)
