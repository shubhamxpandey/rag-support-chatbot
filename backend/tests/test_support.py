import os
import tempfile
import unittest
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.support.knowledge import Draft
from app.support.routes import init_support, router, support_assist


@asynccontextmanager
async def lifespan(app):
    app.state.support_store = init_support()
    app.state.support_store.initialize_site_conversations()
    yield

app = FastAPI(lifespan=lifespan)
app.include_router(router)


class TestAssist:
    async def embed(self, texts, task):
        return [[1.0, 0.0] if "refund" in text.lower() else [0.0, 1.0] for text in texts]

    async def draft(self, messages, sources):
        return Draft(reply=sources[0]["excerpt"], source_ids=[sources[0]["id"]])


class SupportTests(unittest.TestCase):
    def setUp(self):
        resources = ExitStack()
        self.addCleanup(resources.close)
        directory = resources.enter_context(tempfile.TemporaryDirectory())
        resources.enter_context(patch.dict(os.environ, {
            "SUPPORT_DB_PATH": str(Path(directory) / "support.sqlite3"),
            "SUPPORT_AGENT_TOKEN": "test-agent-key",
        }))
        self.visitor = self.auth(str(uuid4()))
        self.agent = self.auth("test-agent-key")
        self.message = {"client_id": str(uuid4()), "body": "Where is my order?"}

    @staticmethod
    def auth(token):
        return {"Authorization": f"Bearer {token}"}

    def test_round_trip_and_persistence(self):
        with TestClient(app) as client:
            created = client.post("/support/visitor/messages", headers=self.visitor, json=self.message)
            self.assertEqual(created.status_code, 201)
            self.assertEqual(created.json()["sender"], "visitor")

            queue = client.get("/support/agent/conversations", headers=self.agent).json()["conversations"]
            self.assertEqual(len(queue), 1)
            self.assertEqual(queue[0]["preview"], self.message["body"])
            path = f"/support/agent/conversations/{queue[0]['id']}"
            reply = {"client_id": str(uuid4()), "body": "I can check that for you."}
            response = client.post(f"{path}/messages", headers=self.agent, json=reply)
            self.assertEqual(response.status_code, 201)

        with TestClient(app) as client:
            thread = client.get("/support/visitor/conversation", headers=self.visitor).json()
            self.assertEqual([item["body"] for item in thread["messages"]], [self.message["body"], reply["body"]])
            after = thread["messages"][0]["id"]
            incremental = client.get(f"/support/visitor/conversation?after={after}", headers=self.visitor).json()
            self.assertEqual(incremental["messages"], thread["messages"][1:])

    def test_access_resolution_and_idempotent_retry(self):
        with TestClient(app) as client:
            path = "/support/visitor/messages"
            first = client.post(path, headers=self.visitor, json=self.message)
            retry = client.post(path, headers=self.visitor, json=self.message)
            self.assertEqual(first.json(), retry.json())
            conflict = client.post(path, headers=self.visitor, json={**self.message, "body": "Different"})
            self.assertEqual(conflict.status_code, 409)

            other_visitor = self.auth(str(uuid4()))
            self.assertEqual(client.get("/support/visitor/conversation", headers=other_visitor).status_code, 404)
            self.assertEqual(client.get("/support/agent/conversations", headers=other_visitor).status_code, 401)

            thread = client.get("/support/visitor/conversation", headers=self.visitor).json()
            conversation_path = f"/support/agent/conversations/{thread['conversation']['id']}"
            self.assertEqual(client.patch(conversation_path, headers=self.agent, json={"status": "resolved"}).status_code, 200)
            self.assertEqual(client.post(path, headers=self.visitor, json=self.message).json(), first.json())
            new_message = {"client_id": str(uuid4()), "body": "I have another question."}
            self.assertEqual(client.post(path, headers=self.visitor, json=new_message).status_code, 409)
            self.assertEqual(client.patch(conversation_path, headers=self.agent, json={"status": "open"}).status_code, 200)
            self.assertEqual(client.post(path, headers=self.visitor, json=new_message).status_code, 201)

    def test_blank_messages_and_unconfigured_inbox(self):
        with TestClient(app) as client:
            response = client.post("/support/visitor/messages", headers=self.visitor, json={**self.message, "body": " "})
            self.assertEqual(response.status_code, 422)
            with patch.dict(os.environ, {"SUPPORT_AGENT_TOKEN": ""}):
                self.assertEqual(client.get("/support/agent/conversations", headers=self.agent).status_code, 503)

    def test_knowledge_updates_ground_drafts_without_sending(self):
        assist = TestAssist()
        self.enterContext(patch.dict(app.dependency_overrides, {support_assist: lambda: assist}))
        path = "/support/agent/knowledge"
        with TestClient(app) as client:
            self.assertEqual(client.get(path, headers=self.visitor).status_code, 401)
            refund = {"title": "Refund policy", "body": "Refunds are available within 14 days."}
            unrelated = {"title": "Opening hours", "body": "We open at 9 a.m."}
            created = client.post(path, headers=self.agent, json=refund)
            self.assertEqual(created.status_code, 201)
            self.assertEqual(client.post(path, headers=self.agent, json=unrelated).status_code, 201)

            visitor_path = "/support/visitor/conversation"
            client.post("/support/visitor/messages", headers=self.visitor, json={**self.message, "body": "Can I get a refund?"})
            before = client.get(visitor_path, headers=self.visitor).json()
            conversation_id = before["conversation"]["id"]
            draft_path = f"/support/agent/conversations/{conversation_id}/draft"
            result = client.post(draft_path, headers=self.agent)
            self.assertEqual(result.json()["reply"], refund["body"])
            self.assertEqual([item["title"] for item in result.json()["sources"]], [refund["title"]])
            self.assertEqual(client.get(visitor_path, headers=self.visitor).json(), before)

            article_path = f"{path}/{created.json()['id']}"
            changed = {**refund, "body": "Refunds are available within 30 days."}
            self.assertEqual(client.put(article_path, headers=self.agent, json=changed).json()["body"], changed["body"])
            result = client.post(draft_path, headers=self.agent).json()
            self.assertEqual(result["reply"], changed["body"])
            self.assertEqual(len(result["sources"]), 1)

            self.assertEqual(client.delete(article_path, headers=self.agent).status_code, 200)
            self.assertEqual(client.post(draft_path, headers=self.agent).json(), {"reply": "", "sources": []})
