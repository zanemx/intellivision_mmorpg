"""Dashboard-only identities. A game token never grants dashboard access."""
from dataclasses import dataclass
from hashlib import sha256
import os
import re
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from google.auth import exceptions
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field

router = APIRouter(prefix="/v1/admin")
COOKIE = "__Host-paralellia-admin"
CHALLENGE = "__Host-paralellia-nonce"
LEVEL = {"moderator": 1, "admin": 2, "owner": 3}


def connect():
    return psycopg.connect(os.environ["INTV_DATABASE_URL"], connect_timeout=5)


def digest(value):
    return sha256(value.encode()).digest()


def client_id():
    return os.getenv("INTV_GOOGLE_CLIENT_ID", "").strip()


def password_hash():
    # Never let the legacy password bypass the Google allowlist.
    if client_id():
        return ""
    value = os.getenv("INTV_BETA_ADMIN_SHA256", "")
    return value if re.fullmatch("[0-9a-f]{64}", value) else ""


def config_tag():
    return digest("google:" + client_id() if client_id() else "password:" + password_hash())


@dataclass(frozen=True)
class Staff:
    email: str
    role: str


def audit(db, actor, action, target=None):
    db.execute("INSERT INTO dashboard_audit (actor, action, target) VALUES (%s,%s,%s)",
               (actor, action, target))


def browser_request(request: Request):
    check_origin(request)


def check_origin(request, *, read_only=False):
    # Only the same-origin dashboard can set this header. It is deliberately
    # excluded from the game's CORS allow_headers. Check the origin as well.
    origin = request.headers.get("origin")
    # Same-origin assets and links from the dashboard cannot set custom
    # headers. Limit this exception to read-only resources, never mutations.
    embedded = (read_only and request.method in {"GET", "HEAD"} and
                request.headers.get("sec-fetch-site") == "same-origin" and
                request.headers.get("sec-fetch-dest") in {"image", "document", "style"})
    if ((not embedded and request.headers.get("X-Dashboard") != "1") or
            request.headers.get("sec-fetch-site", "same-origin") != "same-origin" or
            (origin and origin != str(request.base_url).rstrip("/"))):
        raise HTTPException(403, "Use the realm dashboard.")


def password_user(request: Request):
    expected = password_hash()
    scheme, _, password = request.headers.get("authorization", "").partition(" ")
    if (not expected or scheme != "Bearer" or not password or
            not secrets.compare_digest(digest(password), bytes.fromhex(expected))):
        raise HTTPException(401, "Incorrect administrator password.")
    return Staff("password", "admin")


def current_user(request: Request, *, touch=True, read_only=False):
    raw = request.cookies.get(COOKIE)
    if not raw or not (client_id() or password_hash()):
        return None
    check_origin(request, read_only=read_only)
    key = digest(raw)
    with connect() as db:
        row = db.execute("""
            SELECT s.google_sub, a.email, a.role FROM dashboard_sessions s
            LEFT JOIN dashboard_staff a USING (google_sub)
            WHERE s.token_hash=%s AND s.config_tag=%s
              AND s.created_at > now() - interval '8 hours'
              AND s.seen_at > now() - interval '15 minutes'
            FOR UPDATE OF s""", (key, config_tag())).fetchone()
        if not row:
            return None
        sub, email, role = row
        if touch:
            db.execute("UPDATE dashboard_sessions SET seen_at=now() WHERE token_hash=%s", (key,))
        if sub and client_id() and role in LEVEL:
            return Staff(email, role)
        if not sub and password_hash():
            return Staff("password", "admin")


def require(role, *, background=False):
    def check(request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        if not client_id() and not password_hash():
            raise HTTPException(503, "Dashboard administration is disabled.")
        if "authorization" in request.headers:
            staff = password_user(request)
        else:
            staff = current_user(request, touch=not background, read_only=background)
        if not staff:
            raise HTTPException(401, "Sign in to the dashboard.")
        if LEVEL[staff.role] < LEVEL[role]:
            raise HTTPException(403, "Insufficient dashboard permissions.")
        return staff
    return check


# Neither passive map polling nor loading evidence should prolong a session.
require_snapshot = require("moderator", background=True)
require_admin = require("admin")
require_analytics = require("moderator")
require_owner = require("owner")


def describe(response, staff):
    response.headers["Cache-Control"] = "no-store"
    return {"google_client_id": client_id() or None, "password": bool(password_hash()),
            "user": {"email": staff.email, "role": staff.role} if staff else None}


@router.get("/session")
def session(request: Request, response: Response):
    # Background checks must not keep idle sessions alive.
    return describe(response, current_user(request, touch=False))


@router.post("/challenge", dependencies=[Depends(browser_request)])
def challenge(response: Response):
    if not client_id():
        raise HTTPException(503, "Google sign-in is disabled.")
    nonce = secrets.token_urlsafe(32)
    with connect() as db:
        db.execute("DELETE FROM dashboard_nonces WHERE expires_at <= now()")
        db.execute("INSERT INTO dashboard_nonces VALUES (%s, now() + interval '5 minutes')", (digest(nonce),))
    response.set_cookie(CHALLENGE, nonce, secure=True, httponly=True, samesite="strict", max_age=300)
    response.headers["Cache-Control"] = "no-store"
    return {"nonce": nonce}


def google_identity(credential, nonce):
    try:
        claims = id_token.verify_oauth2_token(credential, GoogleRequest(), client_id())
    except exceptions.TransportError as exc:
        raise HTTPException(503, "Google sign-in is unavailable.") from exc
    except (ValueError, exceptions.GoogleAuthError) as exc:
        raise HTTPException(401, "Invalid Google sign-in.") from exc
    email = str(claims.get("email", "")).lower()
    sub = claims.get("sub")
    if (not sub or not email or claims.get("email_verified") is not True or
            claims.get("nonce") != nonce or claims.get("aud") != client_id() or
            claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com")):
        raise HTTPException(401, "Invalid Google identity.")
    if not email.endswith("@gmail.com") and not claims.get("hd"):
        raise HTTPException(403, "Use a Gmail or Google Workspace account.")
    return sub, email


def bind_identity(db, sub, email):
    # A first login may claim an explicitly invited email, never an existing
    # subject's account. Reusing a Workspace address does not transfer access.
    row = db.execute("""UPDATE dashboard_staff SET google_sub=%s
                        WHERE email=%s AND (google_sub IS NULL OR google_sub=%s)
                        RETURNING role""", (sub, email, sub)).fetchone()
    if not row:
        raise HTTPException(403, "This Google account has no dashboard access.")
    return Staff(email, row[0])


class SignIn(BaseModel, extra="forbid"):
    credential: str | None = Field(None, min_length=1, max_length=8192)


@router.post("/session", dependencies=[Depends(browser_request)])
def login(body: SignIn, request: Request, response: Response):
    sub = None
    if client_id():
        nonce = request.cookies.get(CHALLENGE)
        if not nonce or not body.credential:
            raise HTTPException(401, "Start Google sign-in again.")
        with connect() as db:
            if not db.execute("DELETE FROM dashboard_nonces WHERE nonce_hash=%s AND expires_at>now() RETURNING 1",
                              (digest(nonce),)).fetchone():
                raise HTTPException(401, "Start Google sign-in again.")
        sub, email = google_identity(body.credential, nonce)
    else:
        staff = password_user(request)
    token = secrets.token_urlsafe(32)
    with connect() as db:
        if sub:
            try:
                staff = bind_identity(db, sub, email)
            except psycopg.errors.UniqueViolation:
                raise HTTPException(403, "Account already linked.") from None
        db.execute("""DELETE FROM dashboard_sessions WHERE token_hash=%s
                      OR created_at<=now()-interval '8 hours' OR seen_at<=now()-interval '15 minutes'""",
                   (digest(request.cookies.get(COOKIE, "")),))
        db.execute("INSERT INTO dashboard_sessions(token_hash, google_sub, config_tag) VALUES (%s,%s,%s)",
                   (digest(token), sub, config_tag()))
        audit(db, staff.email, "sign_in")
    response.delete_cookie(CHALLENGE, secure=True, httponly=True, samesite="strict")
    response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite="strict", max_age=28800)
    return describe(response, staff)


@router.post("/logout", dependencies=[Depends(browser_request)])
def logout(request: Request, response: Response):
    with connect() as db:
        db.execute("DELETE FROM dashboard_sessions WHERE token_hash=%s", (digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
    return describe(response, None)


@router.get("/staff", dependencies=[Depends(require_owner)])
def staff_list():
    with connect() as db:
        db.row_factory = dict_row
        return {"staff": db.execute("""SELECT email, role, google_sub IS NOT NULL AS linked
                                        FROM dashboard_staff ORDER BY email""").fetchall(),
                "audit": db.execute("""SELECT at, actor, action, target FROM dashboard_audit
                                       ORDER BY id DESC LIMIT 50""").fetchall()}


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_to_lower=True)
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: Literal["moderator", "admin", "revoke"]


@router.post("/staff")
def change_staff(command: Grant, owner: Staff = Depends(require_owner)):
    email, role = command.email, command.role
    with connect() as db:
        if role == "revoke":
            row = db.execute("DELETE FROM dashboard_staff WHERE email=%s AND role <> 'owner' RETURNING email",
                             (email,)).fetchone()
        else:
            row = db.execute("""INSERT INTO dashboard_staff(email,role) VALUES (%s,%s)
                                ON CONFLICT(email) DO UPDATE SET role=excluded.role
                                WHERE dashboard_staff.role <> 'owner' RETURNING google_sub""", (email, role)).fetchone()
            if row and row[0]:
                db.execute("DELETE FROM dashboard_sessions WHERE google_sub=%s", (row[0],))
        if not row:
            raise HTTPException(409, "No change allowed for this account.")
        audit(db, owner.email, "staff." + role, email)
    return {"ok": True}
