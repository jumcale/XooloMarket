# XooloMarket — Claude Code Build Prompts

## Setup (once)
1. Create an empty GitHub repo (e.g. `xoolomarket`) and open it in Claude Code.
2. Add two files from this pack:
   - `CLAUDE.md` at the repo root
   - `docs/SPEC.md`
3. Paste the prompts below **one at a time**, in order. Start a new prompt only after the previous one reports passing checks.
4. After each phase, review the diff. If something is off, correct it in the same session before moving on.

Why phases: Claude Code produces better code when each prompt has one clear scope and a test gate. One giant prompt tends to produce a wide, shallow build.

---

## Prompt 0 — Plan

```
Read CLAUDE.md and docs/SPEC.md fully. Don't write code yet.

Produce docs/PLAN.md containing:
1. Your understanding of the system in 10 lines.
2. Any contradictions, gaps or risky assumptions you see in SPEC.md, each with a recommended resolution.
3. The build order for Prompts 1–8 below, with the files each will create.
4. Questions that genuinely block you (if none, say so).

Then stop and wait for my answers before building.
```

---

## Prompt 1 — Scaffold and tooling

```
Implement the repository scaffold from CLAUDE.md:
- backend/: FastAPI app factory, pydantic-settings config, async SQLAlchemy session, Alembic wired to the models package, structured JSON logging with request IDs, the error format from SPEC §6, /healthz and /readyz, ruff + mypy + pytest config, pyproject.toml with pinned versions.
- frontend/: Vite + React 18 + TypeScript strict, Tailwind with the SPEC §8 palette, shadcn/ui init, ESLint, Vitest, path alias @/.
- docker-compose.yml (postgres:16, api, web), .env.example with every variable from SPEC, .gitignore, and a README with setup steps.
- GitHub Actions CI: backend lint + types + tests against a Postgres service; frontend typecheck + lint + test + build.

Verification: run backend lint, mypy and pytest (a health test), plus the frontend typecheck, lint, test and build. Show the outputs. Commit.
```

---

## Prompt 2 — Database models, migrations, seed

```
Implement every table in SPEC §2 as SQLAlchemy 2.0 models with the stated constraints, enums, indexes (including the partial unique index on open offers and the GIN search index), then generate and apply the initial Alembic migration.

Implement app/seed.py per SPEC §9 (idempotent, refuses to run when ENV=production) and app/cli.py with create-admin.

Tests: the migration upgrades and downgrades cleanly; the constraints reject bad data (negative price, quantity_available > quantity, a second open offer by the same buyer on the same listing); the seed runs twice without duplicating rows.

Run the tests, show the output, commit.
```

---

## Prompt 3 — Auth and authorization foundation

```
Implement SPEC §3 completely: register, login, refresh with rotation and reuse detection, logout, me. Use argon2id, short-lived JWT access tokens, httpOnly refresh cookies, CORS restricted to FRONTEND_ORIGIN, the CSRF header check, and slowapi rate limits on login and register.

Create the dependencies get_current_user, get_optional_user and require_admin, and a services/permissions.py module with one function per rule in SPEC §4.

Tests: the full auth flow; refresh rotation; reuse of a revoked refresh token revokes its family; rate limiting; inactive and deleted users can't log in; tests/test_authz_matrix.py scaffolded with the guest/user/admin fixtures that later phases will extend.

Run, show output, commit.
```

---

## Prompt 4 — Listings, uploads, offers, orders (the core)

```
Implement these per SPEC: listing endpoints, image uploads (magic-byte validation, EXIF strip, resize, thumbnails, StorageBackend), seller contacts with the unlock rule, view counting, favorites, and the full Offer and Order state machines (SPEC §5) in services/, each as one transition table with the locking order listing → offer → order.

Requirements:
- Routers are thin; all rules live in services.
- Money is Decimal end to end; commission uses ROUND_HALF_UP to 2 dp.
- WhatsApp and notifications fire after commit through integrations/whatsapp.py (no-op when unconfigured) and the notifications table.
- Errors use stable codes: listing_unavailable, duplicate_offer, fixed_price, invalid_transition, contact_locked, own_listing, etc.

Tests:
- Every allowed AND forbidden transition in both state machines.
- Every relevant row of the authorization matrix (guest, owner, other user, admin).
- Commission rounding cases (e.g. 85.10 → 4.26, 0.01 → 0.00).
- CONCURRENCY: two simultaneous accepts competing for the last unit result in exactly one order and one 409 (use two independent sessions and asyncio.gather).
- Contact unlocks only after payment_confirmed and locks again for cancelled orders.
- Uploaded JPEGs carrying GPS EXIF come back without it.

Run the full suite, show output, commit.
```

---

## Prompt 5 — Transport, procurement, reviews, notifications, market, AI, admin, account

```
Implement the remaining backend per SPEC: transporter profiles, the delivery-request state machine with its order side effects, procurement with matching, reviews (only via complete_with_review), the notifications API, reports, the dashboard endpoint, market prices (SQL aggregates, 10-minute cache, data_type "asking"), AI listing text (LLMClient interface, strict JSON validation, 20/day quota, 503 when unconfigured), the admin endpoints, and account deletion with anonymization and the active-orders guard.

Tests: every delivery transition including its order side effects; the procurement matching filters; the AI quota and the unconfigured 503 (mock the HTTP layer; never call a real LLM in tests); dashboard numbers include only the caller's data; market aggregates are correct on known seed fixtures; account deletion blocked by active orders and succeeding otherwise; all remaining authorization-matrix rows.

Generate an OpenAPI-based TypeScript client or types into frontend/src/api/generated (document the command in the README).

Run backend checks and tests, show output, commit.
```

---

## Prompt 6 — Frontend shell, auth, i18n

```
Build the frontend foundation per SPEC §8:
- Typed API client with in-memory access token and silent refresh on 401.
- React Query provider; auth context with useCurrentUser; RequireAuth / RequireAdmin guards; useRequireAuthAction.
- i18n with so.json and en.json (Somali default, persisted), useLanguage, and the error-code and notification-type dictionaries.
- Theme System/Light/Dark plus a quick toggle.
- Layout: sticky header with logo "XooloMarket / Suuqa Xoolaha — Somaliland", desktop nav (Admin only for admins), language and theme toggles, Sell CTA, notifications bell, Sign in / avatar menu with Sign out, mobile hamburger; footer with "Demo / Sandbox mode — no real payments"; BottomNav below 1024px with safe areas; ScrollToTop; EmptyState; Modal that becomes a bottom sheet on mobile.
- Login, register, 404 pages; all routes registered with their guards.

Tests: the guards redirect and 403 correctly; the i18n dictionaries have identical keys; the API client refreshes once and then signs out.

Run typecheck, lint, test and build. Start the dev servers, sign in with a seeded user at a 412px viewport in light and dark, and in both languages, then report what you verified and how. Commit.
```

---

## Prompt 7 — Marketplace pages

```
Build the pages from SPEC §8: Home (search, filters synced to URL, featured, market snapshot, grid, skeletons, empty states), ListingCard, SellerVerificationBadge, ListingDetail (gallery, panels, Make Offer, Contact Seller, Report, Favorite, view ping, owner Edit), the 7-step Sell wizard with uploads and the AI assistant, Offers, Orders (status rail, allowed actions only, Demo payment, Review modal), Transport (find, requests, track, become a transporter), Market Prices (recharts), Procurement (matches), Dashboard with account settings and delete account, the notifications dropdown, and Admin (all tabs).

Rules: show only the actions the API allows for the current role and status (one shared mapping per state machine, unit-tested); every mutation has a loading state and a bilingual toast; every list has a skeleton and an empty state with a next action; there is no hardcoded text.

Run all frontend checks. Walk through the golden path manually in the browser at 412px against the seeded backend and report each step. Commit.
```

---

## Prompt 8 — Hardening, E2E, deployment readiness

```
1. Add Playwright E2E for the golden path in SPEC §10 (412×915, once in Somali and once in English), plus a negative test proving a signed-out visitor can't see any order, offer, phone number or exact location, and gets a 403 on /admin.
2. Security pass: security headers, request size limits, rate limits on offers and ai-text, an audit that no endpoint returns seller_contacts data outside the unlock rule, and no PII in logs. Run pip-audit and npm audit and fix or document the findings.
3. Accessibility pass: labels, modal focus trap, AA contrast in both themes.
4. Production config: multi-stage Dockerfiles (non-root user), docker-compose.prod.yml with a reverse proxy (Caddy) and automatic HTTPS, Alembic migrations on deploy, S3 storage config, a backup note for Postgres, and a DEPLOY.md covering a single VPS.
5. Write docs/STATUS.md: what is done, what is verified and how, known limits (demo payments only; WhatsApp 24-hour window and templates; LLM and WhatsApp untested against live services), and the recommended next steps.

Run everything (backend, frontend, E2E). Show output. Commit.
```

---

## Useful follow-up prompts

- **Fix a failing area:** `Tests in <file> fail with <error>. Find the root cause before changing code, explain it, then fix it and rerun the full suite.`
- **Review:** `Review the diff since <commit> against CLAUDE.md rules and SPEC §4–§5. List violations by severity with file:line, then fix the critical ones.`
- **Add real payments later:** `Design (don't build) a payment provider integration for ZAAD/eDahab behind a PaymentProvider interface with webhooks, idempotency keys and reconciliation. Put the design in docs/PAYMENTS.md with the open questions.`
