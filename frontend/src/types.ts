/** Mirrors backend/app/api/helpers.py serializers. */

export const SESSION_TYPES = ['lecture', 'lab', 'group', 'seminar', 'meeting'] as const
export type SessionType = (typeof SESSION_TYPES)[number]

export const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export const CAPABILITIES = [
  { key: 'supports_lecture', label: 'Lecture', session: 'lecture' },
  { key: 'supports_lab', label: 'Lab', session: 'lab' },
  { key: 'supports_group', label: 'Group', session: 'group' },
  { key: 'supports_seminar', label: 'Seminar', session: 'seminar' },
  { key: 'supports_meeting', label: 'Meeting', session: 'meeting' },
] as const

export type CapabilityKey = (typeof CAPABILITIES)[number]['key']

export interface TimeSlot {
  id: number
  day: number
  hour: number
  label: string
}

export interface Equipment {
  id: number
  code: string
  name: string
}

export interface Room {
  id: number
  code: string
  name: string | null
  capacity: number
  supports_lecture: boolean
  supports_lab: boolean
  supports_group: boolean
  supports_seminar: boolean
  supports_meeting: boolean
  equipment: Equipment[]
}

export interface Instructor {
  id: number
  name: string
  email: string | null
  availability_slot_ids?: number[]
  course_count?: number
}

export type Role = 'instructor' | 'coordinator'

/** An account. Mirrors user_json. */
export interface Me {
  id: number
  email: string
  name: string
  phone: string | null
  role: Role
  instructor: Instructor | null
  /** Set while a coordinator has to confirm the account owns this instructor record. */
  claim: { instructor_id: number; name: string } | null
}

export interface EquipmentRequirement {
  equipment_id: number
  code: string
  name: string
  is_essential: boolean
}

/** One instructor's soft preferences for one course (S1, S2). */
export interface Preferences {
  prefer_morning: boolean
  preferred_days: number[]
}

/** An instructor of a course, with their preferences for it. */
export interface Teacher extends Preferences {
  id: number
  name: string
}

/** What a new code and name would collide with. Mirrors app/duplicates.py. */
export interface CourseMatches {
  /** Same code once spelling is ignored: never allowed. */
  exact: Course | null
  /** Probably the same course: a warning that can be overruled. */
  similar: Course[]
}

export interface Course {
  id: number
  code: string
  name: string
  instructor_ids: number[]
  instructors: Teacher[]
  /** Length of each class, in hours (one continuous block). */
  duration_hours: number
  classes_per_week: number
  expected_students: number
  session_type: SessionType
  equipment_requirements?: EquipmentRequirement[]
}

/** An instructor's edit of a course, waiting for a coordinator.
 *  Mirrors request_json in app/api/change_requests.py. */
export interface ChangeRequest {
  id: number
  status: 'pending' | 'approved' | 'rejected'
  created_at: string
  course: { id: number; code: string; name: string }
  requested_by: { id: number; name: string; email: string }
  /** Only the fields that differ: the course now, and what was asked for. */
  changes: { field: string; label: string; from: string | number; to: string | number }[]
}

/** A course as its instructor sees it. */
export interface MyCourse extends Course {
  pending_request: ChangeRequest | null
}

export interface ConstraintConfig {
  enable_h2_room_conflict: boolean
  enable_h3_instructor_conflict: boolean
  enable_h4_capacity: boolean
  enable_h5_availability: boolean
  enable_h6_essential_equipment: boolean
  w1_morning: number
  w2_preferred_day: number
  w3_equipment: number
  w4_room_type: number
  solver_time_limit_seconds: number
}

export interface Assignment {
  id: number
  class_index: number
  duration_hours: number
  /** Hour the block ends (exclusive). */
  end_hour: number
  course: {
    id: number
    code: string
    name: string
    session_type: SessionType
    classes_per_week: number
    expected_students: number
    instructor: string | null
  }
  room: { id: number; code: string; capacity: number }
  time_slot: TimeSlot
}

export type ScheduleStatus =
  'pending' | 'optimal' | 'feasible' | 'partial' | 'infeasible' | 'failed'

/** A class the solver left out, and why. Mirrors app/solver/explain.py. */
export interface Unscheduled {
  course_id: number
  course_code: string
  course_name: string
  class_index: number
  code: string
  message: string
  blockers: {
    kind: 'room' | 'instructor' | 'rule'
    course_code: string
    class_index: number
    room_code: string
    day: number
    hour: number
    duration_hours: number
  }[]
}

/** One verified fix for a left-out class: a single change that, re-solved,
 *  places it. kind "none" means no single change works.
 *  Mirrors app/solver/whatif.py. */
export interface Fix {
  course_id: number
  course_code: string
  class_index: number
  kind: 'shorten' | 'widen_availability' | 'room_like' | 'new_room' | 'drop_rule' | 'none'
  message: string
  /** Classes placed after the change. */
  placed: number
}

export const REASON_LABELS: Record<string, string> = {
  capacity: 'Room too small',
  essential_equipment: 'Missing equipment',
  capacity_and_equipment: 'No room fits',
  no_block: 'Class too long',
  availability: 'Instructor availability',
  no_instructor: 'No instructor',
  room_contention: 'Rooms taken',
  instructor_contention: 'Instructor busy',
  contention: 'Rooms and instructor busy',
  rule: 'Ruled out by your rule',
  rule_contention: 'Kept apart by your rule',
  same_course_day: 'Needs another day',
  time_limit: 'Solver ran out of time',
}

export interface PenaltyBreakdown {
  S1_morning: number
  S2_preferred_day: number
  S3_equipment: number
  S4_room_type: number
  S1_morning_count: number
  S2_preferred_day_count: number
  S3_equipment_count: number
  S4_room_type_count: number
}

export interface Schedule {
  id: number
  name: string | null
  algorithm: string
  status: ScheduleStatus
  hard_violations: number
  soft_score: number | null
  optimality_gap: number | null
  solve_seconds: number | null
  weights: {
    w1_morning: number
    w2_preferred_day: number
    w3_equipment: number
    w4_room_type: number
  }
  message: string | null
  created_at: string | null
  assignment_count: number
  unscheduled_count: number
  /** Classes placed plus classes left out. */
  class_count: number
  assignments?: Assignment[]
  unscheduled?: Unscheduled[]
  diagnostics?: {
    num_variables: number
    pruned_triples: number
    penalty_breakdown: PenaltyBreakdown
  }
}

export interface Grid {
  schedule: Schedule
  unscheduled: Unscheduled[]
  hours: number[]
  days: number[]
  grid: Record<string, Record<string, Assignment[]>>
}

/* ---- write payloads -------------------------------------------------
   The shape you SEND differs from the shape you GET back: requirements go
   out as {equipment_id, is_essential} and come back enriched with code/name. */

export interface EquipmentRequirementInput {
  equipment_id: number
  is_essential: boolean
}

export interface TeacherInput extends Partial<Preferences> {
  instructor_id: number
}

export type CourseInput =
  Partial<Omit<Course, 'equipment_requirements' | 'instructors' | 'instructor_ids'>> & {
    equipment_requirements?: EquipmentRequirementInput[]
    instructors?: TeacherInput[]
    /** "I have seen the similar courses; this one is different." */
    confirm_similar?: boolean
  }

export type RoomInput = Partial<Omit<Room, 'equipment'>> & {
  equipment_ids?: number[]
}

// ---- the coordinator's own rules (backend/app/api/rules.py) ----

export type RuleKind = 'forbid_times' | 'only_times' | 'different_days' | 'no_overlap'
export type RuleTarget = 'all' | 'course' | 'instructor' | 'room' | 'session_type'

export interface Rule {
  id: number
  name: string
  kind: RuleKind
  /** true: must hold. false: a preference charged `weight` when broken. */
  hard: boolean
  weight: number
  enabled: boolean
  target: RuleTarget
  /** Ids of the target (session type names for that target); the courses to
   *  keep apart for the two course-set kinds. */
  ids: (number | string)[]
  slot_ids: number[]
  /** What `ids` stand for, for display. */
  labels: string[]
}

export type RuleDraft = Pick<Rule, 'name' | 'kind' | 'hard' | 'weight' | 'target' | 'ids' | 'slot_ids'>
  & { id?: number }

interface CheckSide { placed: number; classes: number; soft_score: number; proven: boolean }

/** What a rule would do, from two real solver runs. */
export interface RuleCheck {
  verdict: 'ok' | 'partly' | 'blocks' | 'no_effect'
  summary: string
  applies_to: number
  /** Times the schedule with the rule breaks it (soft rules). */
  broken: number
  before: CheckSide
  after: CheckSide
  lost: { course_code: string; course_name: string; class_index: number; code: string; message: string }[]
  /** false: a solve hit the time limit, numbers may be off by a class or two. */
  certain: boolean
  /** AI wording of the result; null when unavailable. */
  advice: string | null
}

// ---- the fixing agent (backend/app/agent.py) ----

/** A change the agent may propose. Only these three kinds exist. */
export type AgentChange = (
  | { type: 'add_availability'; instructor_id: number; slot_ids: number[] }
  | { type: 'set_weight'; name: string; value: number }
  | { type: 'set_rule_weight'; rule_id: number; value: number }
) & { label: string }

interface PlanSide { placed: number; classes: number; soft_score: number }

export interface AgentPlan {
  before: PlanSide
  /** With every proposed change, from a solver run. */
  after: PlanSide
  changes: AgentChange[]
  /** Classes still left out with every change applied. */
  left_out: { course_id: number; course_code: string; class_index: number; code: string; message: string }[]
  explanation: string
  /** What the agent tried on the way. */
  steps: (PlanSide & { changes: string[] })[]
}
