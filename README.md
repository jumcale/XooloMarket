# XooloMarket / Suuqa Xoolaha

A mobile-first, bilingual (Somali / English) livestock marketplace for Somaliland.
Product and technical spec: [docs/SPEC.md](docs/SPEC.md). Build plan and decisions: [docs/PLAN.md](docs/PLAN.md).
Rules for contributors (human or AI): [CLAUDE.md](CLAUDE.md).

> Demo / sandbox: payments are simulated. No real money moves.

What works, what's verified and what isn't: [docs/STATUS.md](docs/STATUS.md). Running it on a server: [DEPLOY.md](DEPLOY.md).

## Stack

- **API:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async, psycopg 3), Alembic.
- **DB:** PostgreSQL 16 (CI and production). Local dev may use a newer major version, but don't use features newer than 16.
- **Web:** React 18, TypeScript (strict), Vite, Tailwind v4, shadcn/ui, Vitest.

## Run with Docker

```bash
cp .env.example .env        # then set POSTGRES_PASSWORD and JWT_SECRET
docker compose up --build
```

- Web: http://localhost:5173
- API: http://localhost:8000 (docs at `/docs` outside production)

## Run without Docker (Windows, macOS, Linux)

Prerequisites: Python 3.12, Node 20.19+ and PostgreSQL 16+ running locally.

1. **Database.** As the Postgres superuser, create a dev role and two databases:

   ```sql
   CREATE ROLE xoolomarket LOGIN PASSWORD '<choose one>' CREATEDB;
   CREATE DATABASE xoolomarket OWNER xoolomarket;
   CREATE DATABASE xoolomarket_test OWNER xoolomarket;
   ```

2. **Backend.**

   ```bash
   cd backend
   python3.12 -m venv .venv          # Windows: py -3.12 -m venv .venv
   source .venv/bin/activate         # Windows: .venv\Scripts\activate
   pip install -e ".[dev]"
   cp ../.env.example .env           # set DATABASE_URL, TEST_DATABASE_URL, JWT_SECRET
   uvicorn app.main:app --reload
   ```

   **Windows:** psycopg's async driver can't use Windows' default event loop. Start the API with:

   ```powershell
   uvicorn app.main:app --reload --loop app.core.loop:selector_loop_factory
   ```

   Tests and Alembic already pick the right loop.

3. **Frontend.**

   ```bash
   cd frontend
   npm install
   npm run dev                      # proxies /api and /media to http://localhost:8000
   ```

## Checks

| Area | Command (run from the folder) |
|---|---|
| Backend lint/format/types | `ruff check . && ruff format --check . && mypy app` |
| Backend tests (needs Postgres) | `pytest -q` |
| Frontend | `npm run typecheck && npm run lint && npm test -- --run && npm run build` |
| Browser tests (needs Chrome, Postgres and the backend venv) | `npm run e2e` in `frontend/` |

Tests always run against PostgreSQL (`TEST_DATABASE_URL`). Never against SQLite.

## Ops endpoints

`GET /healthz` (liveness) and `GET /readyz` (database reachable) are served at the root, outside `/api/v1`, so container and proxy health checks don't depend on the API version.

## Seed data and the first admin

```bash
cd backend
alembic upgrade head
python -m app.seed                 # dev only; refuses ENV=production; safe to rerun
python -m app.cli create-admin --email you@example.com --name "Your Name"
```

The seed creates 1 admin and 8 users, all with the password `xoolomarket-dev` (override it with `SEED_PASSWORD`). It also creates 24 listings across every species and region, offers, orders and deliveries in every state, reviews and 3 procurement requests. The photos are generated placeholders (see `backend/seed_assets/SOURCES.md`).

`create-admin` reads the password from `ADMIN_PASSWORD`, or prompts for it. It never takes the password as an argument, so it can't end up in your shell history.

## Generated API types (frontend)

`frontend/src/api/generated/schema.ts` holds TypeScript types generated from the API's OpenAPI schema. Never edit it by hand. Regenerate it whenever an endpoint or schema changes:

```bash
cd backend && python scripts/export_openapi.py   # with the backend venv active; no DB needed
cd ../frontend && npm run gen:api                 # openapi.json -> schema.ts (openapi-typescript)
```

Commit both `openapi.json` and `schema.ts`, so frontend changes show up in review next to the API change that caused them.

## Languages

All UI text lives in `frontend/src/i18n/so.json` (default) and `en.json`, with identical keys. TypeScript and Vitest check that the keys and placeholders match. `backend/tests/test_i18n_coverage.py` fails if the API gains an error code or notification type that isn't translated.

The Somali text was written by an AI and needs a review by a native speaker before launch.

## AI listing text (optional)

Set `LLM_PROVIDER=anthropic` and `LLM_API_KEY` in `backend/.env` to turn on the writing assistant. Optionally set `LLM_MODEL`, which defaults to `claude-opus-5-5`. With no key, `POST /api/v1/listings/ai-text` returns 503 `ai_unavailable` and the UI hides the button. Each user gets 20 calls per day. The tests mock the HTTP layer and never call the real API, so this feature hasn't been verified against the live API yet.

## Migrations

```bash
cd backend
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```
