import secrets
from datetime import datetime, timedelta, timezone
from time import time

from pymongo import DESCENDING, ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

REPLY_LEASE_SECONDS = 90
TURN_PAGE_SIZE = 50


class ChatStore:
    def __init__(self, client, database):
        self.client = client
        self.conversation_collection = database["conversations"]
        self.turn_collection = database["turns"]
        self.counters = database["counters"]
        self.visits = database["widget_visits"]

    def initialize(self):
        self.conversation_collection.create_index([("site_id", 1), ("visitor_digest", 1)], unique=True)
        self.turn_collection.create_index([("conversation_id", 1), ("client_id", 1)], unique=True)
        self.turn_collection.create_index([("conversation_id", 1), ("_id", -1)])
        self.conversation_collection.create_index([("site_id", 1), ("latest.id", -1)])
        self.conversation_collection.create_index([("site_id", 1), ("unanswered.id", -1)])
        self.visits.create_index("day")

    def record_visit(self, site_id, visitor_digest):
        day = datetime.now(timezone.utc).date().isoformat()
        visit_id = f"{day}:{site_id}:{visitor_digest}"
        try:
            self.visits.update_one({"_id": visit_id}, {"$setOnInsert": {"day": day}}, upsert=True)
        except DuplicateKeyError:
            # Two simultaneous opens can race on the same browser's first visit.
            pass

    def platform_stats(self, days):
        today = datetime.now(timezone.utc).date()
        start = today - timedelta(days=days - 1)
        counts = {
            row["_id"]: row["visitors"]
            for row in self.visits.aggregate([
                {"$match": {"day": {"$gte": start.isoformat(), "$lte": today.isoformat()}}},
                {"$group": {"_id": "$day", "visitors": {"$sum": 1}}},
            ])
        }
        daily = [
            {"day": day, "visitors": counts.get(day, 0)}
            for day in ((start + timedelta(days=offset)).isoformat() for offset in range(days))
        ]
        outcomes = {
            row["_id"]: row["total"]
            for row in self.turn_collection.aggregate([{"$group": {"_id": "$outcome", "total": {"$sum": 1}}}])
        }
        return {
            "daily_visitors": daily,
            "visitors_in_period": sum(row["visitors"] for row in daily),
            "conversations": self.conversation_collection.count_documents({"latest.id": {"$exists": True}}),
            "questions": sum(outcomes.values()),
            "answered": outcomes.get("answered", 0),
            "unanswered": outcomes.get("unanswered", 0),
        }

    def _next_id(self, collection, session=None):
        return self.counters.find_one_and_update(
            {"_id": collection}, {"$inc": {"value": 1}}, upsert=True,
            return_document=ReturnDocument.AFTER, session=session,
        )["value"]

    def _conversation_id(self, site_id, visitor_digest):
        selector = {"site_id": site_id, "visitor_digest": visitor_digest}
        existing = self.conversation_collection.find_one(selector, {"_id": 1})
        if existing:
            return existing["_id"]
        conversation_id = self._next_id("conversations")
        try:
            self.conversation_collection.insert_one({"_id": conversation_id, **selector})
        except DuplicateKeyError:
            existing = self.conversation_collection.find_one(selector, {"_id": 1})
            if not existing:
                raise
            return existing["_id"]
        return conversation_id

    @staticmethod
    def _turn(document):
        return {
            "id": document["_id"], "client_id": document["client_id"], "question": document["question"],
            "reply": document.get("reply"), "sources": document.get("sources", []),
            "status": document.get("outcome") or (
                "pending" if document.get("attempt") and document["started_at"] > time() - REPLY_LEASE_SECONDS
                else "failed"
            ),
            "created_at": document["created_at"],
        }

    def _transaction(self, callback):
        with self.client.start_session() as session:
            return session.with_transaction(
                callback, read_concern=ReadConcern("snapshot"), write_concern=WriteConcern("majority"),
            )

    def protect_visitor_documents(self, site_id, visitor_digest):
        self.conversation_collection.update_one(
            {"_id": self._conversation_id(site_id, visitor_digest)}, {"$set": {"private_documents": True}},
        )

    def start_turn(self, site_id, visitor_digest, client_id, question):
        conversation_id = self._conversation_id(site_id, visitor_digest)
        turn_key = {"conversation_id": conversation_id, "client_id": client_id}

        def reserve(session):
            # A write on the parent serializes reservations and completion for this conversation.
            self.conversation_collection.update_one(
                {"_id": conversation_id}, {"$inc": {"revision": 1}}, session=session,
            )
            now = int(time())
            latest = self.turn_collection.find_one(
                {"conversation_id": conversation_id}, sort=[("_id", DESCENDING)], session=session,
            )
            existing = self.turn_collection.find_one(turn_key, session=session)
            if existing:
                if existing["question"] != question:
                    return "conflict", None
                if existing.get("outcome"):
                    return "complete", self._turn(existing)
                if existing["_id"] != latest["_id"]:
                    return "superseded", None
            if latest and latest.get("attempt") and latest["started_at"] > now - REPLY_LEASE_SECONDS:
                return "pending", None

            attempt = secrets.token_urlsafe(18)
            if existing:
                turn_id = existing["_id"]
                self.turn_collection.update_one(
                    {"_id": turn_id}, {"$set": {"attempt": attempt, "started_at": now}}, session=session,
                )
            else:
                if latest and latest.get("attempt"):
                    self.turn_collection.update_one(
                        {"_id": latest["_id"]}, {"$unset": {"attempt": ""}}, session=session,
                    )
                turn_id = self._next_id("turns", session)
                self.turn_collection.insert_one({
                    "_id": turn_id, **turn_key, "question": question,
                    "attempt": attempt, "started_at": now, "created_at": now,
                }, session=session)
                self.conversation_collection.update_one(
                    {"_id": conversation_id}, {"$set": {
                        "latest": {"id": turn_id, "question": question, "created_at": now},
                    }}, session=session,
                )
            history = list(self.turn_collection.find(
                {"conversation_id": conversation_id, "_id": {"$lt": turn_id}, "outcome": "answered"},
                {"question": 1, "reply": 1, "_id": 0}, session=session,
            ).sort("_id", DESCENDING).limit(3))
            return "started", (turn_id, attempt, list(reversed(history)))

        return self._transaction(reserve)

    def finish_turn(self, turn_id, attempt, answer):
        outcome = "answered" if answer["sources"] else "unanswered"

        def complete(session):
            turn = self.turn_collection.find_one({"_id": turn_id, "attempt": attempt}, session=session)
            if not turn:
                return None
            self.conversation_collection.update_one(
                {"_id": turn["conversation_id"]}, {"$inc": {"revision": 1}}, session=session,
            )
            saved = self.turn_collection.find_one_and_update(
                {"_id": turn_id, "attempt": attempt},
                {"$set": {**answer, "outcome": outcome}, "$unset": {"attempt": ""}},
                session=session, return_document=ReturnDocument.AFTER,
            )
            updates = {
                "latest": {"id": turn_id, "question": saved["question"], "created_at": saved["created_at"], "outcome": outcome},
            }
            if outcome == "unanswered":
                updates["unanswered"] = updates["latest"]
            self.conversation_collection.update_one(
                {"_id": saved["conversation_id"]}, {"$set": updates}, session=session,
            )
            return self._turn(saved)

        return self._transaction(complete)

    def fail_turn(self, turn_id, attempt):
        self.turn_collection.update_one({"_id": turn_id, "attempt": attempt}, {"$unset": {"attempt": ""}})

    def thread(self, site_id, *, visitor_digest=None, conversation_id=None, before=None):
        selector = {"site_id": site_id}
        if conversation_id is not None:
            selector.update({"_id": conversation_id, "private_documents": {"$ne": True}})
        else:
            selector["visitor_digest"] = visitor_digest
        conversation = self.conversation_collection.find_one(selector, {"_id": 1})
        if not conversation:
            return None
        query = {"conversation_id": conversation["_id"]}
        if before is not None:
            query["_id"] = {"$lt": before}
        rows = list(self.turn_collection.find(query).sort("_id", DESCENDING).limit(TURN_PAGE_SIZE + 1))
        return {
            "turns": [self._turn(row) for row in reversed(rows[:TURN_PAGE_SIZE])],
            "has_more": len(rows) > TURN_PAGE_SIZE,
        }

    def conversations(self, site_id, unanswered, offset):
        field = "unanswered" if unanswered else "latest"
        rows = list(self.conversation_collection.find(
            {"site_id": site_id, "private_documents": {"$ne": True}, f"{field}.id": {"$exists": True}}, {field: 1},
        ).sort(f"{field}.id", DESCENDING).skip(offset).limit(21))
        return {
            "conversations": [
                {"id": row["_id"], "question": row[field]["question"],
                 "created_at": row[field]["created_at"], "outcome": row[field].get("outcome")}
                for row in rows[:20]
            ],
            "has_more": len(rows) > 20,
        }
