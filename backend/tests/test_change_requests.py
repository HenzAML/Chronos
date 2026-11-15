"""An instructor's edit of a course waits for a coordinator."""

import pytest


@pytest.fixture
def taught(client, login):
    """(Dr. Anong's client, her course CS101 with a projector preferred)."""
    client.post("/api/equipment", json={"code": "projector", "name": "Projector"})
    client.post("/api/equipment", json={"code": "lab_bench", "name": "Lab Benches"})
    anong = login("anong@test", name="Dr. Anong")
    res = anong.post("/api/me/courses", json={
        "code": "CS101", "name": "Programming", "expected_students": 30,
        "equipment_requirements": [{"equipment_id": 1, "is_essential": False}]})
    assert res.status_code == 201, res.get_json()
    return anong, res.get_json()


def course_now(client, course):
    return client.get(f"/api/courses/{course['id']}").get_json()


def test_edit_changes_nothing_until_a_coordinator_approves(client, taught):
    anong, course = taught

    res = anong.patch(f"/api/me/courses/{course['id']}", json={
        "name": "Programming", "expected_students": 80, "duration_hours": 2})

    assert res.status_code == 201
    assert course_now(client, course)["expected_students"] == 30
    [mine] = anong.get("/api/me/courses").get_json()
    assert mine["pending_request"]["id"] == res.get_json()["id"]

    [waiting] = client.get("/api/change-requests").get_json()
    assert waiting["course"]["code"] == "CS101"
    assert waiting["requested_by"]["name"] == "Dr. Anong"
    # Only what differs, old value next to new.
    assert waiting["changes"] == [
        {"field": "expected_students", "label": "Expected students", "from": 30, "to": 80},
        {"field": "duration_hours", "label": "Class length (hours)", "from": 1, "to": 2},
    ]

    res = client.post(f"/api/change-requests/{waiting['id']}/approve")

    assert res.status_code == 200 and res.get_json()["status"] == "approved"
    after = course_now(client, course)
    assert (after["expected_students"], after["duration_hours"]) == (80, 2)
    assert client.get("/api/change-requests").get_json() == []
    assert anong.get("/api/me/courses").get_json()[0]["pending_request"] is None


def test_rejected_edit_leaves_the_course_alone(client, taught):
    anong, course = taught
    req = anong.patch(f"/api/me/courses/{course['id']}", json={"name": "Coding"}).get_json()

    res = client.post(f"/api/change-requests/{req['id']}/reject")

    assert res.get_json()["status"] == "rejected"
    assert course_now(client, course)["name"] == "Programming"
    assert client.get("/api/change-requests").get_json() == []
    assert [r["status"] for r in client.get("/api/change-requests?status=all").get_json()] == ["rejected"]
    # Decided once.
    assert client.post(f"/api/change-requests/{req['id']}/approve").status_code == 409
    assert client.post("/api/change-requests/999/approve").status_code == 404


def test_equipment_edit_is_shown_by_name(client, taught):
    anong, course = taught

    anong.patch(f"/api/me/courses/{course['id']}", json={"equipment_requirements": [
        {"equipment_id": 1, "is_essential": True}, {"equipment_id": 2, "is_essential": False}]})

    [waiting] = client.get("/api/change-requests").get_json()
    assert waiting["changes"] == [{
        "field": "equipment_requirements", "label": "Equipment (* = essential)",
        "from": "Projector", "to": "Lab Benches, Projector *"}]
    client.post(f"/api/change-requests/{waiting['id']}/approve")
    assert [(r["name"], r["is_essential"])
            for r in course_now(client, course)["equipment_requirements"]] == [
        ("Lab Benches", False), ("Projector", True)]


def test_a_new_request_replaces_the_earlier_one(client, taught):
    anong, course = taught
    anong.patch(f"/api/me/courses/{course['id']}", json={"expected_students": 50})
    anong.patch(f"/api/me/courses/{course['id']}", json={"expected_students": 60})

    [waiting] = client.get("/api/change-requests").get_json()

    assert waiting["changes"][0]["to"] == 60


@pytest.mark.parametrize("edit, status", [
    ({"classes_per_week": 0}, 422),
    ({"session_type": "party"}, 422),
    ({"name": " "}, 422),
    ({"equipment_requirements": [{"equipment_id": 99}]}, 422),
    ({"expected_students": 30, "name": "Programming"}, 422),      # nothing differs
    ({"code": "mth-101"}, 409),                                   # another course's code
])
def test_an_edit_that_could_not_be_applied_is_refused_at_once(client, taught, edit, status):
    anong, course = taught
    client.post("/api/courses", json={"code": "MTH101", "name": "Calculus I",
                                      "expected_students": 40})

    res = anong.patch(f"/api/me/courses/{course['id']}", json=edit)

    assert res.status_code == status, res.get_json()
    assert client.get("/api/change-requests").get_json() == []
    assert course_now(client, course)["equipment_requirements"][0]["name"] == "Projector"


def test_a_code_taken_while_the_request_waited_is_refused_on_approval(client, taught):
    anong, course = taught
    req = anong.patch(f"/api/me/courses/{course['id']}", json={"code": "CS-201"}).get_json()
    client.post("/api/courses", json={"code": "CS201", "name": "Algorithms",
                                      "expected_students": 40})

    res = client.post(f"/api/change-requests/{req['id']}/approve")

    assert res.status_code == 409
    assert res.get_json()["error"]["code"] == "duplicate_course"
    assert course_now(client, course)["code"] == "CS101"
    assert len(client.get("/api/change-requests").get_json()) == 1     # still waiting


def test_only_those_who_teach_a_course_ask_and_only_coordinators_decide(client, taught, login):
    anong, course = taught
    somchai = login("somchai@test")

    assert somchai.patch(f"/api/me/courses/{course['id']}",
                         json={"name": "Mine now"}).status_code == 404
    req = anong.patch(f"/api/me/courses/{course['id']}", json={"name": "Coding"}).get_json()
    assert anong.get("/api/change-requests").status_code == 403
    assert anong.post(f"/api/change-requests/{req['id']}/approve").status_code == 403
    # Instructors cannot edit directly, and cannot delete at all.
    assert anong.patch(f"/api/courses/{course['id']}", json={"name": "Coding"}).status_code == 403
    assert anong.delete(f"/api/courses/{course['id']}").status_code == 403
    assert course_now(client, course)["name"] == "Programming"
