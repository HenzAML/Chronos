"""Chronos's own sign-in, for installs without a Supabase project.

Answers the few Supabase Auth endpoints supabase-js calls for email + password, so the
website is the same in both setups. Accounts and password hashes are in local_account;
tokens are signed with SUPABASE_JWT_SECRET, which app/auth.py already trusts.

shortcut: tokens cannot be revoked (sign-out only forgets them in the browser) and
sign-in attempts are not rate-limited; add both before exposing this to the internet.
"""

import os
import secrets
import time
import uuid

import jwt
from flask import Blueprint, abort, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models import LocalAccount

bp = Blueprint("local_auth", __name__, url_prefix="/api/auth/v1")

ACCESS_SECONDS = 3600
REFRESH_SECONDS = 30 * 24 * 3600


def secret(folder):
    """The signing secret of this install: made on first start, kept in `folder`."""
    path = os.path.join(folder, "auth_secret")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read()


@bp.before_request
def _only_without_supabase():
    if current_app.config.get("SUPABASE_URL"):
        abort(404)


def _fail(msg, status=400, code="invalid_credentials"):
    return jsonify(code=status, error_code=code, msg=msg), status


def _session(account):
    now = int(time.time())
    key = current_app.config["SUPABASE_JWT_SECRET"]
    claims = {"sub": account.id, "email": account.email, "iat": now}
    access = jwt.encode({
        **claims, "aud": "authenticated", "role": "authenticated",
        "exp": now + ACCESS_SECONDS, "user_metadata": account.user_metadata,
    }, key, "HS256")
    # Another audience, so a refresh token is never accepted as an access token.
    refresh = jwt.encode({**claims, "aud": "refresh", "exp": now + REFRESH_SECONDS},
                         key, "HS256")
    return jsonify(
        access_token=access, token_type="bearer", expires_in=ACCESS_SECONDS,
        expires_at=now + ACCESS_SECONDS, refresh_token=refresh,
        user={"id": account.id, "aud": "authenticated", "role": "authenticated",
              "email": account.email, "user_metadata": account.user_metadata,
              "app_metadata": {}},
    )


def _body():
    data = request.get_json(silent=True) or {}
    return data, str(data.get("email") or "").strip().lower(), str(data.get("password") or "")


@bp.post("/signup")
def signup():
    data, email, password = _body()
    if "@" not in email or len(email) > 200:
        return _fail("Enter a valid email address.", 422, "validation_failed")
    if len(password) < 6:
        return _fail("Password should be at least 6 characters.", 422, "weak_password")
    meta = data.get("data") if isinstance(data.get("data"), dict) else {}
    account = LocalAccount(id=str(uuid.uuid4()), email=email, user_metadata=meta,
                           password_hash=generate_password_hash(password))
    db.session.add(account)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return _fail("User already registered", 422, "user_already_exists")
    return _session(account)


@bp.post("/token")
def token():
    data, email, password = _body()
    grant = request.args.get("grant_type")
    if grant == "password":
        account = db.session.query(LocalAccount).filter_by(email=email).first()
        if account is None or not check_password_hash(account.password_hash, password):
            return _fail("Invalid login credentials")
        return _session(account)
    if grant == "refresh_token":
        try:
            claims = jwt.decode(str(data.get("refresh_token") or ""),
                                current_app.config["SUPABASE_JWT_SECRET"],
                                algorithms=["HS256"], audience="refresh")
        except jwt.PyJWTError:
            return _fail("Invalid Refresh Token", code="refresh_token_not_found")
        account = db.session.get(LocalAccount, claims["sub"])
        if account is None:
            return _fail("Invalid Refresh Token", code="refresh_token_not_found")
        return _session(account)
    return _fail("Unsupported grant type.", code="invalid_request")


@bp.post("/logout")
def logout():
    return "", 204
