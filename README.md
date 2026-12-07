# Books API

[![CI](https://github.com/tejaswi1510/books-api/actions/workflows/ci.yml/badge.svg)](https://github.com/tejaswi1510/books-api/actions/workflows/ci.yml)

A production-minded REST API built with **FastAPI**, with an **OpenAI-powered Q&A endpoint** that answers questions about a book catalogue. It started as a CRUD demo and is being built up, step by step, into a service that is secure, tested, observable and deployable. This README is honest about what is done today and what is planned next.

**Stack:** Python · FastAPI · Pydantic · SQLAlchemy · PostgreSQL · Alembic · Redis · Docker · GitHub Actions · OpenAI API · Pytest

---

## What it does today

**Books REST API**
- CRUD with filtering, search, sorting and pagination (`/api/v1/books`)
- Pydantic validation, consistent JSON error format, auto-generated OpenAPI docs (Swagger UI and ReDoc)
- Storage switchable by configuration: a CSV file for quick local use, or **PostgreSQL** via SQLAlchemy with **Alembic migrations**
- **Authentication:** JWT login (`/auth/login`, Argon2-hashed passwords) with `user` and `admin` roles (only admins can delete), plus API keys (`X-API-Key`) for service-to-service calls. Fail-closed, constant-time key comparison
- **Safe by configuration:** environment profiles that refuse to start with unsafe settings (weak JWT secret, `*` CORS origin in production), explicit CORS origins, and security headers (HSTS in production only)
- **Health checks:** `/health` (is the process alive) and `/ready` (can it reach Postgres and its data; `503` when it cannot)
- **Fast queries:** filtering, sorting and paging run in SQL, with trigram (`pg_trgm`) and B-tree indexes and a tuned connection pool. See [docs/indexes.md](docs/indexes.md)
- Request-ID middleware (`X-Request-ID`) and structured **JSON logging** option

**AI assistant (`POST /api/v1/assistant/ask`)**
- Sends the catalogue and the question to OpenAI and returns an answer grounded in the data, with the `sources` (book ids) it used, plus the `model` and `prompt_version`
- **Input guardrails:** blocks obvious prompt-injection attempts and control characters before any model call
- **Output guardrails:** the model must return JSON; answers that leak prompt text or key-like strings, are out of scope, or cite book ids that do not exist are replaced with a standard refusal
- **Rate limiting:** per-client and global sliding-window limits, with `429` and `Retry-After`. Over-limit calls never reach OpenAI. In memory for one process, or in **Redis** (atomic Lua script) so the limit holds across several API copies
- **Drift monitoring and evals:** a golden-set evaluation script compares answers against a saved baseline, and a warning is logged if the serving model changes

**Quality**
- 160+ Pytest tests at about 93% coverage, including integration tests against a real PostgreSQL. The AI tests use a **fake LLM**, so they never call OpenAI
- **CI on every pull request** (GitHub Actions): ruff lint and format, mypy, pytest with a Postgres service, and a Docker image build
- Pre-commit hooks (ruff, mypy, secret and `.env` guards) run before every commit

---

## Quick start

### Option A: Docker (whole stack, one command)

```bash
git clone https://github.com/tejaswi1510/books-api.git
cd books-api
cp .env.example .env
# add to .env:  POSTGRES_PASSWORD=<any long random string>
#               APP_JWT_SECRET_KEY=<python -c "import secrets; print(secrets.token_urlsafe(48))">
docker compose up --build
docker compose exec api python -m scripts.seed_db       # load the 12 sample books
docker compose exec api python -m scripts.create_user   # create a login (choose role admin)
```

This starts four services on a private network: **db** (PostgreSQL), **redis** (shared rate-limit counters), **migrate** (applies Alembic migrations, then exits) and **api**. Each service waits for the one it depends on to be healthy. The API is at http://localhost:8001/docs.

### Option B: run it directly with Python

```bash
git clone https://github.com/tejaswi1510/books-api.git
cd books-api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # then edit .env (see Configuration)
uvicorn app.main:app --reload
```

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Run the tests: `pytest -v`

### Configuration

All settings are environment variables with the `APP_` prefix, loaded from `.env` (never committed).

| Variable | Purpose |
|---|---|
| `APP_ENVIRONMENT` | `development`, `staging` or `production`. Production refuses unsafe settings |
| `APP_JWT_SECRET_KEY` | Signs login tokens (at least 32 characters) |
| `APP_CORS_ORIGINS` | Comma-separated browser origins allowed to call the API |
| `APP_REDIS_URL` | Shared rate-limit counters. When empty, counts are kept in memory |
| `APP_API_KEYS` | Comma-separated API keys for protected endpoints (several keys allow rotation) |
| `APP_OPENAI_API_KEY` | Enables the AI assistant. Without it the rest of the API works and the assistant returns `503` |
| `APP_OPENAI_MODEL` | Model name for the assistant |
| `APP_DATABASE_URL` | PostgreSQL URL. When empty, the app uses the CSV file |
| `APP_LOG_FORMAT` | `text` (default) or `json` |

See `.env.example` for the full list, including the rate-limit settings.

### Front end (React + TypeScript)

```bash
docker compose up                 # the API, on http://localhost:8001
cd frontend
cp .env.example .env              # optional: VITE_API_URL (defaults to http://localhost:8001)
npm install                       # Node 20.19+ or 22 recommended
npm run dev                       # http://localhost:5173
```

Vite, React and TypeScript, with a **typed API client** (`src/api/client.ts`) that mirrors the API's schemas. Features: login with JWT (token kept in `sessionStorage`), search, sort and paging, add and edit books for any logged-in user, and delete for admins only. The UI hides actions a user cannot perform, but authorisation is always enforced by the API (`401` and `403`). Checks: `npm run lint` and `npm run build`.

### Using PostgreSQL

```bash
# in .env:  APP_DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/books
alembic upgrade head          # create / update the schema
python -m scripts.seed_db     # load the seed CSV once
```

---

## API overview

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | none | Liveness check |
| GET | `/ready` | none | Readiness check (`503` if Postgres or data is unreachable) |
| POST | `/api/v1/auth/login` | none | Log in, get a JWT |
| GET | `/api/v1/auth/me` | token | Who am I |
| GET | `/api/v1/books` | none | List (filter, search, sort, paginate) |
| GET | `/api/v1/books/{id}` | none | Get one |
| POST | `/api/v1/books` | token or API key | Create (`201` + `Location` header) |
| PUT | `/api/v1/books/{id}` | token or API key | Full replace |
| PATCH | `/api/v1/books/{id}` | token or API key | Partial update |
| DELETE | `/api/v1/books/{id}` | admin | Delete (`204`) |
| POST | `/api/v1/assistant/ask` | token or API key + rate limit | Ask the AI about the catalogue |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/assistant/ask \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -d '{"question": "Which in-stock science fiction books cost less than $12?"}'
```

Errors use one format everywhere: `{"error": {"code": "...", "message": "..."}}`.

---

## Evals

```bash
python -m scripts.run_evals --update-baseline   # save a baseline once
python -m scripts.run_evals                     # compare later runs against it
```

Fixed questions in `evals/golden_set.json` run against the real model using a fixed fixture catalogue. Re-run after any prompt or model change, and bump `PROMPT_VERSION` when the prompt is edited. Each run costs a few cents.

---

## Project structure

```
app/
  main.py              app factory, exception handlers, middleware
  core/                config, logging, auth, rate limiting, request IDs
  api/                 dependency injection and the v1 routes (HTTP layer only)
  schemas/             Pydantic request/response models
  services/            business logic (books, assistant, drift monitor)
  repositories/        data access: abstract base, CSV and SQL implementations
  clients/             external service clients (LLM interface + OpenAI)
  guardrails/          input and output rails for the AI endpoint
  evals/               golden-set evaluation logic
migrations/            Alembic migrations
docs/                  design notes (indexes)
Dockerfile, docker-compose.yml
.github/workflows/    CI
evals/                 golden questions, fixture catalogue, baseline
scripts/               seed_db.py, run_evals.py
tests/                 Pytest suite (fake LLM)
```

### Design decisions
- **Layered design** (routes → services → repositories). Swapping CSV for PostgreSQL was one change in the dependency wiring, with no changes to the routes or services.
- **LLM behind an interface**, so the tests use a fake model and never spend money or depend on the network, and another provider can be added without touching the services.
- **Guardrails on both sides of the model**, because model output is untrusted until it is checked against the data.
- **Auth fails closed**: with no keys configured, protected endpoints stay shut.
- **Rate limiter behind an interface**, so counting moved from memory to Redis without touching the endpoints. If Redis is unreachable it **fails open** (allows the request and logs a warning), a deliberate availability-over-strictness choice.
- **Liveness and readiness are separate**: a database outage makes `/ready` fail (so a load balancer stops sending traffic) without making `/health` fail (so the container is not killed for something a restart cannot fix).
- **Indexes only where a query needs them.** Low-variety columns such as `genre` and `in_stock` are deliberately not indexed. See [docs/indexes.md](docs/indexes.md).

---

## Roadmap (planned, not yet built)

This is the order I am working through. Nothing below is claimed as done until it has a checked box.

**Phase 1: Harden** (done)
- [x] JWT authentication with roles, alongside API keys
- [x] Environment-based config profiles, CORS and security headers
- [x] Health and readiness checks
- [x] Lint, type checks and pre-commit hooks; integration tests against real PostgreSQL
- [x] SQL-side filtering, indexes and connection pooling
- [x] Tests running in CI on every pull request (GitHub Actions), with a status badge

**Phase 2: Containerise** (done)
- [x] Dockerfile (non-root user, healthcheck, cached dependency layer)
- [x] docker-compose: API + PostgreSQL + Redis, with health-gated start order
- [x] Redis-backed rate limiter, so limits hold across several workers

**Phase 3: Deploy on AWS**
- [ ] Image in ECR, container running on ECS
- [ ] RDS PostgreSQL and ElastiCache Redis
- [ ] Secrets in AWS Secrets Manager, HTTPS, logs in CloudWatch
- [ ] A small Lambda + API Gateway + DynamoDB variant of the API
- [ ] Infrastructure as code (Terraform or CDK)

**Phase 4: Operate**
- [ ] Alerts on errors and latency
- [ ] Database backups and a tested restore
- [ ] Load test of the rate limits
- [ ] Cost review

**AI engineering**
- [ ] Agent with tool / function calling (search books, get by id, check stock) replacing the "send the whole catalogue" approach
- [ ] RAG: embeddings with pgvector in PostgreSQL
- [ ] A small MCP server exposing the book tools
- [ ] Deeper evals: LLM-as-judge checks, tracing, and per-request latency and cost tracking
- [ ] Responsible-AI checks: a prompt-injection test suite and PII handling

**Front end and testing**
- [x] Small React + TypeScript front end: typed client, login, books list/search/add/edit/delete
- [ ] Front end: AI chat panel, deploy to S3 + CloudFront
- [ ] Playwright end-to-end tests and coverage reporting

---

## Related work

A separate **Text-to-SQL** project (natural-language question → schema retrieval → validated SQL → execution) is in progress as its own project.
