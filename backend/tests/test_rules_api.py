"""Coordinators' own rules over HTTP: saving, validation, roles, the check."""

import json

import pytest

from app import ai
from tests.test_api import add_course, post, setup_campus


@pytest.fixture(autouse=True)
def no_ai(app):
    """No test may call OpenRouter, whatever is in .env."""
    app.config["OPENROUTER_API_KEY"] = None


def forbid(slots, **extra):
    return {"name": "No early classes", "kind": "forbid_times",
            "slot_ids": [s["id"] for s in slots], **extra}


def test_rule_is_saved_listed_edited_switched_off_and_deleted(client):
    slots, teacher = setup_campus(client)
    course = add_course(client, "CS101", teacher)

    rule = post(client, "/rules", forbid(slots[:1], target="course", ids=[course["id"]]))
    assert (rule["hard"], rule["weight"], rule["enabled"]) == (True, 5, True)
    assert rule["labels"] == ["CS101"]
    assert [r["id"] for r in client.get("/api/rules").get_json()] == [rule["id"]]

    off = client.patch(f"/api/rules/{rule['id']}", json={"enabled": False}).get_json()
    assert off["enabled"] is False and off["name"] == "No early classes"

    edited = client.patch(f"/api/rules/{rule['id']}", json=forbid(
        slots[:2], name="Later", hard=False, weight=9)).get_json()
    assert (edited["name"], edited["hard"], edited["weight"], edited["target"]) == (
        "Later", False, 9, "all")
    assert edited["enabled"] is False       # an edit keeps the switch

    assert client.delete(f"/api/rules/{rule['id']}").status_code == 204
    assert client.get("/api/rules").get_json() == []


@pytest.mark.parametrize("change, problem", [
    ({"name": " "}, "'name'"),
    ({"kind": "anything"}, "'kind'"),
    ({"slot_ids": []}, "'slot_ids'"),
    ({"slot_ids": [999]}, "no timeslot with id 999"),
    ({"target": "course"}, "'ids'"),
    ({"target": "course", "ids": [999]}, "no course with id 999"),
    ({"target": "session_type", "ids": ["party"]}, "session types"),
    ({"weight": 101}, "'weight'"),
    ({"kind": "different_days", "ids": [1]}, "at least 2"),
])
def test_bad_rule_is_refused_with_the_field_named(client, change, problem):
    slots, teacher = setup_campus(client)
    add_course(client, "CS101", teacher)

    res = client.post("/api/rules", json={**forbid(slots[:1]), **change})

    assert res.status_code == 422, res.get_json()
    assert problem in " ".join(res.get_json()["error"]["details"])
    assert client.get("/api/rules").get_json() == []


def test_instructors_cannot_read_or_change_rules(client, login):
    slots, _ = setup_campus(client)
    teacher = login("teacher@test")

    assert teacher.get("/api/rules").status_code == 403
    assert teacher.post("/api/rules", json=forbid(slots)).status_code == 403
    assert teacher.post("/api/rules/check", json=forbid(slots)).status_code == 403


def test_generate_follows_a_saved_rule_and_ignores_one_switched_off(client):
    slots, teacher = setup_campus(client)       # Mon 9, 10, 11
    add_course(client, "CS101", teacher, prefer_morning=True)
    rule = post(client, "/rules", forbid(slots[:2]))

    s = post(client, "/generate", {}, expect=200)
    assert [a["time_slot"]["hour"] for a in s["assignments"]] == [11]

    post(client, "/rules", forbid(slots[2:], name="No 11:00"))     # now nothing is left
    s = post(client, "/generate", {}, expect=200)
    assert s["status"] == "partial"
    assert s["unscheduled"][0]["code"] == "rule"
    fixes = post(client, f"/schedules/{s['id']}/suggestions", {}, expect=200)
    assert {f["kind"] for f in fixes} == {"drop_rule"}

    client.patch(f"/api/rules/{rule['id']}", json={"enabled": False})
    s = post(client, "/generate", {}, expect=200)
    assert s["status"] == "optimal"


def test_check_says_a_hard_rule_would_leave_a_class_out_and_saves_nothing(client):
    slots, teacher = setup_campus(client)
    add_course(client, "CS101", teacher)

    out = post(client, "/rules/check", forbid(slots), expect=200)

    assert out["verdict"] == "blocks"
    assert (out["before"]["placed"], out["after"]["placed"]) == (1, 0)
    assert [(x["course_code"], x["code"]) for x in out["lost"]] == [("CS101", "rule")]
    assert "1 more class cannot be placed" in out["summary"]
    assert out["certain"] is True and out["advice"] is None
    assert client.get("/api/rules").get_json() == []
    assert client.get("/api/schedules").get_json() == []


def test_check_verdicts_ok_partly_and_no_effect(client):
    slots, teacher = setup_campus(client)
    add_course(client, "CS101", teacher)
    other = post(client, "/instructors", {"name": "Dr. Idle"})

    ok = post(client, "/rules/check", forbid(slots[:1]), expect=200)
    assert (ok["verdict"], ok["applies_to"], ok["broken"]) == ("ok", 1, 0)

    partly = post(client, "/rules/check", forbid(slots, hard=False), expect=200)
    assert (partly["verdict"], partly["broken"], partly["lost"]) == ("partly", 1, [])
    assert partly["after"]["soft_score"] == 5

    nothing = post(client, "/rules/check", forbid(
        slots, target="instructor", ids=[other["id"]]), expect=200)
    assert (nothing["verdict"], nothing["applies_to"]) == ("no_effect", 0)


def test_check_of_an_edit_replaces_the_saved_rule(client):
    slots, teacher = setup_campus(client)
    add_course(client, "CS101", teacher)
    rule = post(client, "/rules", forbid(slots))    # saved: blocks everything

    # Editing it down to one slot: compared against "without this rule", not on top of it.
    out = post(client, "/rules/check", {**forbid(slots[:1]), "id": rule["id"]}, expect=200)

    assert out["verdict"] == "ok"
    assert (out["before"]["placed"], out["after"]["placed"]) == (1, 1)


def test_check_with_no_data_says_so(client):
    post(client, "/timeslots", {"day": 0, "hour": 9})
    res = client.post("/api/rules/check", json={
        "name": "x", "kind": "forbid_times", "slot_ids": [1]})
    assert res.status_code == 409
    assert "no courses" in res.get_json()["error"]["details"][0]


def test_check_passes_the_solver_facts_to_the_ai_and_returns_its_words(client, app, monkeypatch):
    slots, teacher = setup_campus(client)
    add_course(client, "CS101", teacher)
    app.config["OPENROUTER_API_KEY"] = "test-key"
    sent = {}

    class Answer:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(
            {"choices": [{"message": {"content": " Make it a preference. "}}]}).encode()

    def fake_urlopen(request, timeout):
        sent.update(json.loads(request.data), auth=request.get_header("Authorization"))
        return Answer()

    monkeypatch.setattr(ai.urllib.request, "urlopen", fake_urlopen)
    out = post(client, "/rules/check", forbid(slots), expect=200)

    assert out["advice"] == "Make it a preference."
    assert sent["auth"] == "Bearer test-key"
    facts = json.loads(sent["messages"][1]["content"])
    assert facts["verdict"] == "blocks" and facts["lost"][0]["course_code"] == "CS101"
    assert facts["rule"]["time_slots"] == ["Mon 09:00", "Mon 10:00", "Mon 11:00"]


def test_check_still_answers_when_the_ai_call_fails(client, app, monkeypatch):
    slots, teacher = setup_campus(client)
    add_course(client, "CS101", teacher)
    app.config["OPENROUTER_API_KEY"] = "test-key"

    def broken(request, timeout):
        raise OSError("no network")

    monkeypatch.setattr(ai.urllib.request, "urlopen", broken)
    out = post(client, "/rules/check", forbid(slots[:1]), expect=200)

    assert out["verdict"] == "ok" and out["advice"] is None
