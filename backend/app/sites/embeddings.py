import math
import os
from dataclasses import dataclass

import httpx

from app.sites.model_settings import api_key
from app.support.knowledge import KnowledgeUnavailable, SupportAssist

GEMINI_EMBEDDING_PROFILE = "gemini:gemini-embedding-001:768"


@dataclass(frozen=True)
class EmbeddingSettings:
    provider: str
    model: str
    dimensions: int

    @property
    def profile(self):
        return f"{self.provider}:{self.model}:{self.dimensions}"

    @property
    def configured(self):
        match self.provider:
            case "gemini":
                return bool(api_key("GEMINI_API_KEY"))
            case "openai":
                return bool(api_key("OPENAI_API_KEY"))
            case "tei":
                return bool(os.getenv("EMBEDDING_BASE_URL"))
        return False


def embedding_settings():
    match os.getenv("EMBEDDING_PROVIDER", "gemini").strip().lower():
        case "gemini":
            return EmbeddingSettings("gemini", SupportAssist.embedding_model, SupportAssist.dimensions)
        case "openai":
            return EmbeddingSettings("openai", "text-embedding-3-small", 768)
        case "tei":
            return EmbeddingSettings(
                "tei", os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3"), int(os.getenv("EMBEDDING_DIMENSIONS", "1024")),
            )
        case _:
            raise RuntimeError("EMBEDDING_PROVIDER must be gemini, openai or tei.")


def normalized_vectors(vectors, expected_count, dimensions):
    if len(vectors) != expected_count:
        raise KnowledgeUnavailable("The embedding provider returned incomplete results.")
    normalized = []
    for vector in vectors:
        if len(vector) != dimensions or not all(math.isfinite(value) for value in vector):
            raise KnowledgeUnavailable("The embedding provider returned an invalid vector.")
        norm = math.hypot(*vector)
        if not norm:
            raise KnowledgeUnavailable("The embedding provider returned an empty vector.")
        normalized.append([value / norm for value in vector])
    return normalized


async def external_embeddings(settings, texts, openai_key=""):
    configured = bool(openai_key) if settings.provider == "openai" else settings.configured
    if not configured:
        raise KnowledgeUnavailable("The embedding provider is not configured.")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            if settings.provider == "openai":
                response = await client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    json={"model": settings.model, "input": texts, "dimensions": settings.dimensions},
                )
                response.raise_for_status()
                rows = sorted(response.json()["data"], key=lambda item: item["index"])
                if [item["index"] for item in rows] != list(range(len(texts))):
                    raise KnowledgeUnavailable("The embedding provider returned incomplete results.")
                vectors = [item["embedding"] for item in rows]
            else:
                endpoint = os.environ["EMBEDDING_BASE_URL"].rstrip("/")
                token = api_key("EMBEDDING_API_KEY")
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                response = await client.post(f"{endpoint}/embed", headers=headers, json={"inputs": texts})
                response.raise_for_status()
                vectors = response.json()
        return normalized_vectors(vectors, len(texts), settings.dimensions)
    except (KeyError, TypeError, ValueError) as error:
        raise KnowledgeUnavailable("The embedding provider returned an invalid response.") from error
