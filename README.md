# Cloud Task API

[![CI](https://github.com/awadkalla2000/cloud-task-api/actions/workflows/ci.yml/badge.svg)](https://github.com/awadkalla2000/cloud-task-api/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688)
![License](https://img.shields.io/badge/license-MIT-green)

Production-ready FastAPI task management service with PostgreSQL, JWT auth, Docker, and pytest.

Users register, sign in with a JWT, and manage **projects** and **tasks** with status, priority, due dates and tags.
The task list supports filtering, full-text search, severity-aware sorting and pagination. Every query is scoped to
the signed-in user, so one user can never see or change another user's data.

## Features

- **JWT authentication**: register, login and `/auth/me`, with bcrypt password hashing (SHA-256 pre-hash so long passphrases stay fully significant)
- **Strict ownership checks**: other users' resources return `404` so their existence is never leaked
- **Projects CRUD** with per-user unique names and name search
- **Tasks CRUD** with status, priority, due date, tags, `completed_at` tracking and moving tasks between projects
- **Rich listing**: filter by project, status, priority, tag and due-date range; search title and description; sort by priority (by severity, not alphabet), due date (empty dates last), title, status or timestamps; paginate
- **Observability**: `X-Request-ID` on every response, structured JSON logs with request correlation and duration, JSON `500` responses that never leak internals
- **`/health`** endpoint with a database check (returns `503` when the database is down)
- **Zero-config local dev** on SQLite, **PostgreSQL** in Docker, **Alembic** migrations
- **63 pytest tests** covering auth, authorization boundaries, CRUD, filtering, pagination and error handling (~96% coverage)

## Architecture

```mermaid
flowchart LR
    Client([Client / Swagger UI]) -->|HTTPS + Bearer JWT| MW[Request ID and logging middleware]
    MW --> Routers

    subgraph API["FastAPI app"]
        Routers["Routers<br/>app/api/routes"] --> Deps["Dependencies<br/>auth + DB session"]
        Routers --> Schemas["Pydantic v2 schemas<br/>app/schemas"]
        Routers --> Services["Services<br/>app/services"]
        Services --> Models["SQLAlchemy 2.0 models<br/>app/models"]
        Deps --> Security["JWT + bcrypt<br/>app/core/security.py"]
    end

    Models --> DB[(PostgreSQL / SQLite)]
    Alembic[Alembic migrations] --> DB
```

```mermaid
erDiagram
    USER ||--o{ PROJECT : owns
    PROJECT ||--o{ TASK : contains
    TASK ||--o{ TASK_TAG : has
    USER { int id string email string hashed_password bool is_active }
    PROJECT { int id int owner_id string name text description }
    TASK { int id int project_id string title string status string priority date due_date datetime completed_at }
    TASK_TAG { int id int task_id string name }
```

## Project structure

```
app/
  api/            # routers and dependencies (auth, DB session)
    routes/       # auth, projects, tasks, health
  core/           # config, database, security, logging, middleware, exceptions
  models/         # SQLAlchemy models: User, Project, Task, TaskTag
  schemas/        # Pydantic request/response models
  services/       # business logic and queries
  main.py         # application factory
alembic/          # database migrations
tests/            # pytest suite
```

## Quickstart

### Option 1: local (SQLite, no setup)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env              # optional
uvicorn app.main:app --reload
```

Open the interactive docs at http://localhost:8000/docs.

### Option 2: Docker (API + PostgreSQL)

```bash
docker compose up --build
```

The API container runs `alembic upgrade head` before starting, then serves on http://localhost:8000.

### Try it

```bash
# Register and log in
curl -s -X POST localhost:8000/api/v1/auth/register -H "Content-Type: application/json" \
  -d '{"email": "dev@example.com", "password": "Passw0rd123", "full_name": "Dev User"}'

TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/login -H "Content-Type: application/json" \
  -d '{"email": "dev@example.com", "password": "Passw0rd123"}' | python -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

# Create a project and a task
curl -s -X POST localhost:8000/api/v1/projects -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"name": "Platform"}'

curl -s -X POST localhost:8000/api/v1/projects/1/tasks -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"title": "Add rate limiting", "priority": "high", "due_date": "2027-01-15", "tags": ["api", "security"]}'

# Urgent and high-priority open tasks tagged "api", most severe first
curl -s "localhost:8000/api/v1/tasks?status=todo&status=in_progress&priority=high&priority=urgent&tag=api&sort=priority&order=desc" \
  -H "Authorization: Bearer $TOKEN"
```

## API reference

| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Service and database health |
| POST | `/api/v1/auth/register` | Create an account |
| POST | `/api/v1/auth/login` | Exchange email and password for a JWT |
| GET | `/api/v1/auth/me` | Current user |
| GET | `/api/v1/projects` | List projects (`q`, `page`, `page_size`) |
| POST | `/api/v1/projects` | Create a project |
| GET / PATCH / DELETE | `/api/v1/projects/{id}` | Read, update or delete a project (deleting removes its tasks) |
| POST | `/api/v1/projects/{id}/tasks` | Create a task in a project |
| GET | `/api/v1/tasks` | List tasks with filters, search, sorting and pagination |
| GET / PATCH / DELETE | `/api/v1/tasks/{id}` | Read, update (including moving projects) or delete a task |

**Task list query parameters:** `project_id`, `status` (repeatable: `todo`, `in_progress`, `blocked`, `done`),
`priority` (repeatable: `low`, `medium`, `high`, `urgent`), `tag`, `q`, `due_after`, `due_before`,
`sort` (`created_at`, `updated_at`, `due_date`, `priority`, `title`, `status`), `order` (`asc`, `desc`),
`page`, `page_size` (max 100).

List responses use one pagination envelope:

```json
{ "items": [], "total": 0, "page": 1, "page_size": 20, "pages": 0 }
```

Errors always return JSON with the request ID for tracing:

```json
{ "detail": "Task not found", "request_id": "5f0c2d8e9b7a4f1e8d3c2b1a0f9e8d7c" }
```

## Running tests

```bash
pytest                      # run the suite
pytest --cov                # with coverage report
ruff check . && ruff format --check .
```

Tests run against an isolated in-memory SQLite database that is rebuilt for every test, so no services are required.

## Configuration

All settings come from environment variables or a `.env` file (see [`.env.example`](.env.example)).

| Variable | Default | Notes |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./cloud_tasks.db` | e.g. `postgresql+psycopg://user:pass@host:5432/db` |
| `AUTO_CREATE_TABLES` | `true` | Set `false` when using Alembic |
| `JWT_SECRET_KEY` | dev-only value | **Required** when `ENVIRONMENT=production` (the app refuses to start otherwise) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Token lifetime |
| `BCRYPT_ROUNDS` | `12` | Password hashing cost |
| `LOG_LEVEL` / `LOG_JSON` | `INFO` / `true` | Structured JSON logs to stdout |
| `CORS_ORIGINS` | `[]` | JSON list of allowed origins |

## Database migrations

```bash
alembic upgrade head                              # apply migrations
alembic revision --autogenerate -m "add column"   # create a new migration after model changes
alembic check                                     # confirm models and migrations are in sync
```

## License

[MIT](LICENSE) © 2026 Alla Awad
