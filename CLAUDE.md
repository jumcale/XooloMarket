# CLAUDE.md — XooloMarket

Claude Code reads this file at the start of every session. Keep it short and true. The full product spec is in `docs/SPEC.md`; read the relevant section before changing a feature.

## What this is
XooloMarket / Suuqa Xoolaha: a mobile-first livestock marketplace for Somaliland. Buyers, sellers, transporters and exporters move through browse → offer → negotiate → order → demo payment → transport → delivery → review.

## Repository layout
```
backend/            FastAPI app (Python 3.12)
  app/
    main.py         app factory, middleware, routers
    core/           config (pydantic-settings), security, db session, logging, errors
    models/         SQLAlchemy 2.0 models
    schemas/        Pydantic v2 request/response models
    services/       business logic + authorization (state machines live here)
    api/v1/         thin routers: parse → call service → return schema
    integrations/   whatsapp.py, llm.py, storage.py (each behind an interface)
    seed.py
  alembic/          migrations
  tests/            pytest (unit + API + authorization matrix + concurrency)
frontend/           React 18 + TypeScript + Vite
  src/
    api/            typed client (fetch wrapper), React Query hooks
    components/     shared UI (shadcn/ui in components/ui)
    features/       listings/, offers/, orders/, transport/, sell/, admin/, ...
    i18n/           so.json, en.json, useLanguage.ts
    lib/            marketplace constants, formatters
    routes/         route guards, router
docker-compose.yml  postgres, api, web
.env.example
```

## Commands
- Backend dev: `cd backend && uvicorn app.main:app --reload`
- Backend tests: `cd backend && pytest -q`
- Migrations: `cd backend && alembic revision --autogenerate -m "..." && alembic upgrade head`
- Lint/format/types: `ruff check . && ruff format --check . && mypy app`
- Frontend dev: `cd frontend && npm run dev`
- Frontend checks: `npm run typecheck && npm run lint && npm test -- --run && npm run build`
- Browser tests: `cd frontend && npm run e2e` (starts its own API and database; uses installed Chrome)
- Everything: `docker compose up --build`

If Docker isn't available in this environment, install PostgreSQL 16 directly and point `DATABASE_URL` at it. **Never switch tests to SQLite:** row locking and NUMERIC behavior differ, and the concurrency tests depend on PostgreSQL.

## Non-negotiable rules
1. **The server decides.** Money, commission, ownership, verification flags, contact details and every Offer/Order/Delivery/Listing status change are computed and enforced in `services/`. The frontend never sends a status, a commission or an owner ID. It sends an *action*.
2. **Authorization lives in the service layer.** Every service function takes the acting `User | None` and checks permissions explicitly. Routers contain no business logic. Each permission rule has a test in `tests/test_authz_matrix.py`.
3. **Identity is the user ID from the verified JWT.** `*_name` columns are display snapshots and are never used for access decisions.
4. **Guests browse; members act.** Anonymous users may read published listings, transporters, procurement requests and market prices. Every write endpoint requires auth.
5. **Private data stays private.** Seller phone numbers and exact locations live in `seller_contacts` and are returned only by `GET /listings/{id}/contact` under the unlock rule in SPEC §4. That rule covers the buyer and, while a delivery is accepted through in transit, its assigned transporter. Uploaded photos have EXIF/GPS data stripped.
6. **State changes are atomic.** Each workflow action runs in one DB transaction and locks the rows it reads to decide (`SELECT ... FOR UPDATE`, listing before offer before order). Side effects (WhatsApp, notifications to external services) run **after commit** and never fail the request.
7. **Money is `Decimal` / `NUMERIC(12,2)`.** Never use float for money. Commission is `ROUND(amount * 0.05, 2)` with banker's rounding disabled (`ROUND_HALF_UP`).
8. **Honest UI.** Demo payments are labeled "(Demo)". Market prices are labeled as asking prices from listings. Verification badges say they were checked by XooloMarket admins, not certified by any government or vet authority.
9. **Bilingual everywhere.** Somali (default) and English. No user-facing string is hardcoded in components; all strings go through `t()`. API errors return a stable `code` that the frontend maps to both languages.
10. **Secrets come only from the environment.** Never commit `.env`, tokens or keys. Never log tokens, passwords, phone numbers or full request bodies.

## How to work in this repo
- Plan before multi-file changes. State the files you'll touch and the tests you'll add.
- Write or update tests with every behavior change. Run the relevant test suites, and report the actual command output before saying something works.
- Never claim a feature is done, deployed or integrated without having run it. If something can't be verified here (WhatsApp delivery, real LLM output), say so plainly.
- Keep migrations reversible. Don't edit an applied migration; add a new one.
- Small commits on a feature branch, one per completed phase step, with clear messages. Don't push or open PRs unless asked.
- Prefer the simplest design that satisfies SPEC. Don't add libraries the spec doesn't need without saying why.
