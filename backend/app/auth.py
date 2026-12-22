"""Who is calling: verify the Supabase access token, find the account, check the role.

One check runs before every /api request (see guard). Roles come from the
app_user table, never from the token.
"""

from functools import lru_cache

import jwt
from flask import current_app, g, request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.api.helpers import ApiError
from app.extensions import db
from app.models import Instructor, User

# Blueprints an instructor may GET. Everything else is coordinator-only.
INSTRUCTOR_READS = {"courses", "equipment", "timeslots", "schedules"}


@lru_cache(maxsize=2)
def _jwks(url):
    return jwt.PyJWKClient(url)     # fetches and caches the project's public keys


def _claims(token):
    cfg = current_app.config
    if cfg.get("SUPABASE_JWT_SECRET"):          # tests, and projects on a shared secret
        key, algorithms = cfg["SUPABASE_JWT_SECRET"], ["HS256"]
    elif cfg.get("SUPABASE_URL"):
        url = cfg["SUPABASE_URL"].rstrip("/") + "/auth/v1/.well-known/jwks.json"
        try:
            key = _jwks(url).get_signing_key_from_jwt(token).key
        except jwt.PyJWTError:
            raise ApiError("Your session is not valid. Sign in again.", 401)
        algorithms = ["ES256", "RS256"]
    else:
        raise ApiError("Login is not set up on the server.", 503,
                       ["Set SUPABASE_URL in .env."])
    try:
        return jwt.decode(token, key, algorithms=algorithms, audience="authenticated",
                          options={"require": ["sub", "exp"]})
    except jwt.PyJWTError:
        raise ApiError("Your session is not valid. Sign in again.", 401)


def _user_for(claims):
    """The account for this token; the first request of a new account creates it."""
    user = db.session.query(User).filter_by(auth_id=claims["sub"]).first()
    if user is None:
        # user_metadata is whatever the person typed at sign-up: profile only.
        meta = claims.get("user_metadata") or {}
        email = str(claims.get("email") or "").strip().lower()
        if not email:       # e.g. an anonymous Supabase sign-in
            raise ApiError("This sign-in has no email address.", 403)
        user = User(
            auth_id=claims["sub"], email=email, role="instructor",
            name=(str(meta.get("name") or "").strip() or email or "New user")[:120],
            phone=(str(meta.get("phone") or "").strip() or None),
        )
        match = email and db.session.query(Instructor).filter(
            func.lower(Instructor.email) == email, ~Instructor.user.has()).first()
        if match:
            user.claim_instructor_id = match.id
        db.session.add(user)
    if (user.role == "instructor" and user.instructor_id is None
            and user.claim_instructor_id is None):
        user.instructor = Instructor(name=user.name, email=user.email)
    if db.session.new or db.session.dirty:
        try:
            db.session.commit()
        except IntegrityError:      # two first requests at once: the other one won
            db.session.rollback()
            user = db.session.query(User).filter_by(auth_id=claims["sub"]).one()
    return user


def guard():
    """before_request for the whole app."""
    if (not request.path.startswith("/api/") or request.path == "/api/health"
            or request.path.startswith("/api/auth/")    # signing in: api/local_auth.py
            or request.method == "OPTIONS"):
        return
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError("Sign in first.", 401)
    user = g.user = _user_for(_claims(header[7:]))

    if user.role == "coordinator":
        return
    if request.blueprint == "me":
        if user.instructor_id or request.endpoint == "me.get_me":
            return
        raise ApiError("A coordinator has to confirm your account first.", 403)
    if (request.method == "GET" and request.blueprint in INSTRUCTOR_READS
            and user.instructor_id):
        return
    raise ApiError("Only academic coordinators can do this.", 403)
