"""REST API blueprints.

Every /api request except /api/health needs a signed-in account; app/auth.py
decides what each role may call.
"""

from app.api import (
    agent, change_requests, constraints, courses, equipment, instructors, local_auth, me,
    rooms, rules, schedules, timeslots, users,
)
from app.api.helpers import register_error_handlers
from app.auth import guard

BLUEPRINTS = (
    courses.bp, instructors.bp, rooms.bp, equipment.bp,
    timeslots.bp, constraints.bp, schedules.bp, me.bp, users.bp, change_requests.bp,
    rules.bp, agent.bp, local_auth.bp,
)


def register_api(app):
    if not app.config["SUPABASE_URL"] and not app.config["SUPABASE_JWT_SECRET"]:
        # No Supabase project: Chronos's own sign-in, with a secret made on first start.
        app.config["SUPABASE_JWT_SECRET"] = local_auth.secret(app.instance_path)
    app.before_request(guard)
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)
    register_error_handlers(app)
