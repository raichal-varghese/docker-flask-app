# Flask Task API

A production-style REST API for managing tasks, built with Flask, PostgreSQL, and Redis, fully containerized with Docker and orchestrated by Docker Compose.

This project is intentionally a bit more complex than a "hello world" Flask app — it demonstrates the application factory pattern, JWT authentication, database migrations, Redis caching, multi-stage Docker builds, and multi-service orchestration.

---

## Features

- **JWT-based authentication** — register, log in, and use a Bearer token to access protected endpoints.
- **Task CRUD** — create, read, update, and delete tasks with status and priority.
- **Per-user data isolation** — each user only sees their own tasks.
- **Redis read caching** — task lists are cached per user with automatic invalidation on writes.
- **PostgreSQL persistence** — relational storage via SQLAlchemy ORM.
- **Health and readiness probes** — `/health` (liveness) and `/health/ready` (DB + Redis check).
- **Database migrations** — Flask-Migrate (Alembic) for schema versioning.
- **Multi-stage Docker build** — small final image, no build toolchain in production.
- **Docker Compose stack** — Flask + Postgres + Redis + pgAdmin in one command.
- **Non-root container user** — runs as `appuser`, not root.
- **Container healthchecks** — Compose waits for Postgres and Redis to be healthy before starting the app.

---

## Tech stack

| Layer          | Choice                          |
| -------------- | ------------------------------- |
| Web framework  | Flask 3                         |
| ORM            | SQLAlchemy + Flask-Migrate      |
| Auth           | Flask-JWT-Extended              |
| Validation     | Marshmallow                     |
| Database       | PostgreSQL 16                   |
| Cache          | Redis 7                         |
| WSGI server    | Gunicorn                        |
| Containers     | Docker (multi-stage)            |
| Orchestration  | Docker Compose                  |
| DB admin UI    | pgAdmin 4                       |

---

## Project structure

```
flask-task-api/
├── app/
│   ├── __init__.py        # Application factory
│   ├── config.py          # Environment-driven configuration
│   ├── extensions.py      # SQLAlchemy / JWT / Redis instances
│   ├── models.py          # User and Task models
│   └── routes/
│       ├── auth.py        # /api/auth/register, /api/auth/login
│       └── tasks.py       # /api/tasks CRUD + stats
├── tests/
│   └── test_api.py        # Pytest smoke tests
├── wsgi.py                # Gunicorn entry point
├── requirements.txt
├── Dockerfile             # Multi-stage build
├── docker-compose.yml     # Web + DB + Redis + pgAdmin
├── .dockerignore
├── .env.example
├── .gitignore
└── README.md
```

---

## Quick start

### Prerequisites

- Docker 24+ and Docker Compose v2

### Run it

```bash
git clone <your-repo-url>
cd flask-task-api

# Optional: set custom secrets
cp .env.example .env
# edit .env and replace the SECRET_KEY / JWT_SECRET_KEY values

docker compose up --build
```

That's it. After the build finishes you'll have:

| Service   | URL                       | Notes                                 |
| --------- | ------------------------- | ------------------------------------- |
| Flask API | http://localhost:5000     | The application                       |
| Postgres  | localhost:5432            | user `taskuser`, password `taskpass`  |
| Redis     | localhost:6379            |                                       |
| pgAdmin   | http://localhost:5050     | login `admin@example.com` / `admin`   |

Stop everything with `docker compose down`. Use `docker compose down -v` to also wipe the database and Redis volumes.

---

## API reference

All JSON. Protected endpoints require an `Authorization: Bearer <token>` header.

### Auth

#### `POST /api/auth/register`

```json
{ "username": "alice", "email": "alice@example.com", "password": "supersecret" }
```

Returns `201` with the created user.

#### `POST /api/auth/login`

```json
{ "username": "alice", "password": "supersecret" }
```

Returns `200` with `{ "access_token": "...", "user": {...} }`. The token expires in one hour.

### Tasks (protected)

| Method  | Path                  | Purpose                                  |
| ------- | --------------------- | ---------------------------------------- |
| GET     | `/api/tasks`          | List all of the current user's tasks     |
| GET     | `/api/tasks/<id>`     | Fetch a single task by id                |
| POST    | `/api/tasks`          | Create a new task                        |
| PATCH   | `/api/tasks/<id>`     | Partial update                           |
| DELETE  | `/api/tasks/<id>`     | Delete a task                            |
| GET     | `/api/tasks/stats`    | Counts grouped by status                 |

Task body (create):

```json
{
  "title": "Write the README",
  "description": "Explain the project clearly",
  "status": "in_progress",
  "priority": "high"
}
```

`status` ∈ `pending | in_progress | completed`, `priority` ∈ `low | medium | high`.

### Health

| Path             | Meaning                                              |
| ---------------- | ---------------------------------------------------- |
| `/health`        | Liveness — the process is up                         |
| `/health/ready`  | Readiness — DB and Redis are reachable (`200`/`503`) |

---

## Try it with curl

```bash
# Register
curl -X POST http://localhost:5000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","email":"a@b.com","password":"supersecret"}'

# Log in and capture the token
TOKEN=$(curl -s -X POST http://localhost:5000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"supersecret"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# Create a task
curl -X POST http://localhost:5000/api/tasks \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title":"ship it","priority":"high"}'

# List tasks (note `cached: false` on first call, `true` on subsequent calls)
curl -H "Authorization: Bearer $TOKEN" http://localhost:5000/api/tasks
```

---

## How the pieces fit together

1. **Docker Compose** boots four containers on a private bridge network.
2. **Postgres** and **Redis** start first; their healthchecks gate the **web** container's startup so Flask never tries to connect before they're ready.
3. The **web** container, built from the multi-stage `Dockerfile`, runs Gunicorn with four worker processes serving `wsgi:app`.
4. On startup, `wsgi.py` calls the **application factory** in `app/__init__.py`, which loads config, initialises extensions (SQLAlchemy, JWT, Redis), registers blueprints, and ensures the database schema exists.
5. Incoming requests hit a **blueprint** (`auth` or `tasks`), are validated with **Marshmallow**, authorised with **JWT**, and either read from **Redis** (cache hit) or fall through to **Postgres** via SQLAlchemy.
6. Writes invalidate the user's cache key so the next read sees fresh data.

---

## Local development without Docker

If you'd rather run Flask directly while still using Compose for Postgres and Redis:

```bash
docker compose up -d db redis
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export FLASK_ENV=development
export DATABASE_URL=postgresql://taskuser:taskpass@localhost:5432/taskdb
export REDIS_HOST=localhost
python wsgi.py
```

---

## Running the tests

```bash
pip install -r requirements.txt
pytest -q
```

Tests use the `testing` config (in-memory SQLite) so no Postgres or Redis is needed.

---

## Production notes

This setup is a solid starting point but a few things should be tightened before exposing it to the public internet:

- Replace the dev secrets in `.env` with strong random values (`python -c "import secrets; print(secrets.token_hex(32))"`).
- Don't expose `5432` (Postgres) or `6379` (Redis) on the host — remove those `ports` entries from `docker-compose.yml` and let only the internal network reach them.
- Put a TLS-terminating reverse proxy (Nginx, Caddy, Traefik) in front of the web container.
- Use Flask-Migrate (`flask db migrate`, `flask db upgrade`) instead of `db.create_all()` once your schema is stable.
- Add rate limiting (e.g. Flask-Limiter) to the auth endpoints.
- Ship logs to a centralised collector and metrics to Prometheus.

---

## License

MIT — do whatever you want with it.
