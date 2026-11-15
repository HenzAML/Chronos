# Login, roles and the instructor portal — design (2026-11-16)

Two roles: **academic coordinator** (everything the website does today) and **instructor**
(own, separate screens). Built in four parts, in order, each with tests.

## Decisions (made by the user, 2026-11-16)

| Topic | Decision |
|---|---|
| Login | Supabase Auth (reverses "no Supabase client libraries" for the frontend only) |
| Coordinators | First one by script; after that a coordinator promotes users on a Users screen |
| Duplicate courses | Same code after normalising = blocked. Similar = warning, "create anyway" allowed |
| Instructors per course | Several. A class needs all of them free |
| Preferences | Per course (mornings, preferred days). Availability stays per person |
| Instructor course edits | Go to a coordinator for approval. Instructors can never delete a course |
| New course / joining a course | Immediate, no approval |
| Existing instructor records | Linked by email at sign-up |
| Email confirmation | Off. So a link to an existing record waits for a coordinator to confirm it |
| Instructor timetable | Full timetable, read-only |

## Part 1 — login and roles

**Flow.** The browser signs up / signs in against Supabase Auth (`@supabase/supabase-js`) and
sends the access token as `Authorization: Bearer` on every `/api` call. Flask verifies the
token (PyJWT; the project's public ES256 keys from
`<SUPABASE_URL>/auth/v1/.well-known/jwks.json`, or an HS256 `SUPABASE_JWT_SECRET` when set —
used by the tests). Flask never talks to Supabase Auth otherwise. Roles live in our own
table, not in the token.

**Table `app_user`**: `auth_id` (token `sub`, unique), `email`, `name`, `phone`,
`role` (`instructor` | `coordinator`), `instructor_id` (unique, nullable),
`claim_instructor_id` (nullable), `created_at`. Row level security on, like every table.

**First request of a new account** creates the row from the token (`email`, and `name` /
`phone` from the sign-up metadata — profile data only, never used for permissions):

- An instructor record with the same email and no account → `claim_instructor_id` is set and
  the account waits. A coordinator approves (account takes over the record, its courses and
  availability) or rejects (a fresh instructor record is made).
- Otherwise a fresh instructor record is made and linked.

**Rules**, one check before every `/api` request (`/api/health` stays open):

- No or bad token → 401.
- Coordinator → everything.
- Instructor → `/api/me/*`, and `GET` on courses, equipment, time slots and schedules.
  Everything else → 403. An account waiting for a claim can only `GET /api/me`.

**Endpoints**: `GET/PATCH /api/me` (name, phone); `GET /api/users`,
`PATCH /api/users/<id>` (`role`; not your own), `POST /api/users/<id>/claim`
(`{"approve": true|false}`). `backend/scripts/make_coordinator.py <email>` for the first
coordinator (the person signs up first).

**Website**: sign-in / sign-up page; coordinators get today's screens plus **Users**;
instructors get the portal (part 2); a waiting account sees a "waiting for a coordinator"
screen. Sign out in the sidebar.

## Part 2 — instructor portal, several instructors, duplicates

**Several instructors.** Table `course_instructor` (`course_id`, `instructor_id`) replaces
`course.instructor_id` (migration copies the data). API: a course has `instructor_ids` and
`instructors`. Solver: a block is usable only when every instructor is available (H5); the
class occupies every instructor's time (H3); S1/S2 are counted once per instructor. Reasons
and what-if fixes name the instructor that blocks. A course with no instructor is left out
with reason `no_instructor`.

**Duplicates.** `code_key` = the code in upper case without anything but letters and digits
(`CSC-499`, `csc 499` → `CSC499`). A unique database index on it, so two requests at once
cannot both win. On create, and on a code change:

- same `code_key` → 409 `duplicate_course`, with the existing course.
- similar → 409 `similar_course` with the matches, unless the request says
  `confirm_similar: true`. Similar = names at least 85% alike, or the same number with a
  similar letter prefix (`CS499` / `CSC499`). `CSC498` / `CSC499` alone is not "similar":
  neighbouring course numbers are normal and would warn on every course.

`GET /api/courses/similar?code=&name=` gives the same answer for the live warning in forms.

**Instructor endpoints** (`/api/me/...`): `PUT availability`; `GET courses`;
`POST courses` (create, with the duplicate rules, self as instructor); `POST courses/<id>/join`;
`DELETE courses/<id>` (leave — the course stays).

**Screens**: My courses (add: type a code → pick the existing course to join, or create a
new one), Availability, Timetable (full, read-only), Profile.

## Part 3 — per-course preferences

`course_instructor` gets `prefer_morning` and `preferred_days`; the migration copies each
instructor's current values to all their courses and drops the two columns from
`instructor`. `PUT /api/me/courses/<id>/preferences`. The solver reads S1/S2 per
(course, instructor). The coordinator's Instructors screen loses the two controls; the
Courses screen shows them per instructor.

## Part 4 — approval of course edits

Table `course_change_request`: `course_id`, `user_id`, `changes` (JSON: the edited fields and
equipment requirements), `status` (`pending` | `approved` | `rejected`), `created_at`,
`decided_at`, `decided_by`. An instructor's edit of a course they teach
(`PATCH /api/me/courses/<id>`) stores a request and changes nothing; a new request replaces
their earlier pending one for that course. Coordinator: `GET /api/change-requests`,
`POST /api/change-requests/<id>/approve | reject`. Approve applies the changes with the same
validation as a coordinator edit, including the duplicate rules. Screens: a Requests page for
coordinators (old → new per field); a "waiting for approval" note on the instructor's course.

## Tests

Backend: pytest, tokens signed with a test secret. Browser: Playwright with a small fake of
the Supabase Auth endpoints (sign-up, sign-in, refresh, sign-out) so the real
`supabase-js` code runs without the hosted project.

## Not included

Password reset and email-change screens, email confirmation, phone verification, audit log,
per-course availability, sections of a course, approval for new courses or for joining.
