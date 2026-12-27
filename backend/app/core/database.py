import os
from contextlib import contextmanager
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pymongo import MongoClient

from app.core.ulid import new_ulid

SCHEMA = Path(__file__).with_name("schema.sql")


@contextmanager
def open_databases():
    postgres_url = os.getenv("DATABASE_URL")
    mongodb_uri = os.getenv("MONGODB_URI")
    if not postgres_url or not mongodb_uri:
        raise RuntimeError("Configure DATABASE_URL and MONGODB_URI before starting Website Assistant.")

    with ConnectionPool(
        postgres_url, min_size=1, max_size=8, timeout=10, open=False,
        kwargs={"row_factory": dict_row, "connect_timeout": 5},
    ) as postgres, MongoClient(mongodb_uri, serverSelectionTimeoutMS=5000) as mongo:
        with postgres.connection() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(81023001)")
            connection.execute(SCHEMA.read_text())
            existing = connection.execute("SELECT id FROM indexed_sites WHERE ulid IS NULL").fetchall()
            if existing:
                connection.cursor().executemany(
                    "UPDATE indexed_sites SET ulid = %s WHERE id = %s",
                    [(new_ulid(), row["id"]) for row in existing],
                )
            connection.execute("ALTER TABLE indexed_sites ALTER COLUMN ulid SET NOT NULL")
        topology = mongo.admin.command("hello")
        if not (topology.get("setName") or topology.get("msg") == "isdbgrid"):
            raise RuntimeError("MongoDB must be a replica set or sharded cluster for chat transactions.")
        yield postgres, mongo, mongo[os.getenv("MONGODB_DATABASE", "website_assistant")]
