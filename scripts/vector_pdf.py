"""Extract PDF page text with stable, verifiable provenance."""

from io import BytesIO

from app.rag.vector.corpus import VectorDocument


def pdf_documents(
    content: bytes, *, source_id: str, title: str, url: str, version: str
) -> list[VectorDocument]:
    """Return one document per readable physical page, keeping its one-based number."""
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(content))
    documents = []
    for number, page in enumerate(reader.pages, start=1):
        text = " ".join((page.extract_text() or "").split())
        if text:
            documents.append(
                VectorDocument(
                    id=f"{source_id}-p{number:03d}",
                    title=title,
                    source_url=url,
                    source_version=version,
                    page=number,
                    text=text,
                )
            )
    if not documents:
        raise ValueError(f"{source_id} has no extractable text.")
    return documents
