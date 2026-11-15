"""Course edits by instructors wait here until a coordinator decides.

An instructor's PATCH /api/me/courses/<id> stores a request and changes
nothing. Approving applies it with the same validation as a coordinator edit.
"""

from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from app.extensions import db
from app.models import CourseChangeRequest, Equipment
from app.api.courses import update_course_from
from app.api.helpers import ApiError, commit, get_or_404

bp = Blueprint("change_requests", __name__, url_prefix="/api/change-requests")

# Field -> label, in display order. Nothing else can be requested: who teaches
# a course is not an edit, and instructors never delete one.
FIELDS = {
    "code": "Code",
    "name": "Name",
    "session_type": "Session type",
    "expected_students": "Expected students",
    "duration_hours": "Class length (hours)",
    "classes_per_week": "Classes per week",
}
EQUIPMENT = "equipment_requirements"


def _equipment_set(items):
    return {(r["equipment_id"], bool(r.get("is_essential"))) for r in items}


def _current_equipment(course):
    return [{"equipment_id": r.equipment_id, "is_essential": r.is_essential}
            for r in course.equipment_requirements]


def _equipment_text(items):
    names = {e.id: e.name for e in db.session.query(Equipment).all()}
    return ", ".join(sorted(
        names.get(r["equipment_id"], f"#{r['equipment_id']}") + (" *" if r.get("is_essential") else "")
        for r in items)) or "none"


def changed_fields(course, data):
    """The part of `data` that differs from the course: what a request stores."""
    out = {}
    for field in FIELDS:
        if field in data:
            value = data[field].strip() if isinstance(data[field], str) else data[field]
            if value != getattr(course, field):
                out[field] = value
    items = data.get(EQUIPMENT)
    if isinstance(items, list) and all(isinstance(r, dict) and "equipment_id" in r for r in items):
        if _equipment_set(items) != _equipment_set(_current_equipment(course)):
            out[EQUIPMENT] = [{"equipment_id": r["equipment_id"],
                               "is_essential": bool(r.get("is_essential"))} for r in items]
    elif items is not None:
        out[EQUIPMENT] = items      # malformed: let validation say so
    return out


def validate(course, changes):
    """Raise what a coordinator edit would raise, leaving the course untouched."""
    savepoint = db.session.begin_nested()
    try:
        update_course_from(course, changes)
        db.session.flush()
    finally:
        savepoint.rollback()


def request_json(r):
    course = r.course
    rows = [{"field": f, "label": label, "from": getattr(course, f), "to": r.changes[f]}
            for f, label in FIELDS.items() if f in r.changes]
    if EQUIPMENT in r.changes:
        rows.append({"field": EQUIPMENT, "label": "Equipment (* = essential)",
                     "from": _equipment_text(_current_equipment(course)),
                     "to": _equipment_text(r.changes[EQUIPMENT])})
    return {
        "id": r.id, "status": r.status,
        "created_at": r.created_at.isoformat(),
        "course": {"id": course.id, "code": course.code, "name": course.name},
        "requested_by": {"id": r.user.id, "name": r.user.name, "email": r.user.email},
        # `from` is the course as it is now; meaningful while the request is pending.
        "changes": rows,
    }


def _pending(request_id):
    r = get_or_404(CourseChangeRequest, request_id, "Request")
    if r.status != "pending":
        raise ApiError(f"This request was already {r.status}.", 409)
    return r


def _decide(r, status):
    r.status = status
    r.decided_at = datetime.now(timezone.utc)
    r.decided_by_id = g.user.id
    commit()
    return jsonify(request_json(r))


@bp.get("")
def list_requests():
    status = request.args.get("status", "pending")
    q = db.session.query(CourseChangeRequest)
    if status != "all":
        q = q.filter_by(status=status)
    return jsonify([request_json(r) for r in q.order_by(CourseChangeRequest.created_at).all()])


@bp.post("/<int:request_id>/approve")
def approve(request_id):
    r = _pending(request_id)
    # The coordinator's approval is the "yes, it is a different course" for a
    # similar one. The same code as another course is still refused.
    update_course_from(r.course, {**r.changes, "confirm_similar": True})
    return _decide(r, "approved")


@bp.post("/<int:request_id>/reject")
def reject(request_id):
    return _decide(_pending(request_id), "rejected")
