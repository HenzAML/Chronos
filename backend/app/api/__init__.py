"""REST API blueprints.

Every /api request except /api/health needs a signed-in account; app/auth.py
decides what each role may call.
"""

from app.api import (
    agent, change_requests, constraints, courses, equipment, instructors, me, rooms, rules,
    schedules, timeslots, users,
)
from app.api.helpers import register_error_handlers
from app.auth import guard

BLUEPRINTS = (
    courses.bp, instructors.bp, rooms.bp, equipment.bp,
    timeslots.bp, constraints.bp, schedules.bp, me.bp, users.bp, change_requests.bp,
    rules.bp, agent.bp,
)


def register_api(app):
    app.before_request(guard)
    for bp in BLUEPRINTS:
        app.register_blueprint(bp)
    register_error_handlers(app)
