import asyncio
import json
import logging

import httpx
from google import genai
from google.genai.errors import APIError
from pydantic import ValidationError

from app.sites.embeddings import embedding_settings, external_embeddings
from app.sites.model_settings import PROVIDERS, api_key
from app.support.knowledge import KnowledgeUnavailable, SupportAssist

logger = logging.getLogger(__name__)
MODEL_TIMEOUT = 12
TRANSIENT_GEMINI_STATUS = {500, 502, 503, 504}


class ModelRefusal(Exception):
    """A provider deliberately declined this request."""


def portable_schema(schema):
    result = schema.model_json_schema()
    # Both response types are flat objects. Enforce semantic length constraints locally.
    for field in result["properties"].values():
        field.pop("minLength", None)
        field.pop("maxLength", None)
    result["additionalProperties"] = False
    return result


async def responses_generation(client, choice, key, content, schema, instruction, max_tokens):
    host = "https://api.openai.com" if choice.provider == "openai" else "https://api.grok.com"
    response = await client.post(
        f"{host}/v1/responses", headers={"Authorization": f"Bearer {key}"},
        json={
            "model": choice.model,
            "input": [{"role": "system", "content": instruction}, {"role": "user", "content": content}],
            "text": {"format": {"type": "json_schema", "name": schema.__name__,
                                "strict": True, "schema": portable_schema(schema)}},
            "store": False,
            "max_output_tokens": max_tokens,
        },
    )
    response.raise_for_status()
    body = response.json()
    parts = [
        part for item in body.get("output", []) if item["type"] == "message"
        for part in item["content"]
    ]
    if any(part["type"] == "refusal" for part in parts) or (
        (body.get("incomplete_details") or {}).get("reason") == "content_filter"
    ):
        raise ModelRefusal
    if body.get("status") != "completed":
        raise KnowledgeUnavailable("The model did not complete its response.")
    return "".join(part["text"] for part in parts if part["type"] == "output_text")


async def http_generation(choice, key, payload, schema, instruction, max_tokens):
    content = json.dumps(payload, ensure_ascii=False)
    async with httpx.AsyncClient() as client:
        if choice.provider == "anthropic":
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                json={
                    "model": choice.model, "max_tokens": max_tokens, "system": instruction,
                    "messages": [{"role": "user", "content": content}],
                    "output_config": {"format": {"type": "json_schema", "schema": portable_schema(schema)}},
                },
            )
            response.raise_for_status()
            body = response.json()
            if body["stop_reason"] == "refusal":
                raise ModelRefusal
            return "".join(block["text"] for block in body["content"] if block["type"] == "text")

        return await responses_generation(client, choice, key, content, schema, instruction, max_tokens)


async def gemini_generation(choice, key, payload, schema, instruction, max_tokens):
    with genai.Client(api_key=key, http_options={"timeout": MODEL_TIMEOUT * 1000}) as client:
        async with client.aio as sdk:
            response = await sdk.models.generate_content(
                model=choice.model, contents=json.dumps(payload, ensure_ascii=False),
                config={
                    "system_instruction": instruction, "response_mime_type": "application/json",
                    "response_schema": schema, "max_output_tokens": max_tokens,
                },
            )
    if getattr(response.prompt_feedback, "block_reason", None) or any(
        str(candidate.finish_reason).rsplit(".", 1)[-1] in {"SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "RECITATION", "SPII"}
        for candidate in response.candidates or ()
    ):
        raise ModelRefusal
    return response.text


async def generate_with_retry(choice, key, payload, schema, instruction, max_tokens):
    if choice.provider != "gemini":
        return await http_generation(choice, key, payload, schema, instruction, max_tokens)
    try:
        return await gemini_generation(choice, key, payload, schema, instruction, max_tokens)
    except APIError as error:
        if error.code not in TRANSIENT_GEMINI_STATUS:
            raise
    # A brief upstream outage can recover before the configured fallback is needed.
    await asyncio.sleep(0.3)
    return await gemini_generation(choice, key, payload, schema, instruction, max_tokens)


class WebsiteAssist(SupportAssist):
    def __init__(self, settings, provider_keys=None):
        self.provider_keys = provider_keys if provider_keys is not None else {
            provider: api_key(variable) for provider, (_, _, variable) in PROVIDERS.items()
        }
        super().__init__(self.provider_keys.get("gemini", ""))
        self.settings = settings
        self.embeddings = embedding_settings()
        self.embedding_profile = self.embeddings.profile
        self.failed_providers = set()
        self.last_model = None

    async def embed(self, texts, task):
        if self.embeddings.provider == "gemini":
            if not self.key:
                raise KnowledgeUnavailable("Gemini embeddings are not configured.")
            return await super().embed(texts, task)
        return await external_embeddings(self.embeddings, texts, self.provider_keys.get("openai", ""))

    async def _generate(self, payload, schema, instruction, max_tokens):
        for choice in (self.settings.primary, self.settings.fallback):
            if not choice or choice.provider in self.failed_providers:
                continue
            key = self.provider_keys.get(choice.provider, "")
            if not key:
                continue
            try:
                content = await asyncio.wait_for(
                    generate_with_retry(choice, key, payload, schema, instruction, max_tokens), timeout=MODEL_TIMEOUT,
                )
                if not isinstance(content, str) or not content.strip():
                    raise KnowledgeUnavailable("The model returned no usable output.")
                result = schema.model_validate_json(content)
                self.last_model = choice.model_dump()
                return result
            except (asyncio.TimeoutError, httpx.HTTPError, APIError, KnowledgeUnavailable, ValidationError,
                    KeyError, IndexError, TypeError, ValueError) as error:
                self.failed_providers.add(choice.provider)
                status = error.code if isinstance(error, APIError) else (
                    error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
                )
                logger.warning("Generation failed for %s/%s (%s, HTTP status: %s)",
                               choice.provider, choice.model, type(error).__name__, status)
        raise KnowledgeUnavailable("No configured answer model completed the request.")
