"""Connexion PostgreSQL commune à l’API et aux scripts du socle."""

import os

import psycopg


def connect():
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        dbname=os.environ.get("POSTGRES_DB", "cybersoc"),
        user=os.environ.get("POSTGRES_USER", "cybersoc"),
        password=os.environ.get("POSTGRES_PASSWORD", "cybersoc_dev"),
        connect_timeout=3,
    )
