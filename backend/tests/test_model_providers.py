import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from google.genai.errors import ServerError

from app.sites.model_providers import ModelRefusal, WebsiteAssist
from app.sites.model_settings import ModelChoice, ModelSettings, default_settings


class ModelProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "GEMINI_API_KEY": "gemini-test", "OPENAI_API_KEY": "openai-test",
            "ANTHROPIC_API_KEY": "claude-test", "XAI_API_KEY": "grok-test",
            "EMBEDDING_PROVIDER": "gemini",
        }))
        self.sources = [{"id": 1, "excerpt": "Returns within 14 days."}]
        self.response = {"reply": "Returns within 14 days.", "source_ids": [1]}

    def assist_with_transport(self, provider, transport):
        client_class = httpx.AsyncClient
        self.enterContext(patch("app.sites.model_providers.httpx.AsyncClient",
                                side_effect=lambda: client_class(transport=httpx.MockTransport(transport))))
        return WebsiteAssist(ModelSettings(primary=ModelChoice(provider=provider, model="test-model")))

    async def test_openai_and_grok_use_structured_responses(self):
        for provider, host in (("openai", "api.openai.com"), ("xai", "api.grok.com")):
            with self.subTest(provider=provider):
                client_class = httpx.AsyncClient

                def respond(request):
                    self.assertEqual((request.url.host, request.url.path), (host, "/v1/responses"))
                    body = json.loads(request.content)
                    self.assertEqual(body["text"]["format"]["type"], "json_schema")
                    self.assertFalse(body["store"])
                    return httpx.Response(200, json={
                        "status": "completed", "output": [
                            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(self.response)}]},
                        ],
                    })

                with patch("app.sites.model_providers.httpx.AsyncClient",
                           side_effect=lambda: client_class(transport=httpx.MockTransport(respond))):
                    assist = WebsiteAssist(ModelSettings(primary=ModelChoice(provider=provider, model="test-model")))
                    self.assertEqual((await assist.answer("Returns?", self.sources)).model_dump(), self.response)

    async def test_claude_uses_messages_schema(self):
        def respond(request):
            self.assertEqual((request.url.host, request.url.path), ("api.anthropic.com", "/v1/messages"))
            self.assertEqual(request.headers["x-api-key"], "claude-test")
            body = json.loads(request.content)
            self.assertEqual(body["output_config"]["format"]["schema"]["required"], ["reply", "source_ids"])
            return httpx.Response(200, json={
                "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(self.response)}],
            })

        assist = self.assist_with_transport("anthropic", respond)
        self.assertEqual((await assist.answer("Returns?", self.sources)).source_ids, [1])

    async def test_gemini_failure_uses_openai_and_does_not_retry_primary_in_same_request(self):
        assist = WebsiteAssist(default_settings())
        with patch("app.sites.model_providers.gemini_generation", new_callable=AsyncMock) as gemini, patch(
            "app.sites.model_providers.http_generation", new_callable=AsyncMock,
        ) as fallback:
            gemini.side_effect = TimeoutError
            fallback.side_effect = ['{"query":"Refund policy"}', json.dumps(self.response)]
            self.assertEqual(await assist.rewrite_question("How long?", []), "Refund policy")
            self.assertEqual((await assist.answer("Returns?", self.sources)).source_ids, [1])
            self.assertEqual(assist.last_model["provider"], "openai")
            gemini.assert_awaited_once()

    async def test_model_refusal_does_not_call_the_fallback(self):
        with patch("app.sites.model_providers.gemini_generation", new_callable=AsyncMock) as gemini, patch(
            "app.sites.model_providers.http_generation", new_callable=AsyncMock,
        ) as fallback:
            gemini.side_effect = ModelRefusal
            with self.assertRaises(ModelRefusal):
                await WebsiteAssist(default_settings()).answer("Returns?", self.sources)
            fallback.assert_not_awaited()

    async def test_transient_gemini_server_error_retries_before_fallback(self):
        with patch("app.sites.model_providers.gemini_generation", new_callable=AsyncMock) as gemini, patch(
            "app.sites.model_providers.http_generation", new_callable=AsyncMock,
        ) as fallback:
            gemini.side_effect = [
                ServerError(503, {"error": {"status": "UNAVAILABLE", "message": "Temporary overload"}}),
                json.dumps(self.response),
            ]
            assist = WebsiteAssist(default_settings())
            self.assertEqual((await assist.answer("Returns?", self.sources)).source_ids, [1])
            self.assertEqual(gemini.await_count, 2)
            self.assertEqual(assist.last_model["provider"], "gemini")
            fallback.assert_not_awaited()
