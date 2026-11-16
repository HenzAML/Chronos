# Chronos — session handoff (2026-11-16, after the login and roles work)

Context for the next Claude session. Read this first, then `CHRONOS_CONTEXT.md` (project
reference, kept up to date) and the two designs in `docs/superpowers/specs/`:
`2026-11-14-partial-schedules-design.md` (solver),
`2026-11-16-rbac-instructor-portal-design.md` (login, roles, instructor screens) and
`2026-11-16-custom-rules-design.md` (coordinators' own constraints, AI wording).

## What Chronos is

University timetabling capstone (KMUTT SIT, CSC499, CS D-Day 2026). One developer.
Flask 3 + SQLAlchemy 2 + Alembic + PostgreSQL backend, Google OR-Tools CP-SAT solver,
React 19 + TypeScript + Vite frontend. Database and sign-in on Supabase.

## The user's goal

Demo scheduling "in any way possible", happy and unhappy path, with graceful errors.
The solver must never just say "impossible": it returns the best schedule it can, leaves the
conflicting classes out, and says specifically why each was left out and what to do.

## Decisions the user made (do not reopen)

Solver and setup:

- A course has `classes_per_week` (default 1, rarely 2). Each class is one continuous block of
  `duration_hours` in one room on one day. Two classes of a course fall on different days.
- Objective: place as many classes as possible first, then minimise the soft score.
- A twice-a-week course may be placed partially.
- Setup must work on Windows, macOS and Linux.
- Database: Supabase, used as plain Postgres through `DATABASE_URL`. Docker Postgres stays
  for the tests and as a local fallback.
- Hosting advice given: Vercel for the frontend, a normal server for Flask + OR-Tools. The
  user has NOT picked the backend host.
- Commit on `main`, do not push.
- Design: follow the real poster in `CSC499 - Capstone/Chronos Design/`.

Login and roles (2026-11-16):

- Sign-in: **Supabase Auth** (email + password). This reverses "no Supabase client
  libraries" for the frontend only; Flask still uses plain Postgres.
- Two roles. **Coordinator**: everything. **Instructor**: own separate screens.
- First coordinator by script; after that coordinators promote users on the Users page.
- Duplicate courses: same code in any spelling is blocked; a similar one is a warning that
  can be overruled.
- Several instructors per course; a class needs all of them free.
- Preferences (mornings, preferred days) are **per course**. Availability stays per person.
- An instructor's edit of a course needs a coordinator's approval. Creating a course and
  joining one are immediate. Instructors can never delete a course.
- A sign-up whose email matches an existing instructor record links to it. Email
  confirmation is **off** (the user's choice), so that link waits for a coordinator.
- Instructors see the full timetable, read-only.

Custom rules (2026-11-16, later the same day):

- Coordinators only. A form with fixed rule types; **no AI-written solver code**.
- "Would this rule work" = a real solver run; the AI (OpenRouter) only words the result
  and suggests. Nothing is saved until the coordinator presses Save.
- The user said: **do not use the superpowers skills**; Matt Pocock's skills if needed.

## Custom rules (built 2026-11-16, committed on `main`)

- Table `rule`, migration `f6b7d8e9a0c1`. `backend/app/api/rules.py`: CRUD and
  `POST /api/rules/check`. `backend/app/ai.py`: one OpenRouter call, no extra dependency.
- Kinds: `forbid_times`, `only_times`, `different_days`, `no_overlap`; hard or soft.
- Solver: `Problem.rules`; see the top of `solver/cpsat.py`. With no rules the model is the
  one from before. `rule_violations()` counts breaches from a finished schedule.
- Reasons `rule` and `rule_contention`; what-if fix `drop_rule`.
- Website: "Your rules" panel on the Constraints page (`frontend/src/pages/Rules.tsx`).
- `.env` holds `OPENROUTER_API_KEY` (the user's own key; git-ignored). Model:
  `OPENROUTER_MODEL`, default `anthropic/claude-haiku-5.5`. That model thinks by default
  and returned an empty answer until `reasoning: {enabled: false}` was sent.
- The check sends course codes, instructor names (inside the reasons) and the rule to
  OpenRouter. Tests never call it.
- Not built: "must use this room", "at most N classes a day", student groups, free-form
  rules, a rule typed in plain words. A schedule does not record which rules it used.

## Fix with AI: the fixing agent (built 2026-11-16, committed on `main`)

The user's decisions: the agent investigates and shows a **plan to approve** (tick boxes,
free-text instructions for a new plan); it may change **only instructor availability (H5)
and soft constraints**; a **trial timetable first**, and the changes are applied only after
the coordinator confirms; model **Gemini 3.8 Flash**.

- `backend/app/agent.py`: tool loop (at most 8 model turns) with two tools, `try_changes`
  (a real solve on a copy of the data) and `submit_plan`. Allowed changes, all checked by
  `clean()`: `add_availability`, `set_weight`, `set_rule_weight` (soft rules only). The
  plan's numbers come from solver runs; added slots the timetable does not use are removed
  (one solve with a heavy preference against the added slots).
- `backend/app/api/agent.py`: `POST /api/agent/plan` (saves nothing), `/trial` (saves a
  schedule named "Trial: AI plan (not applied)", data untouched), `/apply` (saves the
  changes, deletes the trial, generates "After AI plan"). Coordinator only.
- `backend/app/ai.py` `chat()`: `OPENROUTER_AGENT_MODEL` (default
  `google/gemini-3.8-flash`), `OPENROUTER_URL` (the browser tests point it at
  `e2e/fake-auth.mjs`, which also plays a scripted model).
- Website: "Fix with AI" next to "Find fixes" (`frontend/src/components/AgentPlan.tsx`).
- One live run on the conflict seed: 86 → 90 of 93 placed in 21 s, four instructors asked
  for 1-3 extra hours each. The three classes left need rooms or a shorter class, which the
  agent may not change and says so.
- The agent sends OpenRouter the left-out classes, their reasons, instructor names and
  availability. "Do not touch Dr. X" is followed by the model, not enforced by the server.
- Not built: changes to rooms, courses, hard rules or H2-H6 switches (the user excluded
  them); a history of applied plans; streaming progress while the agent works.

## What was built on 2026-11-16 (all committed on `main`, nothing pushed)

The user asked for four parts in order and then went to sleep ("do as much as you can
without my supervision"). All four are built. Parts 2 and 3 share one commit because they
change the same table and the same solver code.

### Part 1 — login and roles

- `backend/app/auth.py` — `guard()` runs before every `/api` request (`/api/health` is open).
  Verifies the Supabase access token with PyJWT: the project's public ES256 keys from
  `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`, or HS256 with `SUPABASE_JWT_SECRET` when
  that is set (tests only). Finds or creates the `app_user` row. Roles come from that table,
  never from the token.
- Rules: no/bad token 401. Coordinator: everything. Instructor: `/api/me/*` and `GET` on
  courses, equipment, time slots, schedules; everything else 403. An account waiting for a
  claim can only `GET /api/me`.
- `backend/app/api/me.py`, `users.py`; `backend/scripts/make_coordinator.py <email>`.
- Flask-JWT-Extended was unused and is removed; `PyJWT[crypto]` is pinned instead.
- Frontend: `src/api/supabase.ts` (client), `src/auth.tsx` (`AuthProvider`, `useAuth`,
  `useMe`), `pages/Login.tsx`, `pages/Users.tsx`, role-based routes in `App.tsx`, sign-out in
  the sidebar. `api/client.ts` sends the token on every request.
- `vite.config.ts` has `envDir: '..'`: the one `.env` at the repository root serves Flask and
  Vite. Flask reads `SUPABASE_URL` or `VITE_SUPABASE_URL`.

### Parts 2 and 3 — several instructors, per-course preferences, duplicates, instructor screens

- `course_instructor` (course, instructor, `prefer_morning`, `preferred_days`) replaces
  `course.instructor_id` and the two preference columns on `instructor`. Migration
  `d4f5b6c7e8a9` copies each instructor's old preferences to all their courses.
- Solver: `SolverCourse.teachers` (tuple of `Teacher`). H5 needs every instructor available,
  H3 books every instructor, S1/S2 count once per instructor per class. Reasons and what-if
  fixes name all instructors. A course with none: reason `no_instructor`.
- `backend/app/duplicates.py` — `code_key()` and `find()`. Unique index `uq_course_code_key`
  on the normalised code. API answers 409 with `error.code` `duplicate_course` or
  `similar_course` (overrule with `confirm_similar: true`). `GET /api/courses/similar` feeds
  the live warning in both course forms.
- Similar = names at least 85% alike with the same numbers in them, or the same course number
  with a similar letter prefix. `CSC498`/`CSC499` and `Calculus I`/`Calculus II` do not warn.
- Instructor endpoints in `me.py`: availability, my courses, create, join, leave,
  preferences.
- Frontend: `components/course.tsx` (`CourseFields`, `PrefsEditor`, `useMatches`,
  `MatchWarning`), `components/AvailabilityGrid.tsx`, `instructor/MyCourses.tsx`,
  `Availability.tsx`, `Profile.tsx`. Coordinator Courses form: several instructors, each
  with preferences. Coordinator Instructors page lost the two preference controls.

### Part 4 — approval of course edits

- `course_change_request`; `backend/app/api/change_requests.py`. `PATCH /api/me/courses/<id>`
  stores only the fields that differ, after validating them inside a rolled-back savepoint,
  and replaces the instructor's earlier pending request for that course.
- Coordinator: `GET /api/change-requests`, `POST .../approve`, `POST .../reject`,
  `pages/Requests.tsx` (now → requested per field). The instructor's course card shows a
  "waiting for approval" note.

### Migrations added

`c3e4a5b6d7f8` app_user → `d4f5b6c7e8a9` course_instructor + code key →
`e5a6c7d8f9b0` course_change_request → `f6b7d8e9a0c1` rule. Each new table has row level
security on. Tested on a
scratch local database seeded with the old schema: upgrade, solve (86/93, as before),
downgrade, upgrade again, and `flask db check` reports no difference from the models.

## What the user must do before it works against Supabase

1. In `.env`, paste the project's **publishable key** after `VITE_SUPABASE_KEY=`
   (Supabase Dashboard > Project Settings > API Keys). Never the secret key.
   `VITE_SUPABASE_URL` is already there.
2. Supabase Dashboard > Authentication > Sign In / Providers > Email: switch **Confirm
   email** off (the choice made). Left on, sign-up says "check your email" and Supabase's
   built-in sender is tightly rate-limited.
3. `PY -m flask --app wsgi db upgrade` — see "Not done" below: the four new migrations
   have NOT been run on the Supabase database.
4. Start both servers, sign up on the website, then
   `PY scripts/make_coordinator.py <that email>` and reload the page.

## Tests

- Backend: 90 pass (`PY -m pytest`). `test_solver.py`, `test_whatif.py` (no database);
  `test_api.py`, `test_auth.py`, `test_instructor_portal.py`, `test_change_requests.py`
  (Postgres `chronos_test`). API tests sign requests with a test secret; `client` is a
  coordinator, `login(email)` gives another account.
- Browser: 21 (`frontend/e2e`: `auth`, `instructor`, `pages`, `scheduling`). They run the
  real `supabase-js` against `e2e/fake-auth.mjs`, a small stand-in for the Supabase Auth
  endpoints (port 5003). `signIn` / `signInAsCoordinator` in `e2e/env.ts`.

## How to run

```bash
docker compose up -d                              # local Postgres: needed for tests only
# .env: DATABASE_URL, VITE_SUPABASE_URL, VITE_SUPABASE_KEY, OPENROUTER_API_KEY (optional)
# backend/   (Windows: .venv/Scripts/python, else .venv/bin/python)
PY -m pip install -r requirements.txt             # PyJWT[crypto] is new
PY -m flask --app wsgi db upgrade
PY scripts/seed.py --reset --conflict             # or --tight, or nothing
PY wsgi.py                                        # API on http://127.0.0.1:5001
PY scripts/make_coordinator.py you@example.com    # once, after signing up
PY -m pytest
# frontend/
npm install                                       # @supabase/supabase-js is new
npm run dev                                       # http://localhost:5173
E2E_BROWSER=msedge npm run test:e2e               # PowerShell: $env:E2E_BROWSER='msedge'
```

## Gotchas on this machine (Windows 11)

- Docker Desktop is often not running. Start it, wait for `docker info`, then `docker compose up -d`.
- Windows Application Control blocks Playwright's downloaded browsers (unsigned). Use the
  installed browser: `E2E_BROWSER=msedge` or `chrome`. Do not try to bypass the policy.
- Git Bash heredocs with mixed quotes or backticks fail to parse ("unexpected EOF"). Write
  files with the Write tool; put patch scripts in a file and run that.
- Dev servers started by a session die when the session ends; restart them.
- If a browser test run is killed, its servers can stay on ports 5002, 5003 and 5174 and
  the next run refuses to start. Find them with `netstat -ano` and stop them.
- A full browser run takes about 6 minutes: longer than a 10-minute tool timeout if several
  tests fail. Run it in the background.
- `.env` points at Supabase (session pooler); the local Docker line is kept as a comment.
  Tests always use local Docker Postgres.
- The first `flask db upgrade` against Supabase once failed with a misleading "No such
  command 'db'"; the retry worked. Retry once.
- A migration that adds a table must also enable row level security on it.

## Not done, not checked

- **The Supabase database is still on the old schema** (revision `b2d3f4a5c6e7`). The app
  on `main` will not run against it until `db upgrade` is run. Left for the user because it
  drops columns on the hosted database (data is copied first, and a downgrade exists).
- **Never run against real Supabase Auth.** The publishable key was not available, so
  sign-up, sign-in and token checking were exercised only with the fake and with test
  tokens. The real project's signing keys were fetched once and are ES256, which the code
  handles, but no real token has been verified.
- Nobody has looked at the new screens in a browser; Playwright assertions only. The
  sign-in page, instructor cards and Requests page were styled blind.
- Not built: password reset, email change, email confirmation flow, a way for an instructor
  to withdraw a request or see a rejected one, a badge with the number of waiting requests,
  highlighting the instructor's own classes on the timetable.
- If Supabase Auth cannot be reached, the API answers 401 "session is not valid" rather
  than saying the sign-in service is down.
- Deleting a user in the Supabase dashboard leaves their `app_user` row; there is no
  "remove user" on the Users page.
- Not tested: Firefox, Safari, macOS, Linux, phone-size screens.
- Lint: `oxlint` warns that `src/auth.tsx` and `src/components/course.tsx` export hooks and
  helpers next to components (fast refresh only). One older warning in `Timetable.tsx`.
- Older gaps still open: class detail box floats over the grid; a multi-hour class is one
  chip per hour; "Find fixes" takes 12-20 s; `docs/research/README.md` is stale; no
  deployment exists.
- `CSC499 - Capstone/` (personal documents) is committed. Check with the user before any push.

## Plan: what comes next (wait for the user)

1. User does the four setup steps above, reviews the new screens by hand, sends fixes.
2. Pick a backend host and deploy (Vercel for the frontend).
3. More AI wording through OpenRouter (the rule check has it; left-out classes and
   verified fixes on the dashboard do not).
4. Per-course priority: which classes to drop first when not all fit.

## How the user likes to work

- Short, plain answers ("caveman" style was requested). Say what was skipped or not checked.
- Smallest change that fully solves the task ("ponytail" mode): no extra features or abstractions.
- Asks for clarifying questions before big work, then is often away: batch questions, then build.
- Wants automated tests for everything.
