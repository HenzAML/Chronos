"""Accounts, for coordinators: roles and claims on existing instructor records."""

from flask import Blueprint, g, jsonify

from app.extensions import db
from app.models import ROLES, Instructor, User
from app.api.helpers import ApiError, as_bool, body, commit, get_or_404, user_json

bp = Blueprint("users", __name__, url_prefix="/api/users")


@bp.get("")
def list_users():
    users = db.session.query(User).order_by(User.name, User.id).all()
    return jsonify([user_json(u) for u in users])


@bp.patch("/<int:user_id>")
def update_user(user_id):
    user = get_or_404(User, user_id, "User")
    role = body().get("role")
    if role not in ROLES:
        raise ApiError("Invalid value.", 422, [f"'role' must be one of: {', '.join(ROLES)}."])
    if user.id == g.user.id:
        # Keeps at least one coordinator: the last one cannot demote themself.
        raise ApiError("You cannot change your own role.", 409)
    user.role = role
    commit()
    return jsonify(user_json(user))


@bp.post("/<int:user_id>/claim")
def decide_claim(user_id):
    """approve: the account takes over the instructor record with its email.
    reject: it gets a fresh record instead."""
    user = get_or_404(User, user_id, "User")
    approve = as_bool(body(), "approve")
    if approve is None:
        raise ApiError("Missing required field(s).", 422, ["'approve' is required."])
    record = user.claim_instructor
    if record is None:
        raise ApiError("This account has no claim waiting.", 409)
    user.claim_instructor_id = None
    if approve:
        if record.user is not None:
            raise ApiError(f"{record.name} is already linked to another account.", 409)
        user.instructor = record
    else:
        user.instructor = Instructor(name=user.name, email=user.email, preferred_days=[])
    commit()
    return jsonify(user_json(user))
