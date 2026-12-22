"""Chronos data model.

Mirrors the schema in CHRONOS_CONTEXT.md.
"""

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import ARRAY

from app.extensions import db

# Session types double as room capability names: a course with session_type
# "lab" is checked against Room.supports_lab.
SESSION_TYPES = ("lecture", "lab", "group", "seminar", "meeting")

# Schedule.status values.
# optimal/feasible: every class placed. partial: some left out (see
# Schedule.unscheduled). infeasible is legacy - no longer produced.
SCHEDULE_STATUSES = ("pending", "optimal", "feasible", "partial", "infeasible", "failed")

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri")


def _utcnow():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

class TimeSlot(db.Model):
    __tablename__ = "time_slot"
    __table_args__ = (
        db.UniqueConstraint("day", "hour", name="uq_time_slot_day_hour"),
        db.CheckConstraint("day between 0 and 6", name="ck_time_slot_day"),
        db.CheckConstraint("hour between 0 and 23", name="ck_time_slot_hour"),
    )

    id = db.Column(db.Integer, primary_key=True)
    day = db.Column(db.Integer, nullable=False)   # 0 = Monday
    hour = db.Column(db.Integer, nullable=False)  # 24h, start of the hour

    def as_tuple(self):
        return (self.day, self.hour)

    @property
    def label(self):
        return f"{DAY_NAMES[self.day]} {self.hour:02d}:00"

    def __repr__(self):
        return f"<TimeSlot {self.label}>"


class Equipment(db.Model):
    __tablename__ = "equipment"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), nullable=False, unique=True)
    name = db.Column(db.String(120), nullable=False)

    def __repr__(self):
        return f"<Equipment {self.code}>"


# ---------------------------------------------------------------------------
# Rooms
# ---------------------------------------------------------------------------

class Room(db.Model):
    __tablename__ = "room"
    __table_args__ = (
        db.CheckConstraint("capacity > 0", name="ck_room_capacity_positive"),
    )

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), nullable=False, unique=True)
    name = db.Column(db.String(120))
    capacity = db.Column(db.Integer, nullable=False)

    # Capability flags - multi-label, a room may support several.
    supports_lecture = db.Column(db.Boolean, nullable=False, default=True)
    supports_lab = db.Column(db.Boolean, nullable=False, default=False)
    supports_group = db.Column(db.Boolean, nullable=False, default=False)
    supports_seminar = db.Column(db.Boolean, nullable=False, default=False)
    supports_meeting = db.Column(db.Boolean, nullable=False, default=False)

    equipment_links = db.relationship(
        "RoomEquipment", back_populates="room",
        cascade="all, delete-orphan", passive_deletes=True,
    )

    def supports(self, session_type):
        """True if this room is suitable for the given session type (soft S4)."""
        return bool(getattr(self, f"supports_{session_type}", False))

    @property
    def equipment_ids(self):
        return {link.equipment_id for link in self.equipment_links}

    def __repr__(self):
        return f"<Room {self.code} cap={self.capacity}>"


class RoomEquipment(db.Model):
    """What a room actually has."""

    __tablename__ = "room_equipment"

    room_id = db.Column(
        db.Integer, db.ForeignKey("room.id", ondelete="CASCADE"), primary_key=True
    )
    equipment_id = db.Column(
        db.Integer, db.ForeignKey("equipment.id", ondelete="CASCADE"), primary_key=True
    )

    room = db.relationship("Room", back_populates="equipment_links")
    equipment = db.relationship("Equipment")


# ---------------------------------------------------------------------------
# Instructors
# ---------------------------------------------------------------------------

class Instructor(db.Model):
    __tablename__ = "instructor"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(200))

    availabilities = db.relationship(
        "InstructorAvailability", back_populates="instructor",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    course_links = db.relationship("CourseInstructor", back_populates="instructor")

    @property
    def courses(self):
        return [link.course for link in self.course_links]

    @property
    def available_slot_ids(self):
        return {a.time_slot_id for a in self.availabilities}

    def __repr__(self):
        return f"<Instructor {self.name}>"


class InstructorAvailability(db.Model):
    """Hard availability (H5): an instructor may only teach in these slots."""

    __tablename__ = "instructor_availability"

    instructor_id = db.Column(
        db.Integer, db.ForeignKey("instructor.id", ondelete="CASCADE"), primary_key=True
    )
    time_slot_id = db.Column(
        db.Integer, db.ForeignKey("time_slot.id", ondelete="CASCADE"), primary_key=True
    )

    instructor = db.relationship("Instructor", back_populates="availabilities")
    time_slot = db.relationship("TimeSlot")


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

ROLES = ("instructor", "coordinator")


class LocalAccount(db.Model):
    """Email and password of an account when there is no Supabase project
    (api/local_auth.py). What Supabase Auth would hold; User holds the role."""

    __tablename__ = "local_account"

    id = db.Column(db.String(36), primary_key=True)     # the token "sub"
    email = db.Column(db.String(200), nullable=False, unique=True)     # lower case
    password_hash = db.Column(db.String(255), nullable=False)
    user_metadata = db.Column(db.JSON, nullable=False, default=dict)   # name, phone


class User(db.Model):
    """A login. Supabase Auth (or LocalAccount) holds the password; this row holds the role."""

    __tablename__ = "app_user"
    __table_args__ = (
        db.CheckConstraint("role in ('instructor', 'coordinator')", name="ck_app_user_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    auth_id = db.Column(db.String(64), nullable=False, unique=True)   # token "sub"
    email = db.Column(db.String(200), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(50))
    role = db.Column(db.String(20), nullable=False, default="instructor",
                     server_default="instructor")
    instructor_id = db.Column(
        db.Integer, db.ForeignKey("instructor.id", ondelete="SET NULL"), unique=True)
    # An existing instructor record with this email, waiting for a coordinator
    # to confirm the account really is that person (emails are not verified).
    claim_instructor_id = db.Column(
        db.Integer, db.ForeignKey("instructor.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    instructor = db.relationship(
        "Instructor", foreign_keys=[instructor_id],
        backref=db.backref("user", uselist=False))
    claim_instructor = db.relationship("Instructor", foreign_keys=[claim_instructor_id])

    def __repr__(self):
        return f"<User {self.email} {self.role}>"


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------

class Course(db.Model):
    __tablename__ = "course"
    __table_args__ = (
        # One course per code, whatever the spelling: CSC499 = csc-499 = "CSC 499".
        # The expression is code_key() in app/duplicates.py.
        db.Index("uq_course_code_key",
                 db.text("upper(regexp_replace(code, '[^A-Za-z0-9]', '', 'g'))"),
                 unique=True),
        db.CheckConstraint("expected_students > 0", name="ck_course_students_positive"),
        db.CheckConstraint("duration_hours > 0", name="ck_course_duration_positive"),
        db.CheckConstraint("classes_per_week > 0", name="ck_course_classes_positive"),
        db.CheckConstraint(
            "session_type in ('lecture', 'lab', 'group', 'seminar', 'meeting')",
            name="ck_course_session_type",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), nullable=False, unique=True)
    name = db.Column(db.String(200), nullable=False)
    # A course meets classes_per_week times; each class is one continuous
    # block of duration_hours.
    duration_hours = db.Column(db.Integer, nullable=False, default=1)
    classes_per_week = db.Column(db.Integer, nullable=False, default=1,
                                 server_default="1")
    expected_students = db.Column(db.Integer, nullable=False)
    session_type = db.Column(db.String(20), nullable=False, default="lecture")

    # Everyone who teaches the course; a class needs all of them free.
    instructor_links = db.relationship(
        "CourseInstructor", back_populates="course",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    equipment_requirements = db.relationship(
        "CourseEquipmentRequirement", back_populates="course",
        cascade="all, delete-orphan", passive_deletes=True,
    )

    @property
    def instructors(self):
        return sorted((link.instructor for link in self.instructor_links),
                      key=lambda i: (i.name, i.id))

    @property
    def essential_equipment_ids(self):
        """Drives hard constraint H6."""
        return {r.equipment_id for r in self.equipment_requirements if r.is_essential}

    @property
    def preferred_equipment_ids(self):
        """Drives soft penalty S3."""
        return {r.equipment_id for r in self.equipment_requirements if not r.is_essential}

    def __repr__(self):
        return f"<Course {self.code}>"


class CourseInstructor(db.Model):
    """An instructor teaching a course, with their preferences for that course."""

    __tablename__ = "course_instructor"

    course_id = db.Column(
        db.Integer, db.ForeignKey("course.id", ondelete="CASCADE"), primary_key=True
    )
    instructor_id = db.Column(
        db.Integer, db.ForeignKey("instructor.id", ondelete="RESTRICT"), primary_key=True
    )
    # Soft preferences.
    prefer_morning = db.Column(db.Boolean, nullable=False, default=False,
                               server_default="false")                      # S1
    preferred_days = db.Column(ARRAY(db.Integer), nullable=False, default=list,
                               server_default="{}")                         # S2

    course = db.relationship("Course", back_populates="instructor_links")
    instructor = db.relationship("Instructor", back_populates="course_links")


class CourseChangeRequest(db.Model):
    """An instructor's edit of a course, waiting for a coordinator."""

    __tablename__ = "course_change_request"
    __table_args__ = (
        db.CheckConstraint("status in ('pending', 'approved', 'rejected')",
                           name="ck_course_change_request_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("course.id", ondelete="CASCADE"), nullable=False)
    user_id = db.Column(
        db.Integer, db.ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False)
    # Only the fields that differ, as a coordinator edit would send them.
    # See app/api/change_requests.py.
    changes = db.Column(db.JSON, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending",
                       server_default="pending")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    decided_at = db.Column(db.DateTime(timezone=True))
    decided_by_id = db.Column(db.Integer, db.ForeignKey("app_user.id", ondelete="SET NULL"))

    course = db.relationship("Course")
    user = db.relationship("User", foreign_keys=[user_id])


class CourseEquipmentRequirement(db.Model):
    """What a course needs.

    is_essential = True  -> hard constraint H6 (room must have it)
    is_essential = False -> soft penalty S3 (one unit per missing item)
    """

    __tablename__ = "course_equipment_requirement"

    course_id = db.Column(
        db.Integer, db.ForeignKey("course.id", ondelete="CASCADE"), primary_key=True
    )
    equipment_id = db.Column(
        db.Integer, db.ForeignKey("equipment.id", ondelete="CASCADE"), primary_key=True
    )
    is_essential = db.Column(db.Boolean, nullable=False, default=False)

    course = db.relationship("Course", back_populates="equipment_requirements")
    equipment = db.relationship("Equipment")


# ---------------------------------------------------------------------------
# Solver configuration and output
# ---------------------------------------------------------------------------

class ConstraintConfig(db.Model):
    """Singleton (id == 1) backing the Constraints page."""

    __tablename__ = "constraint_config"

    id = db.Column(db.Integer, primary_key=True, default=1)

    # Hard constraint toggles. H1 is structural and always enforced.
    enable_h2_room_conflict = db.Column(db.Boolean, nullable=False, default=True)
    enable_h3_instructor_conflict = db.Column(db.Boolean, nullable=False, default=True)
    enable_h4_capacity = db.Column(db.Boolean, nullable=False, default=True)
    enable_h5_availability = db.Column(db.Boolean, nullable=False, default=True)
    enable_h6_essential_equipment = db.Column(db.Boolean, nullable=False, default=True)

    # Soft weights.
    w1_morning = db.Column(db.Integer, nullable=False, default=10)
    w2_preferred_day = db.Column(db.Integer, nullable=False, default=5)
    w3_equipment = db.Column(db.Integer, nullable=False, default=3)
    w4_room_type = db.Column(db.Integer, nullable=False, default=4)

    solver_time_limit_seconds = db.Column(db.Integer, nullable=False, default=30)

    @classmethod
    def get(cls):
        """Fetch the singleton, creating it with defaults on first use."""
        cfg = db.session.get(cls, 1)
        if cfg is None:
            cfg = cls(id=1)
            db.session.add(cfg)
            db.session.commit()
        return cfg


RULE_KINDS = ("forbid_times", "only_times", "different_days", "no_overlap")
RULE_TARGETS = ("all", "course", "instructor", "room", "session_type")


class Rule(db.Model):
    """A coordinator's own constraint. The solver reads it through
    app/solver/problem.py (Rule dataclass), which says what each kind means."""

    __tablename__ = "rule"
    __table_args__ = (
        db.CheckConstraint(f"kind in {RULE_KINDS}", name="ck_rule_kind"),
        db.CheckConstraint(f"target in {RULE_TARGETS}", name="ck_rule_target"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    hard = db.Column(db.Boolean, nullable=False, default=True)
    weight = db.Column(db.Integer, nullable=False, default=5)   # soft rules only
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    target = db.Column(db.String(20), nullable=False, default="all")
    # Plain lists, not foreign keys: a deleted course or slot just drops out.
    ids = db.Column(db.JSON, nullable=False, default=list)      # ids, or session type names
    slot_ids = db.Column(db.JSON, nullable=False, default=list)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           server_default=db.func.now())


class Schedule(db.Model):
    __tablename__ = "schedule"
    __table_args__ = (
        db.CheckConstraint(
            "status in ('pending', 'optimal', 'feasible', 'partial', 'infeasible', 'failed')",
            name="ck_schedule_status",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200))
    algorithm = db.Column(db.String(50), nullable=False, default="ortools_cpsat")
    status = db.Column(db.String(20), nullable=False, default="pending")

    hard_violations = db.Column(db.Integer, nullable=False, default=0)
    soft_score = db.Column(db.Integer)
    optimality_gap = db.Column(db.Float)
    solve_seconds = db.Column(db.Float)

    # Weights this run actually used, so results stay reproducible even after
    # the config is edited.
    w1_morning = db.Column(db.Integer, nullable=False, default=10)
    w2_preferred_day = db.Column(db.Integer, nullable=False, default=5)
    w3_equipment = db.Column(db.Integer, nullable=False, default=3)
    w4_room_type = db.Column(db.Integer, nullable=False, default=4)

    # Human-readable summary when status is partial/failed.
    message = db.Column(db.Text)

    # Classes left out, one dict each: course_id, course_code, course_name,
    # class_index, code, message, blockers. See app/solver/explain.py.
    unscheduled = db.Column(db.JSON, nullable=False, default=list, server_default="[]")

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    assignments = db.relationship(
        "CourseAssignment", back_populates="schedule",
        cascade="all, delete-orphan", passive_deletes=True,
    )

    def __repr__(self):
        return f"<Schedule {self.id} {self.status} soft={self.soft_score}>"


class CourseAssignment(db.Model):
    """One placed class: a block of duration_hours starting at time_slot."""

    __tablename__ = "course_assignment"
    __table_args__ = (
        db.UniqueConstraint("schedule_id", "course_id", "class_index",
                            name="uq_assignment_schedule_course_class"),
    )

    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(
        db.Integer, db.ForeignKey("schedule.id", ondelete="CASCADE"), nullable=False
    )
    course_id = db.Column(
        db.Integer, db.ForeignKey("course.id", ondelete="CASCADE"), nullable=False
    )
    room_id = db.Column(
        db.Integer, db.ForeignKey("room.id", ondelete="RESTRICT"), nullable=False
    )
    time_slot_id = db.Column(
        db.Integer, db.ForeignKey("time_slot.id", ondelete="RESTRICT"), nullable=False
    )

    class_index = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    # Copied from the course at solve time so old schedules survive course edits.
    duration_hours = db.Column(db.Integer, nullable=False, default=1, server_default="1")

    schedule = db.relationship("Schedule", back_populates="assignments")
    course = db.relationship("Course")
    room = db.relationship("Room")
    time_slot = db.relationship("TimeSlot")

    def __repr__(self):
        return f"<Assignment c={self.course_id} r={self.room_id} t={self.time_slot_id}>"
