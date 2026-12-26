from cryptography.fernet import InvalidToken

from app.core.secrets import application_cipher
from app.sites.model_settings import PROVIDERS, api_key
from app.support.knowledge import KnowledgeUnavailable


class ProviderCredentials:
    def __init__(self, database):
        self.database = database

    def _stored(self):
        with self.database.connection() as connection:
            return {row["provider"]: row["encrypted_key"] for row in connection.execute(
                "SELECT provider, encrypted_key FROM provider_credentials"
            )}

    def get_keys(self):
        stored = self._stored()
        cipher = application_cipher()
        keys = {}
        for provider, (_, _, variable) in PROVIDERS.items():
            if provider not in stored:
                keys[provider] = api_key(variable)
            elif cipher is not None:
                try:
                    keys[provider] = cipher.decrypt(stored[provider]).decode()
                except InvalidToken:
                    # Keep other configured providers available if a key was rotated incorrectly.
                    continue
        return keys

    def statuses(self):
        stored = self._stored()
        keys = self.get_keys()
        return [
            {"provider": provider, "label": label, "default_model": model,
             "configured": bool(keys.get(provider)),
             "source": "database" if provider in stored else "environment" if keys.get(provider) else None}
            for provider, (label, model, _) in PROVIDERS.items()
        ]

    def save(self, provider, key, actor_id):
        cipher = application_cipher()
        if cipher is None:
            raise KnowledgeUnavailable("Configure APP_ENCRYPTION_KEY before saving provider keys.")
        encrypted_key = cipher.encrypt(key.encode())
        with self.database.connection() as connection:
            connection.execute("""
                INSERT INTO provider_credentials (provider, encrypted_key, updated_by)
                VALUES (%s, %s, %s) ON CONFLICT (provider) DO UPDATE
                SET encrypted_key = excluded.encrypted_key, updated_by = excluded.updated_by, updated_at = now()
            """, (provider, encrypted_key, actor_id))

    def remove(self, provider):
        with self.database.connection() as connection:
            connection.execute("DELETE FROM provider_credentials WHERE provider = %s", (provider,))
