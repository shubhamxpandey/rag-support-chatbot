"""Import the SQLite pilot into an empty PostgreSQL/MongoDB deployment."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from psycopg import sql
from psycopg.types.json import Jsonb

from app.core.database import open_databases
from app.core.ulid import new_ulid
from app.sites.chat_store import ChatStore


def read_snapshot(path):
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as source:
        source.row_factory = sqlite3.Row
        source.execute("BEGIN")
        tables = {row["name"] for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

        def rows(table):
            return [dict(row) for row in source.execute(f"SELECT * FROM {table} ORDER BY 1")] if table in tables else []

        return {
            "sites": rows("indexed_sites"), "settings": rows("site_widget_settings"),
            "chunks": rows("site_chunks"), "faqs": rows("site_faqs"),
            "conversations": rows("site_conversations"), "turns": rows("site_turns"),
        }


def import_chat(chats, snapshot, source_id):
    def write(session):
        marker = chats.counters.find_one({"_id": "sqlite_import"}, session=session)
        if marker:
            if marker["source_id"] != source_id:
                raise RuntimeError("MongoDB already contains a different import.")
            return
        if chats.conversation_collection.find_one({}, session=session) or chats.turn_collection.find_one({}, session=session):
            raise RuntimeError("The destination MongoDB chat database must be empty.")

        summaries = {}
        turns = []
        for row in snapshot["turns"]:
            turn = {
                "_id": row["id"], "conversation_id": row["conversation_id"],
                "client_id": row["client_id"], "question": row["question"], "reply": row["reply"],
                "sources": json.loads(row["sources"] or "[]"), "outcome": row["outcome"],
                "started_at": row["started_at"], "created_at": row["created_at"],
            }
            summary = {"id": row["id"], "question": row["question"], "created_at": row["created_at"], "outcome": row["outcome"]}
            entry = summaries.setdefault(row["conversation_id"], {})
            entry["latest"] = summary
            if row["outcome"] == "unanswered":
                entry["unanswered"] = summary
            turns.append(turn)
        conversations = [
            {"_id": row["id"], "site_id": row["site_id"], "visitor_digest": row["visitor_digest"], **summaries.get(row["id"], {})}
            for row in snapshot["conversations"]
        ]
        if conversations:
            chats.conversation_collection.insert_many(conversations, session=session)
        if turns:
            chats.turn_collection.insert_many(turns, session=session)
        for collection, documents in (("conversations", conversations), ("turns", turns)):
            chats.counters.update_one(
                {"_id": collection}, {"$max": {"value": max((doc["_id"] for doc in documents), default=0)}},
                upsert=True, session=session,
            )
        chats.counters.insert_one({"_id": "sqlite_import", "source_id": source_id}, session=session)

    with chats.client.start_session() as session:
        session.with_transaction(write)


def insert_rows(connection, table, columns, records):
    if not records:
        return
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns)),
        sql.SQL(", ").join(
            sql.SQL("%s::public.vector") if column == "embedding" else sql.Placeholder() for column in columns
        ),
    )
    connection.cursor().executemany(query, records)


def migrate(path):
    snapshot = read_snapshot(path)
    if not snapshot["sites"]:
        raise RuntimeError("The source has no website records to import.")
    source_id = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    with open_databases() as (postgres, mongo, mongo_db):
        chats = ChatStore(mongo, mongo_db)
        chats.initialize()
        with postgres.connection() as connection:
            connection.execute("LOCK TABLE indexed_sites IN EXCLUSIVE MODE")
            if connection.execute("SELECT 1 FROM indexed_sites LIMIT 1").fetchone():
                raise RuntimeError("The destination PostgreSQL website tables must be empty.")
            insert_rows(connection, "indexed_sites", (
                "id", "ulid", "name", "origin", "public_key", "legacy_owner_digest", "status", "error",
                "page_count", "indexed_at",
            ), [
                (row["id"], new_ulid(), row["name"], row["origin"], row["public_key"], row["owner_digest"],
                 "error" if row["status"] == "running" else row["status"],
                 "The previous crawl was interrupted. Start another crawl." if row["status"] == "running" else row["error"],
                 row["page_count"], row["indexed_at"])
                for row in snapshot["sites"]
            ])
            insert_rows(connection, "site_widget_settings", ("site_id", "settings"), [
                (row["site_id"], Jsonb(json.loads(row["settings"]))) for row in snapshot["settings"]
            ])
            insert_rows(connection, "site_chunks", ("id", "site_id", "url", "title", "excerpt", "embedding"), [
                (row["id"], row["site_id"], row["url"], row["title"], row["excerpt"], row["embedding"])
                for row in snapshot["chunks"]
            ])
            insert_rows(connection, "site_faqs", ("id", "site_id", "question", "answer", "embedding"), [
                (row["id"], row["site_id"], row["question"], row["answer"], row["embedding"])
                for row in snapshot["faqs"]
            ])
            for table in ("indexed_sites", "site_chunks", "site_faqs"):
                connection.execute(sql.SQL("""
                    SELECT setval(pg_get_serial_sequence(%s, 'id'), COALESCE(max(id), 1), max(id) IS NOT NULL)
                    FROM {}
                """).format(sql.Identifier(table)), (table,))
            import_chat(chats, snapshot, source_id)
    return {name: len(rows) for name, rows in snapshot.items()}


if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the old support.sqlite3 file")
    print(json.dumps(migrate(parser.parse_args().source)))
