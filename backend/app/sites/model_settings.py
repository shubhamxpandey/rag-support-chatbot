import os
from typing import Annotated, Literal

from psycopg.types.json import Jsonb
from pydantic import BaseModel, StringConstraints, model_validator

Provider = Literal["gemini", "openai", "anthropic", "xai"]
PROVIDERS = {
    "gemini": ("Gemini", "gemini-3.5-flash-lite", "GEMINI_API_KEY"),
    "openai": ("OpenAI", "gpt-4.1-mini", "OPENAI_API_KEY"),
    "anthropic": ("Claude", "claude-haiku-4-5", "ANTHROPIC_API_KEY"),
    "xai": ("Grok", "grok-4.7", "XAI_API_KEY"),
}
ModelId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[\w./:-]+$")]


def api_key(variable):
    value = os.getenv(variable, "").strip()
    return value if value and not value.startswith("your_") else ""


class ModelChoice(BaseModel):
    provider: Provider
    model: ModelId


class ModelSettings(BaseModel):
    primary: ModelChoice
    fallback: ModelChoice | None = None

    @model_validator(mode="after")
    def distinct_providers(self):
        if self.fallback and self.primary.provider == self.fallback.provider:
            raise ValueError("Choose a different provider for the fallback.")
        return self


def default_settings():
    return ModelSettings(
        primary=ModelChoice(provider="gemini", model=os.getenv("SUPPORT_REPLY_MODEL") or PROVIDERS["gemini"][1]),
        fallback=ModelChoice(provider="openai", model=PROVIDERS["openai"][1]),
    )


class ModelSettingsStore:
    def __init__(self, database):
        self.database = database

    def get(self):
        with self.database.connection() as connection:
            row = connection.execute("SELECT settings FROM ai_model_settings WHERE id = 1").fetchone()
        return ModelSettings.model_validate(row["settings"]) if row else default_settings()

    def save(self, settings, actor_id):
        with self.database.connection() as connection:
            connection.execute("""
                INSERT INTO ai_model_settings (id, settings, updated_by)
                VALUES (1, %s, %s)
                ON CONFLICT (id) DO UPDATE
                SET settings = excluded.settings, updated_by = excluded.updated_by, updated_at = now()
            """, (Jsonb(settings.model_dump()), actor_id))
