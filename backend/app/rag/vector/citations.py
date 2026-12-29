"""Render the same traceable evidence regardless of which index found it."""

from app.contracts import Evidence
from app.rag.vector.corpus import VectorChunk


def cited_evidence(
    reference: dict[str, VectorChunk],
    identifier: str,
    title: str,
    text: str,
    url: str,
    version: str | None,
    page: int | None,
    score: float,
) -> Evidence:
    """Reject an unknown or altered passage before rendering its citation."""
    chunk = reference.get(identifier)
    if chunk is None or (title, text, url, version, page) != (
        chunk.title,
        chunk.text,
        chunk.url,
        chunk.source_version,
        chunk.page,
    ):
        raise ValueError(
            "Index returned a passage that differs from the approved corpus."
        )
    source = f"{url}#page={page} (PDF page {page})" if page is not None else url
    if version:
        source = f"{source} [{version}]"
    return Evidence(
        source_id=identifier,
        kind="vector",
        score=score,
        content=f"{title}\n{text}\nSource: {source}",
    )
