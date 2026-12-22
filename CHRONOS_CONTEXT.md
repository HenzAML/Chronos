# Chronos — Project Context

> Last revised: 2026-11-14 (partial schedules, multi-hour classes, cross-platform setup).
> See **Supervisor Notes** for the 2026-09-02 decisions and
> `docs/superpowers/specs/2026-11-14-partial-schedules-design.md` for the latest design.

## What it is
Web-based automated academic timetabling system using constraint programming.
Capstone project for Aung Moe Lin (ID: 66130500803), KMUTT School of IT.

## Stack
| Layer | Tech |
|---|---|
| Frontend | React + TypeScript |
| Backend | Python Flask (REST API) |
| Database | PostgreSQL on Supabase (since 2026-11-16), reached through `DATABASE_URL` only; tests use local Docker Postgres. Row level security is on for every table so the Supabase Data API cannot reach them |
| Solver | Google OR-Tools CP-SAT |

## Core Algorithm
A course meets `classes_per_week` times (default 1). Each class is one continuous block of
`duration_hours`, in one room, on one day. Two classes of one course fall on different days.

Decision variable: `x[class, r, t] ∈ {0,1}` — the class starts in room r at timeslot t

**Hard constraints (never broken):**
- H1: Each class scheduled **at most** once (see *Partial schedules*)
- H2: No room double-booking, for every hour a block covers
- H3: No instructor double-booking, for every hour a block covers. A class counts for
  every instructor of its course
- H4: Room capacity ≥ course enrollment
- H5: Every instructor of the course available for the whole block
- H6: Room provides every piece of equipment the course marks **essential**

**Soft objective (minimize):**
`Z = Σ [w1·S1(c,t) + w2·S2(c,t) + w3·S3(c,r) + w4·S4(c,r)] · x[c,r,t]`

| Term | Penalty for | Depends on | Weight |
|---|---|---|---|
| S1 | class after 12:00 when an instructor prefers mornings **for that course** | (c, t) | w1 |
| S2 | class on a day an instructor does not prefer **for that course** | (c, t) | w2 |
| S3 | each **preferred** (non-essential) equipment item the room lacks | (c, r) | w3 |
| S4 | room does not support the course's session type | (c, r) | w4 |

**Partial schedules:** the solver never answers "infeasible". It maximises
`Σ (BIG − penalty) · x`, where BIG exceeds every possible total penalty, so it first places
as many classes as it can and then minimises Z among those schedules. Classes that do not
fit are left out and stored in `Schedule.unscheduled`, each with a reason code, a readable
message and the classes blocking it (`backend/app/solver/explain.py`):

| Code | Meaning |
|---|---|
| `capacity`, `essential_equipment`, `capacity_and_equipment` | no room can ever hold the class |
| `no_block` | no day has that many consecutive slots |
| `availability` | instructor has no window long enough |
| `room_contention` | suitable rooms exist but other classes hold them |
| `instructor_contention` | the instructor is teaching in every window that fits |
| `contention` | a mix of the two above |
| `same_course_day` | no second day free for a twice-a-week course |
| `time_limit` | a free placement exists but the solver ran out of time |

Contention reasons describe what blocks the class in the schedule found; they do not prove
which single change fixes it. Verified fixes do: the "Find fixes" button calls
`POST /schedules/:id/suggestions`, which tries single changes per left-out class (shorten the
class, widen the instructor's availability, one more room like a blocking room, a room big
enough / with the essential equipment), re-solves a copy of the `Problem` for each, and
reports only changes that place the class and raise the total placed
(`backend/app/solver/whatif.py`). Computed on request, not stored.

S1 on a block: broken if any hour of the block is at 12:00 or later. S1 and S2 are charged
once per class for each instructor whose preference it breaks. Preferences belong to a
(course, instructor) pair, not to the instructor. A course with no instructor is left out
with reason `no_instructor`.

## Database Entities
| Entity | Purpose |
|---|---|
| `Course` | code, name, duration_hours (per class), classes_per_week, expected_students, **session_type**. One course per code whatever the spelling (unique index on the normalised code) |
| `CourseInstructor` | join: who teaches a course, with that instructor's `prefer_morning` and `preferred_days` **for that course** |
| `Instructor` | name, email |
| `InstructorAvailability` | (instructor, timeslot) rows — hard availability |
| `Room` | code, capacity, **capability flags** (see below) |
| `TimeSlot` | day, hour |
| `Equipment` | catalog of equipment types (projector, computers, whiteboard, …) |
| `RoomEquipment` | join: which equipment a room has |
| `CourseEquipmentRequirement` | join: course → equipment, with **`is_essential`** flag |
| `Schedule` | a generated run; `status` optimal / feasible / partial / failed; `unscheduled` JSON list |
| `CourseAssignment` | one placed class: Schedule + Course + class_index + Room + start TimeSlot + duration_hours |
| `ConstraintConfig` | singleton (id=1) backing the Constraints page: H2–H6 toggles, w1–w4, solver time limit |
| `User` (`app_user`) | a login: `auth_id` (Supabase Auth user), email, name, phone, `role` (`instructor` / `coordinator`), `instructor_id`, `claim_instructor_id` (existing record waiting for a coordinator to confirm) |
| `CourseChangeRequest` | an instructor's edit of a course, `pending` / `approved` / `rejected` |
| `Rule` | a coordinator's own constraint: `kind`, `hard` or soft with `weight`, `enabled`, `target` + `ids`, `slot_ids` |

**Room capability flags** (multi-label — a room may support several):
`supports_lecture`, `supports_lab`, `supports_group`, `supports_seminar`, `supports_meeting`

**Equipment model:** each `CourseEquipmentRequirement` is either
- `is_essential = true` → enforced as **hard** constraint H6, or
- `is_essential = false` → contributes to **soft** penalty S3, one unit per missing item.

## Key Relations
- Course → Instructor (many-to-many via `CourseInstructor`, carries the preferences)
- User → Instructor (one-to-one, optional)
- Course → Equipment (many-to-many via `CourseEquipmentRequirement`, carries `is_essential`)
- Room → Equipment (many-to-many via `RoomEquipment`)
- Instructor → TimeSlot (many-to-many via `InstructorAvailability`)
- Schedule → CourseAssignment (one-to-many)

## API Endpoints (to build)
- CRUD: `/courses`, `/instructors`, `/rooms`, `/timeslots`, `/equipment`
- `/instructors/:id/availability` — set availability grid
- `/rooms/:id/equipment` — set room equipment
- `/courses/:id/requirements` — set required equipment + essential flags
- Constraints: `/constraints` (weights w1–w4)
- Solver: `POST /generate` → runs CP-SAT, always returns a schedule, with `unscheduled` reasons when partial
- Results: `/schedules`, `/schedules/:id/assignments`
- Account: `GET/PATCH /me`, `PUT /me/availability`, `GET/POST /me/courses`,
  `POST /me/courses/:id/join`, `DELETE /me/courses/:id` (leave), `PUT /me/courses/:id/preferences`,
  `PATCH /me/courses/:id` (edit → change request)
- Coordinator: `/users` (role, claim), `/change-requests` (approve / reject)
- `GET /courses/similar?code=&name=` — duplicate check for forms
- Coordinator: `/rules` (list, create, edit, on/off, delete) and `POST /rules/check`
  (solves without and with a draft rule, saves nothing, adds AI wording)

## Frontend Pages
- **Dashboard** — stats overview, recent schedules, Generate button
- **Courses** — full CRUD; session type; equipment requirements w/ essential toggle
- **Instructors** — full CRUD; availability grid + preferences
- **Rooms** — full CRUD; capacity, capability flags, equipment
- **Constraints** — H1–H6 toggles, S1–S4 weight sliders (w1–w4)
- **Timetable** — weekly grid view of generated schedule
- **Requests** — instructors' course edits waiting for approval
- **Users** — roles; confirm an account's claim on an existing instructor record
- **Sign in / sign up**
- Instructor screens (`frontend/src/instructor/`): **My courses** (add, join, preferences,
  edit request), **Availability**, **Timetable** (read-only), **Profile**

## Users / Roles
- **Academic coordinator** — everything.
- **Instructor** — own profile, availability, courses and per-course preferences; reads the
  catalogue and the timetable. Course edits need a coordinator's approval; never deletes.

Sign-in is Supabase Auth (email + password, `@supabase/supabase-js` in the frontend) when
`VITE_SUPABASE_URL` is set. Without it (the Docker install in `README.md`), Flask itself
answers the same endpoints under `/api/auth/v1` (`backend/app/api/local_auth.py`, table
`local_account`), so the website is identical in both setups. Flask
verifies the access token on every `/api` request (`backend/app/auth.py`) and keeps roles in
`app_user`. Anyone can sign up and becomes an instructor. The first coordinator is made with
`backend/scripts/make_coordinator.py <email>`; after that coordinators promote on the Users
page. Emails are not confirmed, so an account whose email matches an existing instructor
record waits for a coordinator before it takes the record over.

**Custom rules** (`backend/app/api/rules.py`, solver side in `solver/problem.py` `Rule`):
coordinators add their own constraints on the Constraints page. Four kinds: `forbid_times`
and `only_times` (for all classes or chosen courses, instructors, rooms, session types),
`different_days` and `no_overlap` (for a set of courses). Each is hard ("must") or soft
("prefer", weight 0-100). Hard time rules prune options; soft ones add to the penalty;
course-set rules are one at-most-one (hard) or one counter (soft) per day or hour. A class a
hard rule leaves out gets reason `rule` or `rule_contention`, and "Switch off the rule" is a
verified fix. "Check this rule" runs the solver twice and OpenRouter (`backend/app/ai.py`,
`OPENROUTER_API_KEY`) only words the result. Design:
`docs/superpowers/specs/2026-11-16-custom-rules-design.md`.

**Fix with AI** (`backend/app/agent.py`, `api/agent.py`): when classes are left out, a
language model (OpenRouter, `OPENROUTER_AGENT_MODEL`) tries changes with real solver runs
and proposes a plan. It may only add instructor availability and change soft weights. The
coordinator ticks changes, sees a trial timetable (`POST /agent/trial`), then applies
(`POST /agent/apply`). Numbers always come from the solver.

**Duplicate courses** (`backend/app/duplicates.py`): the same code after dropping case,
spaces and punctuation (`CSC499` = `csc-499`) is refused, by the API and by a unique index.
A nearly identical name, or the same number with a similar letter prefix (`CS499` / `CSC499`),
is a warning that can be overruled. Design: `docs/superpowers/specs/2026-11-16-rbac-instructor-portal-design.md`.

## Solver Flow
1. Frontend sends constraint config → `POST /generate`
2. Flask builds CP-SAT model from DB data
3. OR-Tools solves → returns `x[c,r,t]` assignments (or reports infeasibility)
4. Results saved as `Schedule` + `CourseAssignment` rows
5. Frontend polls/receives schedule, renders timetable grid

## Schedule Output Fields
`schedule_id`, `algorithm`, `hard_violations`, `soft_score`, `optimality_gap`
- `optimality_gap = (Z - Z_LP) / Z_LP` — 0% means provably globally optimal

---

## Supervisor Notes (meeting before 2026-09-02)

| Note | Decision |
|---|---|
| Add room equipment availability as a soft constraint | Adopted, **with an `is_essential` flag**: essential → hard H6, preferred → soft S3 (per-item penalty) |
| Room suitability for group settings / meetings / seminars | Adopted as **multi-label capability flags** on `Room`, matched against `Course.session_type` → soft S4 |
| "Supabase is fine" | Supervisor is indifferent to the DB choice. ~~Not using Supabase~~ — changed 2026-11-16: Supabase hosts the database (plain Postgres connection, no Supabase client libraries) |
| Show end-to-end scheduling flow; login not needed yet | **Auth deferred.** `User` model, `/auth/*`, and login page are out of v1. v1 = full CRUD → Generate → Timetable |

### v1 scope (the end-to-end demo)
Full CRUD on Courses / Instructors / Rooms / TimeSlots / Equipment → set constraint weights →
Generate → view the timetable grid. No authentication.

### Test instances

`backend/scripts/seed.py` produces three profiles, all deterministic (RNG seed 20260902).
Courses are 1–3 hours long; some lectures meet twice a week.

| | rooms | slots | what it exercises |
|---|---|---|---|
| default (loose) | 20 | 45 | realistic faculty, lots of slack; every class placed |
| `--tight` | 9 | 30 | all of S1–S4 bind; every class still placed |
| `--conflict` | 9 | 30 | tight plus ten `DEMO9xx` courses that cannot all fit — one per reason code. Use for the unhappy-path demo |

### Priority order
1. ~~Models + first migration (11 tables, no `User`)~~ — **done 2026-09-02**, revision `6f50d42afae8`
2. ~~Seed script with realistic KMUTT-scale data~~ — **done 2026-09-02**, `backend/scripts/seed.py` (deterministic, with feasibility pre-flight)
3. ~~Port solver into `backend/app/solver/`, add H6 + S3 + S4~~ — **done 2026-09-03**
   (`problem.py` loader, `cpsat.py` model, `preflight.py` diagnostics, `service.py` orchestration)
4. ~~CRUD blueprints, then `POST /generate`~~ — **done 2026-09-03**, 38 routes under `/api`
   (`backend/app/api/`; dev server on **port 5001** — 5000 is taken by macOS AirPlay)
5. ~~Frontend: Timetable first, then the CRUD pages~~ — **done 2026-09-03**
   (`frontend/src/pages/`; React 19 + react-router, Vite proxies `/api` to Flask on 5001)

### Running it (Windows, macOS, Linux)

Needs Python 3.12, Node 20+, and Docker (or any Postgres server).

```bash
# once
cp .env.example .env                 # DATABASE_URL, VITE_SUPABASE_URL, VITE_SUPABASE_KEY
docker compose up -d                 # Postgres on localhost:5432
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
.venv/bin/python -m pip install -r requirements.txt       # macOS / Linux
```

Below, `PY` means `.venv/Scripts/python` on Windows and `.venv/bin/python` elsewhere.

```bash
# in backend/
PY -m flask --app wsgi db upgrade    # create / update tables
PY scripts/seed.py --reset --conflict   # or --tight, or nothing. Wipes accounts too
PY wsgi.py                           # API on http://127.0.0.1:5001
PY scripts/make_coordinator.py you@example.com   # after signing up on the website
PY scripts/generate.py               # optional: solve from the command line
PY -m pytest                         # tests (API tests use database chronos_test)

# in frontend/
npm install
npm run dev                          # http://localhost:5173
npx playwright install chromium      # once, for the browser tests
npm run test:e2e                     # browser tests; own servers + database chronos_e2e
                                     # if Windows blocks the download: set E2E_BROWSER=msedge (or chrome)
```

The API listens on 5001 because macOS AirPlay Receiver owns 5000. Open the site as
`localhost`, not `127.0.0.1`.

### Remaining

- ~~Verified what-if suggestions: "Find fixes" rerun on a partial schedule~~ — **done 2026-11-15**
- AI-written suggestions via OpenRouter, built on the stored reasons and verified fixes
- Per-course priority (which classes to drop first)
- Tests: solver (no database), API (Postgres), browser (Playwright, `frontend/e2e`). No component tests
- ~~Login and roles, instructor screens, duplicate courses, approval of edits~~ — **done 2026-11-16**
- Not built: password reset, email confirmation, email change, audit log
