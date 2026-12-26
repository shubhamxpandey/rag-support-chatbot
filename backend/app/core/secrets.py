import os

from cryptography.fernet import Fernet


def application_cipher():
    key = os.getenv("APP_ENCRYPTION_KEY", "").strip()
    if not key:
        return None
    return Fernet(key.encode())
