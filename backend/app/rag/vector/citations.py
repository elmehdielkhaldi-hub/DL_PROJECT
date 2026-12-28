"""Render the same traceable evidence regardless of which index found it."""

from app.contracts import Evidence


def cited_evidence(
    identifier: str,
    title: str,
    text: str,
    url: str,
    version: str | None,
    page: int | None,
    score: float,
) -> Evidence:
    """Keep the physical PDF page and edition attached throughout ranking."""
    source = f"{url}#page={page} (PDF page {page})" if page is not None else url
    if version:
        source = f"{source} [{version}]"
    return Evidence(
        source_id=identifier,
        kind="vector",
        score=score,
        content=f"{title}\n{text}\nSource: {source}",
    )
