"""The signed-in account's own data. Instructors work only through here."""

from flask import Blueprint, g, jsonify

from app.extensions import db
from app.models import Course, CourseChangeRequest, CourseInstructor
from app.api.change_requests import changed_fields, request_json, validate
from app.api.courses import apply_preferences, create_course
from app.api.helpers import (
    ApiError, as_id_list, body, commit, course_json, get_or_404, user_json,
)
from app.api.instructors import set_availability

bp = Blueprint("me", __name__, url_prefix="/api/me")


def _instructor():
    """The caller's instructor record (a coordinator may have none)."""
    if g.user.instructor is None:
        raise ApiError("Your account has no instructor record.", 409)
    return g.user.instructor


def _link(course_id):
    """The caller's place on a course they teach, or 404."""
    link = db.session.get(CourseInstructor, (course_id, _instructor().id))
    if link is None:
        raise ApiError("You do not teach this course.", 404)
    return link


@bp.get("")
def get_me():
    return jsonify(user_json(g.user))


@bp.patch("")
def update_me():
    user, data = g.user, body()
    if "name" in data:
        name = str(data["name"] or "").strip()
        if not name:
            raise ApiError("Invalid value.", 422, ["'name' cannot be empty."])
        user.name = name[:120]
        if user.instructor:
            user.instructor.name = user.name
    if "phone" in data:
        user.phone = str(data["phone"] or "").strip()[:50] or None
    commit()
    return jsonify(user_json(user))


@bp.put("/availability")
def put_availability():
    ids = as_id_list(body(), "slot_ids")
    if ids is None:
        raise ApiError("Missing required field(s).", 422, ["'slot_ids' is required."])
    set_availability(_instructor(), ids)
    commit()
    return jsonify(user_json(g.user))


def _my_pending(course_id):
    return db.session.query(CourseChangeRequest).filter_by(
        course_id=course_id, user_id=g.user.id, status="pending")


@bp.get("/courses")
def my_courses():
    """Each course with the caller's edit that is waiting for approval, if any."""
    out = []
    for c in sorted(_instructor().courses, key=lambda c: c.code):
        pending = _my_pending(c.id).first()
        out.append({**course_json(c),
                    "pending_request": request_json(pending) if pending else None})
    return jsonify(out)


@bp.patch("/courses/<int:course_id>")
def request_course_edit(course_id):
    """Ask for a change to a course the caller teaches. Nothing changes until a
    coordinator approves; a new request replaces the caller's earlier one."""
    course = _link(course_id).course
    changes = changed_fields(course, body())
    if not changes:
        raise ApiError("Nothing to change: the course already has these values.", 422)
    validate(course, {**changes, "confirm_similar": bool(body().get("confirm_similar"))})
    _my_pending(course.id).delete()
    req = CourseChangeRequest(course_id=course.id, user_id=g.user.id, changes=changes)
    db.session.add(req)
    commit()
    return jsonify(request_json(req)), 201


@bp.post("/courses")
def create_my_course():
    """A new course taught by the caller. Duplicate rules as for coordinators."""
    course = create_course(body(), [_instructor().id])
    return jsonify(course_json(course)), 201


@bp.post("/courses/<int:course_id>/join")
def join_course(course_id):
    """Teach an existing course, next to whoever teaches it already."""
    course = get_or_404(Course, course_id, "Course")
    me = _instructor()
    if db.session.get(CourseInstructor, (course.id, me.id)) is None:
        course.instructor_links.append(CourseInstructor(instructor_id=me.id, preferred_days=[]))
        commit()
    return jsonify(course_json(course))


@bp.delete("/courses/<int:course_id>")
def leave_course(course_id):
    """Stop teaching it. The course itself stays: instructors never delete one."""
    db.session.delete(_link(course_id))
    commit()
    return "", 204


@bp.put("/courses/<int:course_id>/preferences")
def put_preferences(course_id):
    link = _link(course_id)
    apply_preferences(link, body())
    commit()
    return jsonify(course_json(link.course))
