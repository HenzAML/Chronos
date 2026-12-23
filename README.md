# Chronos

Chronos builds a university course timetable. A coordinator enters courses, instructors,
rooms and time slots, and Chronos places every class without clashes. When a class cannot
be placed, it says why and suggests fixes.

It has three parts, all started by one command: a PostgreSQL database, a Flask API with the
OR-Tools solver, and a React website. Everything runs on your own machine, including the
accounts people sign in with.

## Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) or
  Docker Engine with Compose v2.24 or newer (Linux). It must be running.
- Git.
- Ports 8080 and 5432 free.

Python and Node are not needed: they run inside Docker.

## Install

### 1. Get the code

```bash
git clone https://github.com/HenzAML/Chronos.git
cd Chronos
```

### 2. Start Chronos

```bash
docker compose up -d --build
```

The first run downloads and builds everything, which takes a few minutes. Then check:

```bash
docker compose ps
```

You should see three services, `db`, `api` and `web`, all "Up". The API creates the
database tables by itself when it starts. No settings file is needed.

### 3. Load the sample data (optional)

```bash
docker compose exec api python scripts/seed.py --reset --conflict
```

This fills the database with 90 courses, 35 instructors, 9 rooms and 30 time slots. Ten of
the courses (`DEMO9xx`) are made so that they cannot all fit, to show how Chronos explains
problems.

**Warning:** `--reset` empties the timetable data first and turns every coordinator back
into an instructor. Skip this step to start with an empty system and enter your own data:
see [Starting empty](#starting-empty).

### 4. Create the first coordinator

1. Open <http://localhost:8080>.
2. Choose **New instructor? Create an account**, fill in the form and press
   **Create account**. You are now signed in as an instructor.
3. Make that account a coordinator (use the email you signed up with):

   ```bash
   docker compose exec api python scripts/make_coordinator.py you@example.com
   ```

4. Reload the page. The coordinator Dashboard appears.

Later coordinators are promoted on the **Users** page; this command is only for the first.

## Use it

With the sample data:

1. On the **Dashboard**, press **Generate schedule**. It finishes in a few seconds and
   places 86 of 93 classes.
2. The 7 classes left out are listed, each with the reason.
3. Press **Find fixes** to get changes that Chronos has checked with a real solver run.
4. Press **Open timetable** to see the weekly grid.
5. **Courses**, **Instructors**, **Rooms** and **Constraints** hold the data and the rules.

### Starting empty

If you skipped step 3, enter your own data first:

1. On the **Dashboard**, press **Create Monday to Friday, 08:00 to 17:00** to make the
   week's time slots.
2. On **Rooms**, press **New room** and give it a code and a capacity.
3. On **Instructors**, press **New instructor**, give a name, and tick when they can teach.
   A day's name ticks the whole day.
4. On **Courses**, press **New course** and give it a code, a name, the class length, the
   classes per week and its instructor.
5. Back on the **Dashboard**, press **Generate schedule**, then **Open timetable**.

Instructors sign up the same way and get their own screens: profile, availability and
courses.

## Stop, start, remove

```bash
docker compose stop        # stop; the data is kept
docker compose up -d       # start again
docker compose down -v     # remove everything, including the data and the accounts
```

After `git pull`, or after changing `.env`, run `docker compose up -d --build` again.

## Run the tests

```bash
docker compose exec -e TEST_DATABASE_URL=postgresql://chronos:chronos@db:5432/chronos_test api python -m pytest -q
```

The tests use their own database, `chronos_test`, and do not touch your data.

## Optional settings

Chronos needs no settings. For the two options below, copy `.env.example` to `.env`, fill
in the lines, and run `docker compose up -d --build`.

- **AI features.** "Fix with AI" and the AI wording of rule checks need an
  [OpenRouter](https://openrouter.ai/keys) key: `OPENROUTER_API_KEY=...`. Everything else
  works without it.
- **Sign-in with Supabase Auth** instead of Chronos's own accounts: set `VITE_SUPABASE_URL`
  and `VITE_SUPABASE_KEY` (the publishable key, never the secret key).

## Troubleshooting

| Problem | What to do |
|---|---|
| `docker compose` cannot connect to Docker | Start Docker Desktop and wait until it says it is running. |
| "port is already allocated" | Another program uses port 8080 or 5432. Stop it, or change the left-hand number under `ports:` in `docker-compose.yml`. |
| `make_coordinator.py` says "No account with email ..." | Sign up on the website first and open it once while signed in. Use the same email. |
| "User already registered" | That email has an account: choose **Have an account? Sign in**. |
| Something else | `docker compose logs api` shows the API's messages. |

## Before putting it on a network

This setup is for one machine. Chronos's own sign-in does not limit sign-in attempts and
anyone who can reach the site can create an instructor account, so put it behind the
organisation's HTTPS proxy and access rules, or use Supabase Auth, before opening it up.

## For developers

Running the API and website outside Docker, the browser tests, and the design notes are in
[CHRONOS_CONTEXT.md](CHRONOS_CONTEXT.md) ("Running it") and [HANDOFF.md](HANDOFF.md).
`docker compose up -d db` starts only the database.
