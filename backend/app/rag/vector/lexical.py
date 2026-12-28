"""Build and search a local, transactional SQLite FTS5 passage index."""

import re
import sqlite3
from contextlib import closing
from pathlib import Path

from app.contracts import Evidence
from app.rag.vector.citations import cited_evidence
from app.rag.vector.corpus import VectorCorpus, make_chunks

# Treat punctuation inside ATT&CK and CVE identifiers as part of one FTS token.
TOKEN = re.compile(r"[^\W_]+(?:[.-][^\W_]+)*", re.UNICODE)


class LexicalIndex:
    """A sidecar named for the corpus fingerprint and lexical schema version."""

    def __init__(self, directory: Path, collection: str) -> None:
        self.path = directory / f"{collection}-fts-v2.sqlite3"

    def build(self, corpus: VectorCorpus) -> None:
        """Publish schema and rows in one transaction, including on concurrent retries."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='passages'"
            ).fetchone():
                return
            db.execute("""CREATE VIRTUAL TABLE passages USING fts5(
                terms_title, terms_body, title UNINDEXED, body UNINDEXED, id UNINDEXED, url UNINDEXED, version UNINDEXED, page UNINDEXED,
                tokenize="unicode61 tokenchars '.-'")""")
            db.executemany(
                "INSERT INTO passages VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    (
                        " ".join(TOKEN.findall(c.title)),
                        " ".join(TOKEN.findall(c.text)),
                        c.title,
                        c.text,
                        c.id,
                        c.url,
                        c.source_version,
                        c.page,
                    )
                    for c in make_chunks(corpus)
                ),
            )

    def search(self, query: str, limit: int) -> list[Evidence]:
        """Rank literal query terms, giving title matches extra weight."""
        if not self.path.is_file():
            raise FileNotFoundError(f"Build the BM25 index first: {self.path}")
        terms = dict.fromkeys(TOKEN.findall(query))
        if not terms:
            return []
        # Quoted terms prevent user input from becoming an FTS expression.
        expression = " OR ".join(f'"{term}"' for term in terms)
        with closing(
            sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            rows = db.execute(
                """SELECT id, title, body, url, version, page, -bm25(passages, 3, 1)
                                 FROM passages WHERE passages MATCH ?
                                 ORDER BY bm25(passages, 3, 1), id LIMIT ?""",
                (expression, limit),
            )
            return [cited_evidence(*row) for row in rows]
