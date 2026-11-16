"""The fixing agent over HTTP: plan, trial timetable, apply. Coordinator only
(this blueprint is not in auth.INSTRUCTOR_READS).

  POST /api/agent/plan    the model investigates; nothing is saved
  POST /api/agent/trial   a timetable with the ticked changes; the data is untouched
  POST /api/agent/apply   the changes are saved and a real timetable generated
"""

from flask import Blueprint, jsonify

from app import agent, ai
from app.api.helpers import ApiError, body, commit, schedule_json
from app.api.instructors import set_availability
from app.extensions import db
from app.models import ConstraintConfig, Instructor, Rule, Schedule
from app.solver import generate_schedule
from app.solver.problem import Toggles, Weights, load_problem

bp = Blueprint("agent", __name__, url_prefix="/api/agent")

TRIAL_NAME = "Trial: AI plan (not applied)"


def _setting():
    cfg = ConstraintConfig.get()
    return cfg, load_problem(db.session), Weights.from_config(cfg), Toggles.from_config(cfg)


@bp.post("/plan")
def make_plan():
    data = body()
    instructions = data.get("instructions") or []
    if (not isinstance(instructions, list) or len(instructions) > 10
            or any(not isinstance(i, str) or len(i) > 500 for i in instructions)):
        raise ApiError("Invalid value.", 422,
                       ["'instructions' must be up to 10 texts of at most 500 characters."])
    cfg, problem, weights, toggles = _setting()
    try:
        return jsonify(agent.plan(problem, weights, toggles, instructions,
                                  cfg.solver_time_limit_seconds))
    except ai.AiError as e:
        raise ApiError("The AI assistant is not available.", 503,
                       [str(e), "\"Find fixes\" works without it."])


def _discard_trials():
    for s in db.session.query(Schedule).filter_by(name=TRIAL_NAME):
        db.session.delete(s)


@bp.post("/trial")
def trial():
    cfg, problem, weights, toggles = _setting()
    changes = agent.clean(body().get("changes"), problem)
    _discard_trials()           # one trial at a time
    changed, weights = agent.apply(problem, weights, changes)
    schedule = generate_schedule(name=TRIAL_NAME, weights=weights, toggles=toggles,
                                 problem=changed)
    return jsonify(schedule_json(schedule, deep=True))


@bp.post("/apply")
def apply_changes():
    cfg, problem, weights, toggles = _setting()
    changes = agent.clean(body().get("changes"), problem)
    for c in changes:
        if c["type"] == "add_availability":
            inst = db.session.get(Instructor, c["instructor_id"])
            set_availability(inst, inst.available_slot_ids | set(c["slot_ids"]))
        elif c["type"] == "set_weight":
            setattr(cfg, c["name"], c["value"])
        else:
            db.session.get(Rule, c["rule_id"]).weight = c["value"]
    _discard_trials()
    commit()
    schedule = generate_schedule(name="After AI plan")
    return jsonify(schedule_json(schedule, deep=True))
