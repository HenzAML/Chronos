"""Coordinators' own constraints, and the check that says what a rule would do.

Coordinator only: this blueprint is not in auth.INSTRUCTOR_READS.
"""

from dataclasses import replace

from flask import Blueprint, jsonify

from app import ai
from app.api.helpers import ApiError, as_bool, as_int, body, commit, get_or_404, require
from app.extensions import db
from app.models import (
    RULE_KINDS, RULE_TARGETS, SESSION_TYPES, ConstraintConfig, Course, Instructor, Room,
    Rule, TimeSlot,
)
from app.solver import solve
from app.solver.problem import SET_KINDS, Toggles, Weights, load_problem, rule_from_row

bp = Blueprint("rules", __name__, url_prefix="/api/rules")

CHECK_SECONDS = 15      # per solve; the check solves twice
TARGET_MODELS = {"course": Course, "instructor": Instructor, "room": Room}


def _id_list(data, field, minimum=1):
    value = data.get(field)
    if (not isinstance(value, list) or len(set(map(str, value))) < minimum
            or any(isinstance(v, bool) or not isinstance(v, (int, str)) for v in value)):
        raise ApiError("Invalid value.", 422,
                       [f"'{field}' must be a list of at least {minimum}."])
    return list(dict.fromkeys(value))


def _existing(model, ids, field):
    if not all(isinstance(i, int) for i in ids):
        raise ApiError("Invalid value.", 422, [f"'{field}' must be a list of ids."])
    found = {i for (i,) in db.session.query(model.id).filter(model.id.in_(ids))}
    missing = [i for i in ids if i not in found]
    if missing:
        raise ApiError("Invalid value.", 422,
                       [f"'{field}': no {model.__name__.lower()} with id {missing[0]}."])
    return ids


def apply(rule, data):
    """Copy a full rule from request data onto the row, validated."""
    require(data, "name", "kind")
    name = str(data["name"]).strip()
    if not name or len(name) > 120:
        raise ApiError("Invalid value.", 422, ["'name' must be 1 to 120 characters."])
    kind = data["kind"]
    if kind not in RULE_KINDS:
        raise ApiError("Invalid value.", 422,
                       [f"'kind' must be one of: {', '.join(RULE_KINDS)}."])
    rule.name, rule.kind = name, kind
    rule.hard = as_bool(data, "hard") is not False        # left out: a hard rule
    weight = as_int(data, "weight", minimum=0)
    rule.weight = 5 if weight is None else weight
    if rule.weight > 100:
        raise ApiError("Invalid value.", 422, ["'weight' must be 100 or less."])
    enabled = as_bool(data, "enabled")
    if enabled is not None or rule.enabled is None:
        rule.enabled = enabled is not False

    if kind in SET_KINDS:
        rule.target, rule.slot_ids = "course", []
        rule.ids = _existing(Course, _id_list(data, "ids", minimum=2), "ids")
        return
    target = data.get("target", "all")
    if target not in RULE_TARGETS:
        raise ApiError("Invalid value.", 422,
                       [f"'target' must be one of: {', '.join(RULE_TARGETS)}."])
    rule.target = target
    if target == "all":
        rule.ids = []
    elif target == "session_type":
        rule.ids = _id_list(data, "ids")
        if not set(rule.ids) <= set(SESSION_TYPES):
            raise ApiError("Invalid value.", 422,
                           [f"'ids' must be session types: {', '.join(SESSION_TYPES)}."])
    else:
        rule.ids = _existing(TARGET_MODELS[target], _id_list(data, "ids"), "ids")
    rule.slot_ids = _existing(TimeSlot, _id_list(data, "slot_ids"), "slot_ids")


def _names():
    """target -> {id: display name}, to show a rule without a query per rule."""
    return {
        "course": dict(db.session.query(Course.id, Course.code)),
        "instructor": dict(db.session.query(Instructor.id, Instructor.name)),
        "room": dict(db.session.query(Room.id, Room.code)),
    }


def rule_json(r, names=None):
    names = names or _names()
    known = names.get(r.target)
    return {
        "id": r.id, "name": r.name, "kind": r.kind, "hard": r.hard, "weight": r.weight,
        "enabled": r.enabled, "target": r.target, "ids": list(r.ids or []),
        "slot_ids": list(r.slot_ids or []),
        # What the ids stand for; one that was deleted since is left out.
        "labels": ([known[i] for i in r.ids if i in known] if known is not None
                   else list(r.ids or [])),
    }


@bp.get("")
def list_rules():
    names = _names()
    return jsonify([rule_json(r, names) for r in db.session.query(Rule).order_by(Rule.id)])


@bp.post("")
def create_rule():
    rule = Rule()
    apply(rule, body())
    db.session.add(rule)
    commit()
    return jsonify(rule_json(rule)), 201


@bp.patch("/<int:rule_id>")
def update_rule(rule_id):
    rule = get_or_404(Rule, rule_id, "Rule")
    data = body()
    if set(data) == {"enabled"}:        # the on/off switch in the list
        rule.enabled = as_bool(data, "enabled", default=rule.enabled)
    else:
        apply(rule, data)
    commit()
    return jsonify(rule_json(rule))


@bp.delete("/<int:rule_id>")
def delete_rule(rule_id):
    db.session.delete(get_or_404(Rule, rule_id, "Rule"))
    commit()
    return "", 204


def _side(result):
    return {"placed": len(result.placements), "classes": result.class_count,
            "soft_score": result.soft_score, "proven": result.optimality_gap == 0.0}


@bp.post("/check")
def check_rule():
    """What would this rule do? Solves the current data without it and with it
    (a rule being edited is taken out of both first). Saves nothing."""
    data = body()
    draft = Rule(id=data.get("id") if isinstance(data.get("id"), int) else 0, enabled=True)
    apply(draft, data)
    labels = rule_json(draft)["labels"]     # the draft is never added to the session
    new = replace(rule_from_row(draft), id=draft.id or -1)

    cfg = ConstraintConfig.get()
    weights, toggles = Weights.from_config(cfg), Toggles.from_config(cfg)
    limit = min(cfg.solver_time_limit_seconds, CHECK_SECONDS)
    problem = load_problem(db.session)
    others = [r for r in problem.rules if r.id != new.id]
    before = solve(replace(problem, rules=others), weights, toggles, limit)
    after = solve(replace(problem, rules=others + [new]), weights, toggles, limit)
    if not (before.ok and after.ok):
        raise ApiError("Nothing to check yet.", 409,
                       [before.message or after.message or "The solver produced no timetable."])

    was_out = {(u.course_id, u.class_index) for u in before.unscheduled}
    lost = [{"course_code": u.course_code, "course_name": u.course_name,
             "class_index": u.class_index, "code": u.code, "message": u.message}
            for u in after.unscheduled if (u.course_id, u.class_index) not in was_out]
    drop = len(before.placements) - len(after.placements)
    applies_to = problem.classes_under(new)
    broken = next(r["broken"] for r in after.rules if r["id"] == new.id)

    if applies_to == 0:
        verdict, summary = "no_effect", "This rule applies to no class, so it changes nothing."
    elif drop > 0:
        verdict = "blocks"
        summary = (f"With this rule {drop} more class{'es' if drop != 1 else ''} cannot be "
                   f"placed ({len(after.placements)} of {after.class_count} instead of "
                   f"{len(before.placements)}).")
    elif broken:
        verdict = "partly"
        summary = (f"All {len(after.placements)} classes are still placed, but the rule "
                   f"would be broken {broken} time{'s' if broken != 1 else ''}: it cannot "
                   f"be followed everywhere.")
    else:
        verdict = "ok"
        summary = (f"The rule works: {len(after.placements)} of {after.class_count} classes "
                   f"are placed, the same as without it, and it is followed everywhere.")
    out = {
        "verdict": verdict, "summary": summary, "applies_to": applies_to, "broken": broken,
        "before": _side(before), "after": _side(after), "lost": lost,
        # A solve cut short by the time limit may differ by a class or two by chance.
        "certain": _side(before)["proven"] and _side(after)["proven"],
    }
    slots = {s.id: s.label for s in problem.slots}
    out["advice"] = ai.advise({
        "rule": {"name": new.name, "kind": new.kind, "hard": new.hard, "weight": new.weight,
                 "applies_to": new.target, "targets": labels,
                 "time_slots": [slots[i] for i in sorted(new.slot_ids) if i in slots]},
        **out,
    })
    return jsonify(out)
