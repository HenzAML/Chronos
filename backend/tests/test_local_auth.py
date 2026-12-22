"""Chronos's own sign-in (app/api/local_auth.py), used when no Supabase project is set."""

import pytest


@pytest.fixture
def anon(app, client, monkeypatch):
    """A client that is not signed in, on a server without a Supabase project."""
    monkeypatch.setitem(app.config, "SUPABASE_URL", None)
    return app.test_client()


def signup(c, email="ada@test", password="secret1", **meta):
    return c.post("/api/auth/v1/signup",
                  json={"email": email, "password": password, "data": meta})


def login(c, email="ada@test", password="secret1"):
    return c.post("/api/auth/v1/token?grant_type=password",
                  json={"email": email, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_signup_then_token_works_on_the_api(anon):
    r = signup(anon, name="Ada Lovelace", phone="081")
    assert r.status_code == 200
    me = anon.get("/api/me", headers=bearer(r.json["access_token"]))
    assert me.status_code == 200
    assert (me.json["email"], me.json["name"], me.json["role"]) == (
        "ada@test", "Ada Lovelace", "instructor")


def test_signup_refuses_duplicates_and_weak_passwords(anon):
    assert signup(anon).status_code == 200
    again = signup(anon, email=" ADA@Test ")
    assert (again.status_code, again.json["msg"]) == (422, "User already registered")
    assert signup(anon, email="b@test", password="12345").status_code == 422
    assert signup(anon, email="not-an-email").status_code == 422


def test_login_checks_the_password(anon):
    signup(anon)
    assert login(anon, email="ADA@test").status_code == 200
    wrong, unknown = login(anon, password="secret2"), login(anon, email="nobody@test")
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json["msg"] == unknown.json["msg"]     # does not say which was wrong


def test_refresh_token_renews_but_is_not_an_access_token(anon):
    refresh = signup(anon).json["refresh_token"]
    r = anon.post("/api/auth/v1/token?grant_type=refresh_token",
                  json={"refresh_token": refresh})
    assert r.status_code == 200
    assert anon.get("/api/me", headers=bearer(r.json["access_token"])).status_code == 200
    assert anon.get("/api/me", headers=bearer(refresh)).status_code == 401
    bad = anon.post("/api/auth/v1/token?grant_type=refresh_token",
                    json={"refresh_token": r.json["access_token"]})
    assert bad.status_code == 400


def test_switched_off_when_supabase_is_configured(anon, app, monkeypatch):
    monkeypatch.setitem(app.config, "SUPABASE_URL", "https://example.supabase.co")
    assert signup(anon).status_code == 404
    assert login(anon).status_code == 404
