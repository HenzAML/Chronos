"""The fixing agent. The language model is scripted: these tests cover what the
server does with its tool calls, and that the model cannot step outside them."""

import json

import pytest

from app import ai
from tests.test_api import add_course, post


def call(name, **args):
    return {"id": f"call-{name}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


@pytest.fixture
def model(monkeypatch):
    """model(turn, turn, ...): each turn is a list of tool calls, or a text.
    Returns the list of message lists the server sent, one per turn."""
    def script(*turns):
        turns, seen = list(turns), []

        def chat(messages, tools=None, **extra):
            seen.append(json.loads(json.dumps(messages)))
            turn = turns.pop(0)
            if isinstance(turn, str):
                return {"role": "assistant", "content": turn}
            return {"role": "assistant", "content": None, "tool_calls": turn}

        monkeypatch.setattr(ai, "chat", chat)
        return seen
    return script


@pytest.fixture
def campus(client):
    """Mon 9, 10, 11; one room; Dr. A free at 9 only, with two one-hour courses:
    one of them cannot be placed until Dr. A opens another hour."""
    slots = [post(client, "/timeslots", {"day": 0, "hour": h}) for h in (9, 10, 11)]
    teacher = post(client, "/instructors", {
        "name": "Dr. A", "availability_slot_ids": [slots[0]["id"]]})
    post(client, "/rooms", {"code": "R1", "capacity": 50})
    add_course(client, "CS101", teacher)
    add_course(client, "CS102", teacher)
    return slots, teacher


def open_slots(teacher, slots):
    return {"type": "add_availability", "instructor_id": teacher["id"],
            "slot_ids": [s["id"] for s in slots]}


def test_plan_reports_solver_numbers_and_asks_only_for_the_slots_used(client, campus, model):
    slots, teacher = campus
    wide = open_slots(teacher, slots)       # the model asks for the whole morning
    seen = model([call("try_changes", changes=[wide])],
                 [call("submit_plan", changes=[wide], explanation="Open the morning.")])

    plan = post(client, "/agent/plan", {}, expect=200)

    assert (plan["before"]["placed"], plan["after"]["placed"]) == (1, 2)
    assert plan["explanation"] == "Open the morning."
    assert plan["left_out"] == []
    # One extra hour is enough, so one is asked for - not the two the model wanted.
    [change] = plan["changes"]
    assert len(change["slot_ids"]) == 1 and change["slot_ids"][0] != slots[0]["id"]
    assert change["label"].startswith("Make Dr. A also available Mon 1")
    assert plan["steps"] == [{"placed": 2, "classes": 2, "soft_score": 0, "changes": [
        "Make Dr. A also available Mon 10:00-12:00"]}]

    # The model was told what is left out, and got the solver's answer to its try.
    context = json.loads(seen[0][1]["content"])
    assert [u["reason"] for u in context["left_out"]] == ["instructor_contention"]
    assert context["left_out"][0]["instructors"][0]["available_slot_ids"] == [slots[0]["id"]]
    assert json.loads(seen[1][-1]["content"])["placed"] == 2
    # Nothing was saved.
    assert client.get("/api/schedules").get_json() == []
    assert len(client.get(f"/api/instructors/{teacher['id']}").get_json()
               ["availability_slot_ids"]) == 1


def test_coordinator_instructions_reach_the_model(client, campus, model):
    seen = model("Nothing can be done within those limits.")

    plan = post(client, "/agent/plan", {"instructions": ["Do not touch Dr. A"]}, expect=200)

    assert json.loads(seen[0][1]["content"])["coordinator_instructions"] == ["Do not touch Dr. A"]
    assert plan["changes"] == [] and plan["after"]["placed"] == 1
    assert plan["explanation"] == "Nothing can be done within those limits."


def test_a_change_outside_the_allowed_kinds_goes_back_to_the_model_as_an_error(
        client, campus, model):
    slots, teacher = campus
    seen = model(
        [call("try_changes", changes=[{"type": "delete_course", "course_id": 1}])],
        [call("try_changes", changes=[{"type": "add_availability", "instructor_id": 999,
                                       "slot_ids": [slots[1]["id"]]}])],
        [call("submit_plan", changes=[{"type": "set_weight", "name": "w9", "value": 1}],
              explanation="x")],
        "I give up.")

    plan = post(client, "/agent/plan", {}, expect=200)

    errors = [json.loads(turn[-1]["content"])["error"] for turn in seen[1:]]
    assert "add_availability, set_weight or set_rule_weight" in errors[0]
    assert errors[1] == "No instructor with id 999."
    assert "'name' must be one of" in errors[2]
    assert plan["changes"] == [] and plan["steps"] == []


def test_model_that_never_submits_gets_its_best_try_used(client, campus, model):
    slots, teacher = campus
    model(*[[call("try_changes", changes=[open_slots(teacher, slots[:2])])]] * 8)

    plan = post(client, "/agent/plan", {}, expect=200)

    assert plan["after"]["placed"] == 2 and len(plan["changes"]) == 1


def test_plan_without_ai_says_so_and_nothing_left_out_needs_no_ai(client, campus, app,
                                                                 monkeypatch):
    slots, teacher = campus
    app.config["OPENROUTER_API_KEY"] = None     # ai.chat raises without a key
    res = client.post("/api/agent/plan", json={})
    assert res.status_code == 503
    assert "OPENROUTER_API_KEY" in res.get_json()["error"]["details"][0]

    client.put(f"/api/instructors/{teacher['id']}/availability",
               json={"slot_ids": [s["id"] for s in slots]})
    plan = post(client, "/agent/plan", {}, expect=200)
    assert plan["explanation"] == "Every class is already placed."


def test_trial_shows_the_timetable_without_changing_the_data(client, campus):
    slots, teacher = campus
    changes = [open_slots(teacher, slots[1:2])]

    trial = post(client, "/agent/trial", {"changes": changes}, expect=200)

    assert trial["name"] == "Trial: AI plan (not applied)"
    assert (trial["assignment_count"], trial["unscheduled_count"]) == (2, 0)
    saved = client.get(f"/api/instructors/{teacher['id']}").get_json()
    assert saved["availability_slot_ids"] == [slots[0]["id"]]
    # A second trial replaces the first.
    post(client, "/agent/trial", {"changes": changes}, expect=200)
    assert len(client.get("/api/schedules").get_json()) == 1


def test_apply_saves_the_changes_and_generates_the_real_timetable(client, campus):
    slots, teacher = campus
    rule = post(client, "/rules", {"name": "Not at 9", "kind": "forbid_times", "hard": False,
                                   "slot_ids": [slots[0]["id"]]})
    changes = [open_slots(teacher, slots[1:2]),
               {"type": "set_weight", "name": "w1_morning", "value": 3},
               {"type": "set_rule_weight", "rule_id": rule["id"], "value": 0}]
    post(client, "/agent/trial", {"changes": changes}, expect=200)

    done = post(client, "/agent/apply", {"changes": changes}, expect=200)

    assert (done["name"], done["status"], done["assignment_count"]) == (
        "After AI plan", "optimal", 2)
    assert done["soft_score"] == 0          # the rule's weight is 0 now
    assert sorted(client.get(f"/api/instructors/{teacher['id']}").get_json()
                  ["availability_slot_ids"]) == [slots[0]["id"], slots[1]["id"]]
    assert client.get("/api/constraints").get_json()["w1_morning"] == 3
    assert client.get("/api/rules").get_json()[0]["weight"] == 0
    # The trial is gone; the real timetable is the only one.
    assert [s["name"] for s in client.get("/api/schedules").get_json()] == ["After AI plan"]


@pytest.mark.parametrize("change, problem", [
    ({"type": "set_weight", "name": "w1_morning", "value": 101}, "0 to 100"),
    ({"type": "set_rule_weight", "rule_id": 1, "value": 5}, "No soft rule with id 1"),
    ({"type": "add_availability", "instructor_id": 1, "slot_ids": [999]}, "'slot_ids'"),
    ({"type": "disable_h2"}, "'type'"),
])
def test_apply_refuses_changes_the_agent_is_not_allowed_to_make(client, campus, change, problem):
    slots, _ = campus
    post(client, "/rules", {"name": "Hard one", "kind": "forbid_times",   # id 1, hard
                            "slot_ids": [slots[2]["id"]]})

    for path in ("/api/agent/apply", "/api/agent/trial"):
        res = client.post(path, json={"changes": [change]})
        assert res.status_code == 422, res.get_json()
        assert problem in res.get_json()["error"]["details"][0]
    assert client.get("/api/schedules").get_json() == []


def test_instructors_cannot_use_the_agent(client, campus, login):
    teacher = login("teacher@test")
    for path in ("plan", "trial", "apply"):
        assert teacher.post(f"/api/agent/{path}", json={"changes": []}).status_code == 403
