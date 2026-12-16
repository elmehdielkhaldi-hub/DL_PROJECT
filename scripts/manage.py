"""Commandes reproductibles pour préparer les artefacts et les bases de démo."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
FIXTURE = ROOT / "datasets" / "demo" / "alerts.json"


def seed_demo():
    from app.contracts import Alert
    from app.db import connect

    alerts = [
        Alert.model_validate(item)
        for item in json.loads(FIXTURE.read_text(encoding="utf-8"))
    ]
    with connect() as conn, conn.cursor() as cursor:
        # Sérialise la création initiale si deux commandes seed sont lancées ensemble.
        cursor.execute("SELECT pg_advisory_xact_lock(430101)")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS demo_alerts (
                id text PRIMARY KEY,
                observed_at timestamptz NOT NULL,
                source text NOT NULL,
                title text NOT NULL,
                severity text NOT NULL,
                asset text NOT NULL
            )
            """
        )
        cursor.executemany(
            """
            INSERT INTO demo_alerts (id, observed_at, source, title, severity, asset)
            VALUES (%(id)s, %(observed_at)s, %(source)s, %(title)s, %(severity)s, %(asset)s)
            ON CONFLICT (id) DO UPDATE SET
                observed_at = EXCLUDED.observed_at, source = EXCLUDED.source,
                title = EXCLUDED.title, severity = EXCLUDED.severity, asset = EXCLUDED.asset
            """,
            [alert.model_dump() for alert in alerts],
        )
    print(f"{len(alerts)} alertes de démonstration chargées dans PostgreSQL.")


def chroma_request(path, payload=None):
    base = os.environ["CHROMA_URL"].rstrip("/") + "/api/v2"
    content = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        base + path, data=content, headers={"Content-Type": "application/json"}
    )
    with urlopen(request, timeout=5) as response:
        body = response.read()
    return json.loads(body) if body else None


def init_vector_db():
    deadline = time.monotonic() + 75
    while True:
        try:
            chroma_request("/heartbeat")
            break
        except (URLError, TimeoutError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(2)

    collections = "/tenants/default_tenant/databases/default_database/collections"
    result = chroma_request(collections, {"name": "demo_smoke", "get_or_create": True})
    # Ce vecteur fixe vérifie le stockage. Le Vector RAG utilisera ses propres embeddings.
    chroma_request(
        f"{collections}/{result['id']}/upsert",
        {
            "ids": ["demo-note"],
            "documents": ["Vérifier les journaux du poste de test."],
            "embeddings": [[1.0, 0.0]],
        },
    )
    print("Collection ChromaDB demo_smoke initialisée.")


def init_graph_db():
    from neo4j import GraphDatabase

    auth = (os.environ.get("NEO4J_USERNAME", "neo4j"), os.environ["NEO4J_PASSWORD"])
    with GraphDatabase.driver(os.environ["NEO4J_URI"], auth=auth) as driver:
        driver.execute_query(
            "CREATE CONSTRAINT demo_alert_id IF NOT EXISTS "
            "FOR (a:DemoAlert) REQUIRE a.id IS UNIQUE",
            database_="neo4j",
        )
        driver.execute_query(
            "CREATE CONSTRAINT demo_asset_name IF NOT EXISTS "
            "FOR (h:DemoAsset) REQUIRE h.name IS UNIQUE",
            database_="neo4j",
        )
        driver.execute_query(
            """
            UNWIND $alerts AS row
            MERGE (a:DemoAlert {id: row.id})
            SET a.title = row.title, a.severity = row.severity
            MERGE (h:DemoAsset {name: row.asset})
            MERGE (a)-[:OBSERVED_ON]->(h)
            """,
            alerts=json.loads(FIXTURE.read_text(encoding="utf-8")),
            database_="neo4j",
        )
    print("Nœuds et relations de démonstration chargés dans Neo4j.")


def download_data():
    destination = LOCAL / "data" / "guide.zip"
    url = os.environ.get("GUIDE_URL", "")
    checksum = os.environ.get("GUIDE_SHA256", "").lower()
    if destination.is_file() and not checksum:
        print(f"Archive GUIDE locale disponible à {destination.relative_to(ROOT)}.")
        return
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("Renseigner GUIDE_SHA256 pour vérifier l’archive GUIDE.")

    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    if destination.is_file() and digest(destination) == checksum:
        print("Archive GUIDE déjà présente et vérifiée.")
        return
    if urlparse(url).scheme != "https":
        raise ValueError(
            "Fournir GUIDE_URL en HTTPS ou placer l’archive Kaggle dans .local/data/guide.zip."
        )

    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        pending = Path(directory) / destination.name
        with urlopen(url, timeout=60) as response, pending.open("wb") as output:
            if urlparse(response.geturl()).scheme != "https":
                raise ValueError("La redirection finale doit utiliser HTTPS.")
            shutil.copyfileobj(response, output, length=1024 * 1024)
        if digest(pending) != checksum:
            raise ValueError(
                "Le SHA-256 de l’archive téléchargée ne correspond pas à GUIDE_SHA256."
            )
        pending.replace(destination)
    print("Archive GUIDE téléchargée et vérifiée.")


def download_model():
    from huggingface_hub import hf_hub_download

    repo = os.environ.get("HF_MODEL_REPO", "")
    revision = os.environ.get("HF_MODEL_REVISION", "").lower()
    filename = os.environ.get("HF_MODEL_FILENAME", "")
    if (
        not repo
        or not re.fullmatch(r"[0-9a-f]{40}", revision)
        or not filename.lower().endswith(".gguf")
    ):
        raise ValueError(
            "Renseigner HF_MODEL_REPO, un commit HF sur 40 caractères et HF_MODEL_FILENAME (.gguf)."
        )

    models = LOCAL / "models"
    # Le cache Hub gère les téléchargements concurrents. Le fichier servi est publié
    # par renommage atomique après une copie complète dans le même répertoire.
    source = Path(
        hf_hub_download(
            repo_id=repo,
            revision=revision,
            filename=filename,
            cache_dir=LOCAL / "hf-cache",
            token=os.environ.get("HF_TOKEN") or False,
        )
    )
    with source.open("rb") as stream:
        header = stream.read(4)
    if header != b"GGUF":
        raise ValueError("Le fichier récupéré ne possède pas d’en-tête GGUF.")
    destination = models / "model.gguf"
    if destination.is_file() and destination.samefile(source):
        print("Modèle GGUF déjà disponible.")
        return
    with tempfile.TemporaryDirectory(dir=models) as directory:
        pending = Path(directory) / "model.gguf"
        # Le cache et le modèle local résident sous le même volume.
        try:
            os.link(source.resolve(), pending)
        except OSError:
            shutil.copyfile(source, pending)
        pending.replace(destination)
    print(f"Modèle prêt pour llama.cpp ({repo}@{revision}).")


COMMANDS = {
    "seed-demo": seed_demo,
    "init-vector-db": init_vector_db,
    "init-graph-db": init_graph_db,
    "download-data": download_data,
    "download-model": download_model,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    command = parser.parse_args().command
    COMMANDS[command]()


if __name__ == "__main__":
    main()
