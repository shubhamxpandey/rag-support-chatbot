import base64
import hmac
import os
import secrets
import smtplib
import ssl
from email.message import EmailMessage

CODE_TTL_MINUTES = 10


def otp_configured():
    return all(os.getenv(name) for name in ("APP_ENCRYPTION_KEY", "SMTP_HOST", "SMTP_FROM"))


def new_code():
    return f"{secrets.randbelow(1_000_000):06d}"


def code_digest(email, code):
    key = base64.urlsafe_b64decode(os.environ["APP_ENCRYPTION_KEY"])
    return hmac.digest(key, f"website-assistant-login:{email}:{code}".encode(), "sha256").hex()


def send_login_code(email, code):
    host = os.environ["SMTP_HOST"]
    security = os.getenv("SMTP_SECURITY", "starttls")
    port = int(os.getenv("SMTP_PORT", "465" if security == "ssl" else "587"))
    context = ssl.create_default_context()
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "Your Website Assistant login code"
    message.set_content(f"Your login code is {code}. It expires in {CODE_TTL_MINUTES} minutes.")

    if security == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=8, context=context)
    elif security == "starttls" or (security == "none" and host in {"localhost", "127.0.0.1", "::1"}):
        server = smtplib.SMTP(host, port, timeout=8)
    else:
        raise ValueError("Configure SMTP_SECURITY as ssl or starttls.")
    with server:
        if security == "starttls":
            server.starttls(context=context)
        username = os.getenv("SMTP_USERNAME")
        if username:
            server.login(username, os.environ["SMTP_PASSWORD"])
        server.send_message(message)
