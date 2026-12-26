import hashlib
import secrets
from time import time

from pwdlib import PasswordHash

passwords = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = passwords.hash(secrets.token_urlsafe(32))
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class AccountStore:
    def __init__(self, database):
        self.database = database

    def create(self, email, password):
        password_hash = passwords.hash(password)
        with self.database.connection() as connection:
            return connection.execute("""
                INSERT INTO accounts (email, password_hash) VALUES (%s, %s)
                ON CONFLICT (email) DO NOTHING RETURNING id, email
            """, (email, password_hash)).fetchone()

    def authenticate(self, email, password):
        with self.database.connection() as connection:
            account = connection.execute(
                "SELECT id, email, password_hash FROM accounts WHERE email = %s", (email,)
            ).fetchone()
        valid, updated_hash = passwords.verify_and_update(
            password, account["password_hash"] if account else DUMMY_PASSWORD_HASH,
        )
        if not account or not valid:
            return None
        if updated_hash:
            with self.database.connection() as connection:
                connection.execute("""
                    UPDATE accounts SET password_hash = %s WHERE id = %s AND password_hash = %s
                """, (updated_hash, account["id"], account["password_hash"]))
        return {"id": account["id"], "email": account["email"]}

    def start_session(self, account_id, previous=None):
        token = secrets.token_urlsafe(32)
        with self.database.connection() as connection:
            connection.execute("DELETE FROM account_sessions WHERE expires_at <= now()")
            if previous:
                connection.execute("DELETE FROM account_sessions WHERE token_digest = %s", (token_digest(previous),))
            connection.execute("""
                INSERT INTO account_sessions (token_digest, account_id, expires_at)
                VALUES (%s, %s, now() + %s * interval '1 second')
            """, (token_digest(token), account_id, SESSION_TTL_SECONDS))
        return token

    def session_account(self, token):
        with self.database.connection() as connection:
            return connection.execute("""
                SELECT a.id, a.email FROM account_sessions s JOIN accounts a ON a.id = s.account_id
                WHERE s.token_digest = %s AND s.expires_at > now()
            """, (token_digest(token),)).fetchone()

    def end_session(self, token):
        with self.database.connection() as connection:
            connection.execute("DELETE FROM account_sessions WHERE token_digest = %s", (token_digest(token),))

    def allow_attempt(self, address):
        minute = int(time()) // 60
        with self.database.connection() as connection:
            connection.execute("DELETE FROM auth_limits WHERE minute < %s", (minute - 10,))
            return connection.execute("""
                INSERT INTO auth_limits (client_address, minute, attempts) VALUES (%s, %s, 1)
                ON CONFLICT (client_address) DO UPDATE SET
                    attempts = CASE WHEN auth_limits.minute = excluded.minute THEN auth_limits.attempts + 1 ELSE 1 END,
                    minute = excluded.minute
                WHERE auth_limits.minute <> excluded.minute OR auth_limits.attempts < 15
                RETURNING attempts
            """, (address, minute)).fetchone() is not None
