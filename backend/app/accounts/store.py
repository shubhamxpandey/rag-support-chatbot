import hashlib
import hmac
import secrets
from time import time

from pwdlib import PasswordHash

passwords = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = passwords.hash(secrets.token_urlsafe(32))
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60
ADMIN_ROLES = frozenset({"admin", "super_admin"})


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class AccountStore:
    def __init__(self, database):
        self.database = database

    def create(self, email, password, *, role="user"):
        password_hash = passwords.hash(password)
        with self.database.connection() as connection:
            return connection.execute("""
                INSERT INTO accounts (email, password_hash, role) VALUES (%s, %s, %s)
                ON CONFLICT (email) DO NOTHING RETURNING id, email, role
            """, (email, password_hash, role)).fetchone()

    def authenticate(self, email, password):
        with self.database.connection() as connection:
            account = connection.execute(
                "SELECT id, email, password_hash, role FROM accounts WHERE email = %s", (email,)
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
        return {"id": account["id"], "email": account["email"], "role": account["role"]}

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
                SELECT a.id, a.email, a.role FROM account_sessions s JOIN accounts a ON a.id = s.account_id
                WHERE s.token_digest = %s AND s.expires_at > now()
            """, (token_digest(token),)).fetchone()

    def end_session(self, token):
        with self.database.connection() as connection:
            connection.execute("DELETE FROM account_sessions WHERE token_digest = %s", (token_digest(token),))

    def set_role(self, email, role):
        with self.database.connection() as connection:
            return connection.execute("""
                UPDATE accounts SET role = %s WHERE email = %s RETURNING id, email, role
            """, (role, email)).fetchone()

    def list_accounts(self, offset, page_size):
        with self.database.connection() as connection:
            return connection.execute("""
                SELECT id, email, role FROM accounts ORDER BY id LIMIT %s OFFSET %s
            """, (page_size, offset)).fetchall()

    def change_managed_role(self, actor_id, target_id, role):
        with self.database.connection() as connection:
            # Holding the actor row lock prevents a concurrent demotion from racing with this change.
            actor = connection.execute(
                "SELECT role FROM accounts WHERE id = %s FOR UPDATE", (actor_id,)
            ).fetchone()
            if not actor or actor["role"] != "super_admin":
                return "forbidden", None
            updated = connection.execute("""
                UPDATE accounts SET role = %s WHERE id = %s AND role IN ('user', 'admin')
                RETURNING id, email, role
            """, (role, target_id)).fetchone()
            if updated:
                return "saved", updated
            target = connection.execute("SELECT 1 FROM accounts WHERE id = %s", (target_id,)).fetchone()
            return ("protected" if target else "missing"), None

    def issue_login_code(self, email, digest, ttl_minutes):
        with self.database.connection() as connection:
            return connection.execute("""
                INSERT INTO email_login_codes (account_id, digest, expires_at)
                SELECT id, %s, now() + %s * interval '1 minute' FROM accounts WHERE email = %s
                ON CONFLICT (account_id) DO UPDATE SET digest = excluded.digest, attempts = 0,
                    expires_at = excluded.expires_at, last_sent_at = now()
                WHERE email_login_codes.last_sent_at < now() - interval '60 seconds'
                RETURNING account_id
            """, (digest, ttl_minutes, email)).fetchone()

    def discard_login_code(self, account_id, digest):
        with self.database.connection() as connection:
            connection.execute("DELETE FROM email_login_codes WHERE account_id = %s AND digest = %s",
                               (account_id, digest))

    def use_login_code(self, email, digest):
        with self.database.connection() as connection:
            row = connection.execute("""
                SELECT a.id, a.email, a.role, c.digest
                FROM accounts a JOIN email_login_codes c ON c.account_id = a.id
                WHERE a.email = %s AND c.expires_at > now() AND c.attempts < 5
                FOR UPDATE OF c
            """, (email,)).fetchone()
            if not row:
                return None
            if not hmac.compare_digest(row["digest"], digest):
                connection.execute(
                    "UPDATE email_login_codes SET attempts = attempts + 1 WHERE account_id = %s", (row["id"],)
                )
                return None
            connection.execute("DELETE FROM email_login_codes WHERE account_id = %s", (row["id"],))
            return {field: row[field] for field in ("id", "email", "role")}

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
