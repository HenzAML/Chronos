"""Duplicate courses, several instructors per course, and what instructors do
for themselves: add or join courses, set availability and per-course preferences."""

import pytest

from app import duplicates

COURSE = {"expected_students": 30}


def new_course(client, code, name, expect=201, path="/api/courses", **extra):
    res = client.post(path, json={"code": code, "name": name, **COURSE, **extra})
    assert res.status_code == expect, res.get_json()
    return res.get_json()


# ---- duplicates -----------------------------------------------------------

@pytest.mark.parametrize("spelling", ["CSC499", "csc499", "CSC-499", "CSC 499", " csc_499 ", "Csc.499"])
def test_every_spelling_of_a_code_is_the_same_course(spelling):
    assert duplicates.code_key(spelling) == "CSC499"


@pytest.mark.parametrize("code", ["CSC-499", "csc 499", "CSC499"])
def test_same_code_in_another_spelling_is_refused(client, code):
    first = new_course(client, "CSC499", "Capstone Project")

    error = new_course(client, code, "Something Else Entirely", expect=409)["error"]

    assert error["code"] == "duplicate_course"
    assert "CSC499" in error["message"] and "Capstone Project" in error["message"]
    assert [c["id"] for c in error["courses"]] == [first["id"]]
    # Saying "create anyway" does not get around an exact match.
    new_course(client, code, "Something Else Entirely", expect=409, confirm_similar=True)
    assert len(client.get("/api/courses").get_json()) == 1


@pytest.mark.parametrize("code, name", [
    ("CS499", "Final Year Work"),               # same number, similar letters
    ("ENG900", "Capstone Projct"),              # typo in the name
    ("ENG900", "capstone   project"),           # same name, other spacing and case
])
def test_similar_course_warns_and_can_be_overruled(client, code, name):
    first = new_course(client, "CSC499", "Capstone Project")

    error = new_course(client, code, name, expect=409)["error"]

    assert error["code"] == "similar_course"
    assert [c["id"] for c in error["courses"]] == [first["id"]]
    assert error["details"] == ["CSC499 — Capstone Project"]

    created = new_course(client, code, name, confirm_similar=True)
    assert created["code"] == code


@pytest.mark.parametrize("code, name", [
    ("CSC498", "Software Engineering"),         # the neighbouring number
    ("MTH499", "Number Theory"),                # same number, another subject
    ("MTH101", "Capstone Project II"),          # same words, another number
])
def test_different_courses_do_not_warn(client, code, name):
    new_course(client, "CSC499", "Capstone Project")

    new_course(client, code, name)


def test_renaming_into_an_existing_code_is_refused(client):
    new_course(client, "CSC499", "Capstone Project")
    other = new_course(client, "MTH101", "Calculus I")

    res = client.patch(f"/api/courses/{other['id']}", json={"code": "csc-499"})
    assert res.status_code == 409
    assert res.get_json()["error"]["code"] == "duplicate_course"
    # Re-spelling its own code, or editing something else, is fine.
    assert client.patch(f"/api/courses/{other['id']}", json={"code": "MTH-101"}).status_code == 200
    assert client.patch(f"/api/courses/{other['id']}",
                        json={"expected_students": 50}).status_code == 200


def test_the_database_refuses_a_duplicate_that_slips_past_the_check(client, app):
    from sqlalchemy.exc import IntegrityError
    from app.extensions import db
    from app.models import Course

    new_course(client, "CSC499", "Capstone Project")
    db.session.add(Course(code="csc-499", name="Raced In", expected_students=10))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_similar_lookup_for_the_form(client):
    first = new_course(client, "CSC499", "Capstone Project")

    exact = client.get("/api/courses/similar?code=csc-499&name=x").get_json()
    near = client.get("/api/courses/similar?code=CS499&name=x").get_json()
    none = client.get("/api/courses/similar?code=MTH101&name=Calculus").get_json()

    assert exact["exact"]["id"] == first["id"] and exact["similar"] == []
    assert near["exact"] is None and [c["id"] for c in near["similar"]] == [first["id"]]
    assert none == {"exact": None, "similar": []}


# ---- several instructors --------------------------------------------------

def campus(client, hours=(9, 10)):
    slots = [client.post("/api/timeslots", json={"day": 0, "hour": h}).get_json()
             for h in hours]
    client.post("/api/rooms", json={"code": "R1", "capacity": 50})
    return slots


def test_course_with_two_instructors_is_scheduled_when_both_are_free(client):
    slots = campus(client)
    ids = [s["id"] for s in slots]
    a = client.post("/api/instructors", json={
        "name": "Dr. Anong", "availability_slot_ids": ids}).get_json()
    b = client.post("/api/instructors", json={
        "name": "Dr. Somchai", "availability_slot_ids": ids[1:]}).get_json()

    course = new_course(client, "CS101", "Programming", instructor_ids=[a["id"], b["id"]])

    assert course["instructor_ids"] == [a["id"], b["id"]]
    assert [i["name"] for i in course["instructors"]] == ["Dr. Anong", "Dr. Somchai"]
    s = client.post("/api/generate", json={}).get_json()
    [placed] = s["assignments"]
    assert placed["time_slot"]["hour"] == 10
    assert placed["course"]["instructor"] == "Dr. Anong, Dr. Somchai"
    # Both now count as teaching it: neither can be deleted.
    assert client.delete(f"/api/instructors/{b['id']}").status_code == 409


def test_coordinator_changes_instructors_and_their_preferences_survive(client):
    a = client.post("/api/instructors", json={"name": "Dr. Anong"}).get_json()
    b = client.post("/api/instructors", json={"name": "Dr. Somchai"}).get_json()
    course = new_course(client, "CS101", "Programming", instructors=[
        {"instructor_id": a["id"], "prefer_morning": True, "preferred_days": [0, 2]}])

    res = client.patch(f"/api/courses/{course['id']}",
                       json={"instructor_ids": [a["id"], b["id"]]})

    assert res.get_json()["instructors"] == [
        {"id": a["id"], "name": "Dr. Anong", "prefer_morning": True, "preferred_days": [0, 2]},
        {"id": b["id"], "name": "Dr. Somchai", "prefer_morning": False, "preferred_days": []},
    ]
    res = client.patch(f"/api/courses/{course['id']}", json={"instructor_ids": []})
    assert res.get_json()["instructors"] == []
    assert client.patch(f"/api/courses/{course['id']}",
                        json={"instructor_ids": [999]}).status_code == 404


def test_course_without_an_instructor_is_left_out_with_the_reason(client):
    campus(client)
    new_course(client, "CS101", "Programming")

    s = client.post("/api/generate", json={}).get_json()

    assert s["status"] == "partial"
    assert s["unscheduled"][0]["code"] == "no_instructor"


# ---- the instructor's own endpoints ---------------------------------------

def test_instructor_creates_a_course_and_teaches_it(client, login):
    somchai = login("somchai@test", name="Dr. Somchai")

    course = new_course(somchai, "CS101", "Programming", path="/api/me/courses",
                        session_type="lab", duration_hours=2)

    assert [i["name"] for i in course["instructors"]] == ["Dr. Somchai"]
    assert (course["session_type"], course["duration_hours"]) == ("lab", 2)
    assert [c["code"] for c in somchai.get("/api/me/courses").get_json()] == ["CS101"]
    # The coordinator sees it in the catalogue straight away.
    assert [c["code"] for c in client.get("/api/courses").get_json()] == ["CS101"]


def test_instructor_cannot_create_a_course_that_exists_but_can_join_it(client, login):
    anong = login("anong@test", name="Dr. Anong")
    somchai = login("somchai@test", name="Dr. Somchai")
    first = new_course(anong, "CSC499", "Capstone Project", path="/api/me/courses")

    error = new_course(somchai, "csc-499", "Capstone", expect=409,
                       path="/api/me/courses")["error"]
    assert error["code"] == "duplicate_course"
    assert error["courses"][0]["id"] == first["id"]

    res = somchai.post(f"/api/me/courses/{first['id']}/join")
    assert [i["name"] for i in res.get_json()["instructors"]] == ["Dr. Anong", "Dr. Somchai"]
    # Joining twice changes nothing.
    assert len(somchai.post(f"/api/me/courses/{first['id']}/join").get_json()["instructors"]) == 2
    assert len(client.get("/api/courses").get_json()) == 1


def test_instructor_similar_course_warning_applies_too(client, login):
    new_course(client, "CSC499", "Capstone Project")
    somchai = login("somchai@test")

    error = new_course(somchai, "CS499", "My Capstone", expect=409,
                       path="/api/me/courses")["error"]

    assert error["code"] == "similar_course"
    new_course(somchai, "CS499", "My Capstone", path="/api/me/courses", confirm_similar=True)


def test_instructor_leaves_a_course_but_cannot_delete_or_edit_others(client, login):
    anong = login("anong@test", name="Dr. Anong")
    somchai = login("somchai@test")
    course = new_course(anong, "CS101", "Programming", path="/api/me/courses")

    assert somchai.delete(f"/api/courses/{course['id']}").status_code == 403
    assert anong.delete(f"/api/courses/{course['id']}").status_code == 403
    assert somchai.patch(f"/api/courses/{course['id']}", json={"name": "X"}).status_code == 403
    assert somchai.delete(f"/api/me/courses/{course['id']}").status_code == 404   # not theirs

    assert anong.delete(f"/api/me/courses/{course['id']}").status_code == 204
    assert anong.get("/api/me/courses").get_json() == []
    [left] = client.get("/api/courses").get_json()
    assert left["code"] == "CS101" and left["instructors"] == []


def test_instructor_sets_availability(client, login):
    slots = campus(client)
    somchai = login("somchai@test")

    res = somchai.put("/api/me/availability", json={"slot_ids": [slots[0]["id"]]})

    assert res.get_json()["instructor"]["availability_slot_ids"] == [slots[0]["id"]]
    assert somchai.put("/api/me/availability", json={"slot_ids": [999]}).status_code == 422


def test_preferences_are_per_course_and_per_instructor(client, login):
    anong = login("anong@test", name="Dr. Anong")
    somchai = login("somchai@test", name="Dr. Somchai")
    one = new_course(anong, "CS101", "Programming", path="/api/me/courses")
    two = new_course(anong, "CS102", "Data Structures", path="/api/me/courses")
    somchai.post(f"/api/me/courses/{one['id']}/join")

    res = anong.put(f"/api/me/courses/{one['id']}/preferences",
                    json={"prefer_morning": True, "preferred_days": [4, 1, 1]})

    assert res.status_code == 200
    by_code = {c["code"]: c for c in anong.get("/api/me/courses").get_json()}
    assert by_code["CS101"]["instructors"] == [
        {"id": by_code["CS101"]["instructors"][0]["id"], "name": "Dr. Anong",
         "prefer_morning": True, "preferred_days": [1, 4]},
        {"id": by_code["CS101"]["instructors"][1]["id"], "name": "Dr. Somchai",
         "prefer_morning": False, "preferred_days": []},
    ]
    assert by_code["CS102"]["instructors"][0]["prefer_morning"] is False
    assert anong.put(f"/api/me/courses/{one['id']}/preferences",
                     json={"preferred_days": [9]}).status_code == 422
    assert somchai.put(f"/api/me/courses/{two['id']}/preferences",
                       json={"prefer_morning": True}).status_code == 404


def test_per_course_preference_decides_where_the_class_goes(client, login):
    # One room, 09:00 and 13:00. Mornings are wanted for CS102 only.
    slots = campus(client, hours=(9, 13))
    anong = login("anong@test")
    anong.put("/api/me/availability", json={"slot_ids": [s["id"] for s in slots]})
    new_course(anong, "CS101", "Programming", path="/api/me/courses")
    two = new_course(anong, "CS102", "Data Structures", path="/api/me/courses")
    anong.put(f"/api/me/courses/{two['id']}/preferences", json={"prefer_morning": True})

    s = client.post("/api/generate", json={}).get_json()

    hours = {a["course"]["code"]: a["time_slot"]["hour"] for a in s["assignments"]}
    assert hours == {"CS101": 13, "CS102": 9}
    assert s["soft_score"] == 0
