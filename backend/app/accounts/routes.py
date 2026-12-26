import logging
import os
import smtplib
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, StringConstraints

from app.accounts.otp import CODE_TTL_MINUTES, code_digest, new_code, otp_configured, send_login_code
from app.accounts.store import SESSION_TTL_SECONDS, AccountStore
from app.core.config import CORS_ORIGINS
from app.support.routes import prevent_caching

logger = logging.getLogger(__name__)
COOKIE = "website_assistant_session"
router = APIRouter(prefix="/account", tags=["accounts"], dependencies=[Depends(prevent_caching)])


class Credentials(BaseModel):
    email: Annotated[EmailStr, StringConstraints(max_length=254)]
    password: Annotated[str, StringConstraints(min_length=12, max_length=128)]


class OtpEmail(BaseModel):
    email: Annotated[EmailStr, StringConstraints(max_length=254)]


class OtpVerify(OtpEmail):
    code: Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


def account_store(request: Request):
    return request.app.state.account_store


Store = Annotated[AccountStore, Depends(account_store)]


def check_dashboard_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in CORS_ORIGINS:
        raise HTTPException(403, "This dashboard origin is not allowed.")


def current_account(request: Request, store: Store):
    check_dashboard_origin(request)
    session = request.cookies.get(COOKIE)
    account = store.session_account(session) if session else None
    if not account:
        raise HTTPException(401, "Sign in to continue.")
    return account


Account = Annotated[dict, Depends(current_account)]


def limit_attempt(request: Request, store: Store):
    check_dashboard_origin(request)
    if not store.allow_attempt(request.client.host if request.client else "unknown"):
        raise HTTPException(429, "Too many account attempts. Try again in a minute.")


def set_session(request, response, store, account):
    token = store.start_session(account["id"], request.cookies.get(COOKIE))
    response.set_cookie(
        COOKIE, token, max_age=SESSION_TTL_SECONDS, httponly=True, samesite="lax",
        secure=os.getenv("ACCOUNT_COOKIE_SECURE", "true").lower() != "false",
    )
    return account


@router.post("/signup", status_code=201, dependencies=[Depends(limit_attempt)])
def signup(body: Credentials, request: Request, response: Response, store: Store):
    account = store.create(body.email.casefold(), body.password)
    if not account:
        raise HTTPException(409, "An account could not be created with that email. Try signing in.")
    return set_session(request, response, store, account)


@router.post("/login", dependencies=[Depends(limit_attempt)])
def login(body: Credentials, request: Request, response: Response, store: Store):
    account = store.authenticate(body.email.casefold(), body.password)
    if not account:
        raise HTTPException(401, "Invalid email or password.")
    return set_session(request, response, store, account)


def deliver_code(store, account_id, email, code, digest):
    try:
        send_login_code(email, code)
    except (OSError, smtplib.SMTPException, ValueError, KeyError) as error:
        store.discard_login_code(account_id, digest)
        logger.warning("SMTP could not deliver a login code (%s)", type(error).__name__)


@router.post("/otp/request", status_code=202, dependencies=[Depends(limit_attempt)])
def request_login_code(body: OtpEmail, tasks: BackgroundTasks, store: Store):
    if not otp_configured():
        raise HTTPException(503, "Email code sign-in is not configured. You can still use your password.")
    email = body.email.casefold()
    code = new_code()
    digest = code_digest(email, code)
    issued = store.issue_login_code(email, digest, CODE_TTL_MINUTES)
    if issued:
        tasks.add_task(deliver_code, store, issued["account_id"], email, code, digest)
    return {"accepted": True}


@router.post("/otp/verify", dependencies=[Depends(limit_attempt)])
def verify_login_code(body: OtpVerify, request: Request, response: Response, store: Store):
    if not otp_configured():
        raise HTTPException(503, "Email code sign-in is not configured.")
    email = body.email.casefold()
    account = store.use_login_code(email, code_digest(email, body.code))
    if not account:
        raise HTTPException(401, "The code is invalid or expired.")
    return set_session(request, response, store, account)


@router.get("/me")
def me(account: Account):
    return account


@router.post("/logout", dependencies=[Depends(check_dashboard_origin)])
def logout(request: Request, response: Response, store: Store):
    token = request.cookies.get(COOKIE)
    if token:
        store.end_session(token)
    response.delete_cookie(COOKIE, httponly=True, samesite="lax")
    return {"signed_out": True}
