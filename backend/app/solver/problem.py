"""Plain-data view of a timetabling instance.

The solver deliberately does not touch SQLAlchemy objects. Loading happens once,
up front, into these dataclasses - which keeps the CP-SAT code free of lazy-load
surprises and lets the solver be unit-tested against hand-built instances.
"""

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Sequence, Tuple

from app.models import (
    ConstraintConfig,
    Course,
    Instructor,
    Room,
    Rule as RuleRow,
    TimeSlot,
)

TIME_KINDS = ("forbid_times", "only_times")         # limit when a class may be
SET_KINDS = ("different_days", "no_overlap")        # keep chosen courses apart


@dataclass(frozen=True)
class Slot:
    id: int
    day: int
    hour: int

    @property
    def label(self):
        return f"{('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')[self.day]} {self.hour:02d}:00"


@dataclass(frozen=True)
class SolverInstructor:
    id: int
    name: str
    available_slot_ids: FrozenSet[int]


@dataclass(frozen=True)
class Teacher:
    """One instructor of a course, with their preferences for that course."""

    instructor_id: int
    prefer_morning: bool = False
    preferred_days: FrozenSet[int] = frozenset()


@dataclass(frozen=True)
class SolverRoom:
    id: int
    code: str
    capacity: int
    equipment_ids: FrozenSet[int]
    capabilities: FrozenSet[str]

    def supports(self, session_type: str) -> bool:
        return session_type in self.capabilities


@dataclass(frozen=True)
class SolverCourse:
    id: int
    code: str
    name: str
    teachers: Tuple[Teacher, ...]       # a class needs every one of them free
    expected_students: int
    session_type: str
    duration_hours: int
    essential_equipment_ids: FrozenSet[int]
    preferred_equipment_ids: FrozenSet[int]
    classes_per_week: int = 1

    @property
    def instructor_ids(self) -> Tuple[int, ...]:
        return tuple(t.instructor_id for t in self.teachers)


@dataclass(frozen=True)
class Rule:
    """A coordinator's own constraint. See the custom-rules design."""

    id: int
    name: str
    kind: str                       # one of TIME_KINDS + SET_KINDS
    hard: bool = True
    weight: int = 5                 # soft rules only
    target: str = "all"             # all | course | instructor | room | session_type
    ids: FrozenSet = frozenset()    # ids of the target, or session type names
    slot_ids: FrozenSet[int] = frozenset()      # time kinds only

    def covers(self, course: "SolverCourse", room=None) -> bool:
        """Does the rule apply to a class of this course (held in this room)?"""
        if self.target == "all":
            return True
        if self.target == "course":
            return course.id in self.ids
        if self.target == "instructor":
            return any(i in self.ids for i in course.instructor_ids)
        if self.target == "session_type":
            return course.session_type in self.ids
        return room is not None and room.id in self.ids

    def breaks(self, course: "SolverCourse", room, block) -> bool:
        """Time kinds: would a class of this course in this room and block break it?"""
        if not self.covers(course, room):
            return False
        inside = [s.id in self.slot_ids for s in block]
        return any(inside) if self.kind == "forbid_times" else not all(inside)

    def keys(self, block) -> list:
        """Set kinds: what two classes must not share - the day, or each hour."""
        return [block[0].day] if self.kind == "different_days" else [s.id for s in block]


@dataclass(frozen=True)
class Weights:
    """Soft-constraint weights (see CHRONOS_CONTEXT.md)."""

    w1_morning: int = 10        # S1 - class after 12:00 vs morning preference
    w2_preferred_day: int = 5   # S2 - class on a non-preferred day
    w3_equipment: int = 3       # S3 - per missing *preferred* equipment item
    w4_room_type: int = 4       # S4 - room does not support the session type

    @classmethod
    def from_config(cls, cfg: ConstraintConfig) -> "Weights":
        return cls(
            w1_morning=cfg.w1_morning,
            w2_preferred_day=cfg.w2_preferred_day,
            w3_equipment=cfg.w3_equipment,
            w4_room_type=cfg.w4_room_type,
        )


@dataclass(frozen=True)
class Toggles:
    """Hard-constraint switches. H1 is structural and cannot be disabled."""

    h2_room_conflict: bool = True
    h3_instructor_conflict: bool = True
    h4_capacity: bool = True
    h5_availability: bool = True
    h6_essential_equipment: bool = True

    @classmethod
    def from_config(cls, cfg: ConstraintConfig) -> "Toggles":
        return cls(
            h2_room_conflict=cfg.enable_h2_room_conflict,
            h3_instructor_conflict=cfg.enable_h3_instructor_conflict,
            h4_capacity=cfg.enable_h4_capacity,
            h5_availability=cfg.enable_h5_availability,
            h6_essential_equipment=cfg.enable_h6_essential_equipment,
        )


@dataclass
class Problem:
    courses: List[SolverCourse]
    instructors: Dict[int, SolverInstructor]
    rooms: List[SolverRoom]
    slots: List[Slot]
    equipment_names: Dict[int, str] = field(default_factory=dict)
    rules: List[Rule] = field(default_factory=list)

    def __post_init__(self):
        self._slot_at = {(s.day, s.hour): s for s in self.slots}

    def instructors_of(self, course: SolverCourse) -> List[SolverInstructor]:
        """The course's instructors; empty when it has none or one is unknown."""
        found = [self.instructors.get(i) for i in course.instructor_ids]
        return [] if None in found else found

    def block(self, start: Slot, hours: int):
        """The consecutive slots a class of this length covers, or None."""
        out = [self._slot_at.get((start.day, start.hour + k)) for k in range(hours)]
        return None if None in out else out

    def rooms_for(self, course: SolverCourse, toggles: "Toggles") -> List[SolverRoom]:
        """Rooms passing H4 (capacity) and H6 (essential equipment)."""
        return [
            r for r in self.rooms
            if (not toggles.h4_capacity or r.capacity >= course.expected_students)
            and (not toggles.h6_essential_equipment
                 or course.essential_equipment_ids <= r.equipment_ids)
        ]

    def blocks_for(self, course: SolverCourse, toggles: "Toggles") -> List[List[Slot]]:
        """Every block of the course's length all its instructors can teach (H5)."""
        insts = self.instructors_of(course)
        if not insts:
            return []
        out = []
        for start in self.slots:
            block = self.block(start, course.duration_hours)
            if block and (not toggles.h5_availability or all(
                    s.id in i.available_slot_ids for i in insts for s in block)):
                out.append(block)
        return out

    def classes_under(self, rule: Rule) -> int:
        """How many classes the rule can touch. 0: it applies to nothing."""
        if rule.kind in SET_KINDS:
            mine = [c for c in self.courses if c.id in rule.ids]
            return sum(c.classes_per_week for c in mine) if len(mine) > 1 else 0
        return sum(c.classes_per_week for c in self.courses
                   if any(rule.covers(c, r) for r in self.rooms))

    @property
    def size(self) -> Tuple[int, int, int, int]:
        return len(self.courses), len(self.instructors), len(self.rooms), len(self.slots)


_CAPABILITY_FIELDS = {
    "lecture": "supports_lecture",
    "lab": "supports_lab",
    "group": "supports_group",
    "seminar": "supports_seminar",
    "meeting": "supports_meeting",
}


def load_problem(session) -> Problem:
    """Read the whole instance out of the database in a handful of queries."""
    slots = [
        Slot(id=s.id, day=s.day, hour=s.hour)
        for s in session.query(TimeSlot).order_by(TimeSlot.day, TimeSlot.hour).all()
    ]

    instructors = {}
    for i in session.query(Instructor).all():
        instructors[i.id] = SolverInstructor(
            id=i.id,
            name=i.name,
            available_slot_ids=frozenset(i.available_slot_ids),
        )

    rooms = []
    for r in session.query(Room).order_by(Room.code).all():
        caps = {name for name, attr in _CAPABILITY_FIELDS.items() if getattr(r, attr)}
        rooms.append(SolverRoom(
            id=r.id, code=r.code, capacity=r.capacity,
            equipment_ids=frozenset(r.equipment_ids),
            capabilities=frozenset(caps),
        ))

    courses = []
    for c in session.query(Course).order_by(Course.code).all():
        courses.append(SolverCourse(
            id=c.id, code=c.code, name=c.name,
            teachers=tuple(
                Teacher(link.instructor_id, link.prefer_morning,
                        frozenset(link.preferred_days or ()))
                for link in sorted(c.instructor_links, key=lambda x: x.instructor_id)),
            expected_students=c.expected_students,
            session_type=c.session_type,
            duration_hours=c.duration_hours,
            essential_equipment_ids=frozenset(c.essential_equipment_ids),
            preferred_equipment_ids=frozenset(c.preferred_equipment_ids),
            classes_per_week=c.classes_per_week,
        ))

    from app.models import Equipment
    equipment_names = {e.id: e.name for e in session.query(Equipment).all()}

    rules = [rule_from_row(r) for r in
             session.query(RuleRow).filter_by(enabled=True).order_by(RuleRow.id).all()]

    return Problem(
        courses=courses, instructors=instructors, rooms=rooms,
        slots=slots, equipment_names=equipment_names, rules=rules,
    )


def rule_from_row(r) -> Rule:
    return Rule(id=r.id, name=r.name, kind=r.kind, hard=r.hard, weight=r.weight,
                target=r.target, ids=frozenset(r.ids or ()),
                slot_ids=frozenset(r.slot_ids or ()))
