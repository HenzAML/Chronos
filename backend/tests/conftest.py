"""API tests run against a real Postgres database (the models use ARRAY).

Uses TEST_DATABASE_URL, or chronos_test on the local Docker Postgres.
The database is created on first use and emptied before every test.
"""

import os
import time

import jwt
import psycopg2
import pytest
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))


SECRET = "test-secret-long-enough-for-hs256-0123456789"


def token(email, name=None, phone=None):
    """An access token shaped like the ones Supabase Auth issues."""
    return jwt.encode({
        "sub": f"auth-{email}", "email": email, "aud": "authenticated",
        "exp": int(time.time()) + 3600,
        "user_metadata": {"name": name or email.split("@")[0], "phone": phone},
    }, SECRET, "HS256")


def _test_url():
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return make_url(explicit)
    # Never derived from DATABASE_URL: that may be a hosted database (Supabase).
    return make_url("postgresql://chronos:chronos@localhost:5432/chronos_test")


@pytest.fixture(scope="session")
def app():
    from app import create_app
    from app.extensions import db

    url = _test_url()
    try:
        admin = psycopg2.connect(
            host=url.host, port=url.port or 5432, user=url.username,
            password=url.password, dbname="postgres", connect_timeout=5)
    except psycopg2.OperationalError as e:
        pytest.skip(f"Postgres not reachable, API tests skipped: {e}")
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (url.database,))
        if not cur.fetchone():
            cur.execute(f'CREATE DATABASE "{url.database}"')
    admin.close()

    app = create_app(url.render_as_string(hide_password=False))
    app.config["SUPABASE_JWT_SECRET"] = SECRET
    with app.app_context():
        db.drop_all()
        db.create_all()
        yield app


@pytest.fixture
def client(app):
    from app.extensions import db

    db.session.remove()
    tables = ", ".join(f'"{t.name}"' for t in db.metadata.sorted_tables)
    db.session.execute(db.text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    # Every test starts with one coordinator; `client` is signed in as them.
    from app.models import User
    db.session.add(User(auth_id="auth-coordinator@test", email="coordinator@test",
                        name="Coordinator", role="coordinator"))
    db.session.commit()
    return _client(app, "coordinator@test")


def _client(app, email, name=None, phone=None):
    c = app.test_client()
    c.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + token(email, name, phone)
    return c


@pytest.fixture
def login(app, client):
    """login(email, name=, phone=) -> a client signed in as that account."""
    return lambda email, name=None, phone=None: _client(app, email, name, phone)
