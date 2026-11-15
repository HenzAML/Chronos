from flask import Blueprint, jsonify, request

from app import duplicates
from app.extensions import db
from app.models import (
    SESSION_TYPES, Course, CourseEquipmentRequirement, CourseInstructor, Equipment, Instructor,
)
from app.api.helpers import (
    ApiError, as_bool, as_id_list, as_int, body, commit, course_json, get_or_404, require,
)

bp = Blueprint("courses", __name__, url_prefix="/api/courses")


def check_duplicate(code, name, confirm_similar=False, exclude_id=None):
    """409 when the course exists already, or looks like one that does."""
    exact, similar = duplicates.find(code, name, exclude_id)
    if exact:
        raise ApiError(
            f"This course already exists: {exact.code} — {exact.name}.", 409,
            code="duplicate_course", courses=[course_json(exact)])
    if similar and not confirm_similar:
        raise ApiError(
            "A similar course already exists. Check it is not the same one.", 409,
            [f"{c.code} — {c.name}" for c in similar],
            code="similar_course", courses=[course_json(c) for c in similar])


def apply_fields(course, data):
    """Everything on a course except who teaches it and its equipment."""
    code = str(data.get("code", course.code) or "").strip()
    name = str(data.get("name", course.name) or "").strip()
    if not code or not name:
        raise ApiError("Invalid value.", 422, ["'code' and 'name' cannot be empty."])
    renamed = (course.id is None or name != course.name
               or duplicates.code_key(code) != duplicates.code_key(course.code))
    if renamed:
        check_duplicate(code, name, bool(data.get("confirm_similar")), course.id)
    course.code, course.name = code, name

    if "expected_students" in data:
        course.expected_students = as_int(data, "expected_students", minimum=1)
    if "duration_hours" in data:
        course.duration_hours = as_int(data, "duration_hours", minimum=1)
    if "classes_per_week" in data:
        course.classes_per_week = as_int(data, "classes_per_week", minimum=1)
    if "session_type" in data:
        st = str(data["session_type"]).strip()
        if st not in SESSION_TYPES:
            raise ApiError("Invalid value.", 422,
                           [f"'session_type' must be one of: {', '.join(SESSION_TYPES)}."])
        course.session_type = st


def apply_preferences(link, data):
    """prefer_morning / preferred_days of one instructor for one course."""
    if "prefer_morning" in data:
        link.prefer_morning = bool(as_bool(data, "prefer_morning"))
    if "preferred_days" in data:
        days = as_id_list(data, "preferred_days") or []
        if any(d < 0 or d > 6 for d in days):
            raise ApiError("Invalid value.", 422,
                           ["'preferred_days' entries must be between 0 and 6."])
        link.preferred_days = sorted(set(days))


def set_instructors(course, items):
    """items: instructor ids, or {instructor_id, prefer_morning?, preferred_days?}.
    An instructor who stays keeps their preferences unless new ones are given."""
    if not isinstance(items, list):
        raise ApiError("Invalid value.", 422, ["'instructors' must be a list."])
    wanted = {}
    for item in items:
        data = item if isinstance(item, dict) else {"instructor_id": item}
        iid = as_int(data, "instructor_id", minimum=1, required=True)
        get_or_404(Instructor, iid, "Instructor")
        wanted[iid] = data
    current = {link.instructor_id: link for link in course.instructor_links}
    for iid, link in current.items():
        if iid not in wanted:
            course.instructor_links.remove(link)
    for iid, data in wanted.items():
        link = current.get(iid)
        if link is None:
            link = CourseInstructor(instructor_id=iid, preferred_days=[])
            course.instructor_links.append(link)
        apply_preferences(link, data)


def set_requirements(course, items):
    """items: [{equipment_id, is_essential}]"""
    if not isinstance(items, list):
        raise ApiError("Invalid value.", 422,
                       ["'equipment_requirements' must be a list."])
    known = {e.id for e in db.session.query(Equipment).all()}
    parsed = []
    for item in items:
        if not isinstance(item, dict) or "equipment_id" not in item:
            raise ApiError("Invalid value.", 422,
                           ["each requirement needs an 'equipment_id'."])
        eid = item["equipment_id"]
        if eid not in known:
            raise ApiError("Unknown equipment.", 422, [f"No equipment with id {eid}."])
        parsed.append((eid, bool(item.get("is_essential", False))))

    course.equipment_requirements.clear()
    db.session.flush()
    seen = set()
    for eid, essential in parsed:
        if eid in seen:
            continue
        seen.add(eid)
        db.session.add(CourseEquipmentRequirement(
            course_id=course.id, equipment_id=eid, is_essential=essential))


def create_course(data, instructors):
    """Shared by coordinators (any instructors) and instructors (themselves)."""
    require(data, "code", "name", "expected_students")
    course = Course(code="", name="")
    apply_fields(course, data)
    db.session.add(course)
    db.session.flush()
    set_instructors(course, instructors)
    if data.get("equipment_requirements") is not None:
        set_requirements(course, data["equipment_requirements"])
    commit()
    return course


def update_course_from(course, data):
    """Apply an edit: fields, and equipment when given. Not committed."""
    apply_fields(course, data)
    if data.get("equipment_requirements") is not None:
        set_requirements(course, data["equipment_requirements"])


def _instructor_items(data):
    """`instructors` (with preferences) or the plain `instructor_ids`."""
    items = data.get("instructors", data.get("instructor_ids"))
    return items


@bp.get("")
def list_courses():
    q = db.session.query(Course)
    session_type = request.args.get("session_type")
    if session_type:
        q = q.filter(Course.session_type == session_type)
    instructor_id = request.args.get("instructor_id", type=int)
    if instructor_id:
        q = q.filter(Course.instructor_links.any(instructor_id=instructor_id))
    return jsonify([course_json(c) for c in q.order_by(Course.code).all()])


@bp.get("/similar")
def similar_courses():
    """What a new course with this code and name would collide with."""
    exact, similar = duplicates.find(
        request.args.get("code", ""), request.args.get("name", ""),
        request.args.get("exclude_id", type=int))
    return jsonify({
        "exact": course_json(exact) if exact else None,
        "similar": [course_json(c) for c in similar],
    })


@bp.get("/<int:course_id>")
def get_course(course_id):
    return jsonify(course_json(get_or_404(Course, course_id, "Course")))


@bp.post("")
def post_course():
    data = body()
    return jsonify(course_json(create_course(data, _instructor_items(data) or []))), 201


@bp.patch("/<int:course_id>")
def patch_course(course_id):
    course = get_or_404(Course, course_id, "Course")
    data = body()
    update_course_from(course, data)
    if _instructor_items(data) is not None:
        set_instructors(course, _instructor_items(data))
    commit()
    return jsonify(course_json(course))


@bp.put("/<int:course_id>/requirements")
def put_requirements(course_id):
    course = get_or_404(Course, course_id, "Course")
    data = body()
    items = data.get("equipment_requirements")
    if items is None:
        raise ApiError("Missing required field(s).", 422,
                       ["'equipment_requirements' is required."])
    set_requirements(course, items)
    commit()
    return jsonify(course_json(course))


@bp.delete("/<int:course_id>")
def delete_course(course_id):
    course = get_or_404(Course, course_id, "Course")
    db.session.delete(course)
    commit()
    return "", 204
