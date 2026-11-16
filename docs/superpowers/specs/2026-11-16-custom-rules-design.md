# Custom rules: coordinators add their own hard and soft constraints

Date: 2026-11-16. Status: decided with the user, built in the same session.

## What the user asked for

Coordinators add constraints from the website, hard or soft, and the solver follows them.
Before saving, the website says whether the rule would work. OpenRouter may be used.

## Decisions (the user's answers)

- Only coordinators add rules.
- A form with fixed rule types. **No AI-written solver code.** Adding rules must not break
  the solver or slow it down.
- "Would it work" comes from a **real solver run**; the AI only words the result and
  suggests alternatives.
- The AI suggests only. Nothing is saved until the coordinator presses Save.

## Rule types

| Kind | Meaning | Applies to |
|---|---|---|
| `forbid_times` | Classes must not touch the ticked time slots | all classes, or chosen courses, instructors, rooms, session types |
| `only_times` | Classes must lie fully inside the ticked time slots | same |
| `different_days` | No two classes of the chosen courses on the same day | 2 or more courses |
| `no_overlap` | No two classes of the chosen courses at the same hour | 2 or more courses |

Every rule has a name (shown in messages), is **hard** ("must") or **soft** ("prefer", with a
weight 0-100), and can be switched off without deleting it.

Not built: "must use this room", "at most N classes a day", student groups, free-form rules.

## Data

Table `rule`: `name`, `kind`, `hard`, `weight`, `enabled`, `target`
(`all` / `course` / `instructor` / `room` / `session_type`), `ids` (JSON list: ids, or session
type names), `slot_ids` (JSON list), `created_at`. Row level security on.

Ids are kept in JSON, not foreign keys: a deleted course or slot simply drops out of the rule.
Time slot ids are stable (the grid generator keeps existing slots).

## Solver

`Problem.rules` holds plain `Rule` dataclasses (enabled rules only). With no rules the model
is exactly the one before this change.

- Time rules, hard: the broken (class, room, start) options are **not created** (pruning,
  like H4-H6). The model gets smaller, never bigger.
- Time rules, soft: the weight is added to the option's penalty. No new variables.
- Course-set rules, hard: one `AddAtMostOne` per day (`different_days`) or per time slot
  (`no_overlap`) over the chosen courses' options. Same shape as H2/H3.
- Course-set rules, soft: one integer per day or slot counting the classes beyond the first;
  the objective subtracts `weight x count`. `BIG` grows by the worst case so that placing a
  class still always beats any preference.

`rule_violations(problem, placements)` counts breaches from a finished schedule in plain
Python. It gives the soft-rule numbers in the result and is the independent check the tests
use for hard rules (count must be 0).

Reasons for left-out classes:

- `rule`: every room and time the class could use is ruled out by named hard rules.
- `rule_contention`: the times left are taken by classes the rule keeps it apart from.
- Other contention messages add which rules narrowed the class's times.

What-if fixes get one more candidate: "Switch off the rule X", verified by a re-solve like
the others.

## The check

`POST /api/rules/check` with a draft rule (and its `id` when editing). The server solves
twice with the current data, without saving anything: once with the saved rules (minus the
one being edited) and once with the draft added. Each solve is capped at 15 s.

It answers with: classes placed before and after, the classes the rule would leave out (with
reasons), how many classes the rule applies to, how often a soft rule would be broken, a
verdict (`ok`, `partly`, `blocks`, `no_effect`), and a fixed-wording summary.

Then `app/ai.py` sends that result (rule, numbers, reasons) to OpenRouter and gets back a
short plain explanation with one or two alternatives. It goes in `advice`. If there is no
key, or the call fails or takes over 20 s, `advice` is null and the page shows the fixed
summary alone. The AI never decides the verdict.

Settings in `.env`: `OPENROUTER_API_KEY`, optional `OPENROUTER_MODEL`
(default `anthropic/claude-haiku-5.5`). The key is used by Flask only.

## API (coordinator only)

`GET /api/rules`, `POST /api/rules`, `PATCH /api/rules/<id>`, `DELETE /api/rules/<id>`,
`POST /api/rules/check`.

## Website

Constraints page, new panel "Your rules": list with on/off, edit, delete; "Add a rule"
opens a form (name, kind, must/prefer and weight, who it applies to, time grid or course
list) with **Check this rule** and **Save**.

## Tests

Solver tests for each kind, hard and soft, each target, reasons, the what-if fix; API tests
for validation, roles, check (AI stubbed); `ai.py` with a stubbed HTTP call; one browser test
adding a rule and generating. Timing compared on the seed data with and without rules.
