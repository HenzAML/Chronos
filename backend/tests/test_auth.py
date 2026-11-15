"""Login and roles: who may call what."""

from tests.conftest import token


def test_no_token_is_rejected(app, client):
    anonymous = app.test_client()

    assert anonymous.get("/api/courses").status_code == 401
    assert anonymous.get("/api/me").status_code == 401
    assert anonymous.get("/api/health").status_code == 200


def test_a_forged_token_is_rejected(app, client):
    forged = app.test_client()
    forged.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + token("x@test")[:-3] + "abc"

    res = forged.get("/api/me")

    assert res.status_code == 401
    assert "sign in" in res.get_json()["error"]["message"].lower()


def test_first_request_registers_an_instructor(client, login):
    somchai = login("Somchai@Test", name="Dr. Somchai", phone="081 234 5678")

    me = somchai.get("/api/me").get_json()

    assert (me["email"], me["name"], me["phone"], me["role"]) == (
        "somchai@test", "Dr. Somchai", "081 234 5678", "instructor")
    assert me["claim"] is None
    assert me["instructor"]["name"] == "Dr. Somchai"
    # The coordinator sees the new record; a second request does not make another.
    somchai.get("/api/me")
    names = [i["name"] for i in client.get("/api/instructors").get_json()]
    assert names == ["Dr. Somchai"]


def test_instructor_can_read_but_not_manage(client, login):
    somchai = login("somchai@test")

    for path in ("/api/courses", "/api/equipment", "/api/timeslots", "/api/schedules"):
        assert somchai.get(path).status_code == 200, path
    for path in ("/api/instructors", "/api/rooms", "/api/constraints", "/api/users"):
        assert somchai.get(path).status_code == 403, path
    res = somchai.post("/api/rooms", json={"code": "R1", "capacity": 10})
    assert res.status_code == 403
    assert "coordinator" in res.get_json()["error"]["message"].lower()
    assert somchai.post("/api/generate", json={}).status_code == 403
    assert client.get("/api/rooms").get_json() == []


def test_profile_edit_updates_the_instructor_record(client, login):
    somchai = login("somchai@test", name="Somchai")

    res = somchai.patch("/api/me", json={"name": "Dr. Somchai P.", "phone": "02 470 8000"})

    assert res.status_code == 200
    me = somchai.get("/api/me").get_json()
    assert (me["name"], me["phone"], me["instructor"]["name"]) == (
        "Dr. Somchai P.", "02 470 8000", "Dr. Somchai P.")
    assert somchai.patch("/api/me", json={"name": " "}).status_code == 422


def test_matching_email_waits_for_a_coordinator_then_links(client, login):
    record = client.post("/api/instructors", json={
        "name": "Dr. Anong", "email": "Anong@test"}).get_json()
    anong = login("anong@test", name="Anong")

    me = anong.get("/api/me").get_json()
    assert me["instructor"] is None
    assert me["claim"] == {"instructor_id": record["id"], "name": "Dr. Anong"}
    assert anong.get("/api/courses").status_code == 403      # nothing until confirmed
    assert anong.patch("/api/me", json={"name": "X"}).status_code == 403

    [user] = [u for u in client.get("/api/users").get_json() if u["email"] == "anong@test"]
    res = client.post(f"/api/users/{user['id']}/claim", json={"approve": True})

    assert res.status_code == 200
    me = anong.get("/api/me").get_json()
    assert me["claim"] is None and me["instructor"]["id"] == record["id"]
    assert len(client.get("/api/instructors").get_json()) == 1
    assert anong.get("/api/courses").status_code == 200


def test_rejected_claim_gets_a_fresh_record(client, login):
    record = client.post("/api/instructors", json={
        "name": "Dr. Anong", "email": "anong@test"}).get_json()
    imposter = login("anong@test", name="Someone Else")
    user = imposter.get("/api/me").get_json()

    client.post(f"/api/users/{user['id']}/claim", json={"approve": False})

    me = imposter.get("/api/me").get_json()
    assert me["claim"] is None
    assert me["instructor"]["id"] != record["id"]
    assert me["instructor"]["name"] == "Someone Else"
    # No claim left to decide.
    assert client.post(f"/api/users/{user['id']}/claim",
                       json={"approve": True}).status_code == 409


def test_coordinator_promotes_a_user_but_not_themself(client, login):
    somchai = login("somchai@test")
    user = somchai.get("/api/me").get_json()
    assert somchai.get("/api/rooms").status_code == 403

    res = client.patch(f"/api/users/{user['id']}", json={"role": "coordinator"})

    assert res.get_json()["role"] == "coordinator"
    assert somchai.get("/api/rooms").status_code == 200
    assert client.patch(f"/api/users/{user['id']}", json={"role": "boss"}).status_code == 422
    me = client.get("/api/me").get_json()
    assert me["role"] == "coordinator" and me["instructor"] is None
    res = client.patch(f"/api/users/{me['id']}", json={"role": "instructor"})
    assert res.status_code == 409
