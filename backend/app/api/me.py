"""The signed-in account's own data. Instructors work only through here."""

from flask import Blueprint, g, jsonify

from app.api.helpers import ApiError, body, commit, user_json

bp = Blueprint("me", __name__, url_prefix="/api/me")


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
