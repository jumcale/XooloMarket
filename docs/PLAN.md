# XooloMarket — Build Plan (Prompt 0)

Sources read: `CLAUDE.md`, `docs/SPEC.md` (all 10 sections), `BUILD-PROMPTS.md` (Prompts 0–8).
Status: **planning only. No code has been written.** I'm waiting for answers to §4 before starting Prompt 1.

---

## 1. The system in 10 lines

1. XooloMarket / Suuqa Xoolaha is a mobile-first, bilingual (Somali default, English) livestock marketplace for Somaliland's six regions.
2. Guests browse published listings, transporters, procurement requests and asking-price statistics. Anything that writes needs an email+password account (argon2id, 15-min JWT in memory, rotating 30-day refresh cookie).
3. Sellers list camels, cattle, sheep and goats (price per head, quantity, verification flags). Their phone and exact location sit in a private `seller_contacts` table.
4. Buyers make offers (a total for a quantity). Sellers accept, reject or counter, and buyers answer counters. Each buyer has at most one open offer per listing.
5. Accepting an offer runs in one locked transaction (listing → offer). It decrements stock and creates an Order with a 5% commission (Decimal, ROUND_HALF_UP).
6. Orders follow a server-side state machine: demo payment → (transport) → collected → in transit → delivered → received → completed with a review, plus cancel and dispute paths.
7. The seller's contact unlocks for a buyer only once the order reaches payment_confirmed, and it locks again if the order is cancelled.
8. Verified transporters quote on delivery requests. The delivery state machine drives the order's transport statuses. Exporters post procurement requests that are matched against listings.
9. Side channels sit behind interfaces and are no-ops when unconfigured: WhatsApp Cloud API (after commit, never fails a request), an LLM for listing text (20/day, 503 when off), and storage (local or S3).
10. FastAPI + async SQLAlchemy + PostgreSQL 16 on the back, React 18 + TS + Vite + shadcn on the front. Every authz rule and every transition has a test, there is a concurrency test on the last unit, and Playwright covers the golden path in both languages.

---

## 2. Contradictions, gaps and risky assumptions

Severity: **H** = would cause a bug or security hole if built literally, **M** = an ambiguity I must pick a side on, **L** = cosmetic or naming.
For every item, the "Recommendation" is what I'll do unless you say otherwise.

### 2.1 Environment (affects every prompt)

| # | Sev | Issue | Recommendation |
|---|---|---|---|
| E1 | **H** | **Neither Docker nor PostgreSQL is installed.** CLAUDE.md forbids SQLite for tests, so nothing past `/healthz` can be verified. | You install **PostgreSQL 16** natively (or Docker Desktop + WSL2). Both need admin rights, so I can't do it for you. See Q1. |
| E2 | **H** | **Only Python 3.14 is installed.** SPEC pins 3.12, and `py -3.12` finds no runtime. Pinned wheels (psycopg, argon2-cffi, Pillow) may lag behind 3.14. | Install Python 3.12 alongside 3.14 and use a `backend/.venv` on 3.12. See Q1. |
| E3 | **H** | **psycopg 3 async does not work on Windows' default ProactorEventLoop.** Uvicorn and pytest will fail with "Psycopg cannot use the 'ProactorEventLoop'". | Force `asyncio.SelectorEventLoop` on Windows for uvicorn (`--loop` factory) and pytest-asyncio (`loop_factory`), and keep the code using psycopg 3 as SPEC says. Linux, Docker and CI are unaffected. |
| E4 | M | The repo is inside **OneDrive**. Syncing `node_modules/`, `.venv/` and Postgres data causes slowness, file locks and occasional corruption. | Move the folder outside OneDrive (e.g. `C:\dev\XooloMarket`) before Prompt 1. See Q2. |
| E5 | M | The folder is **not a git repository**, but CLAUDE.md requires commits on a feature branch. | Run `git init` with `main` and one feature branch per prompt (`feat/p1-scaffold`, …). No remote and no pushes unless you ask. |
| E6 | L | The service names disagree: CLAUDE.md says `postgres, backend, frontend`, while SPEC and Prompt 1 say `postgres, api, web`. | Use `postgres, api, web` and update the CLAUDE.md layout comment to match. |

### 2.2 Rules that contradict each other

| # | Sev | Issue | Recommendation |
|---|---|---|---|
| C1 | **H** | CLAUDE.md rule 1 says "the frontend never sends a status, it sends an action", but SPEC has `POST /listings/{id}/status {status}`. | Owner endpoint takes `{action: publish \| unpublish \| mark_sold \| expire \| relist}` and maps it to SPEC §5's owner transitions. Admin `PATCH /admin/listings/{id}` keeps a target `status`, because admins may set "any status". |
| C2 | **H** | The order machine lets "the assigned transporter" call `mark_collected/in_transit/delivered` on the **order**, but the matrix says only buyer or seller may read an order. A non-party gets a 404, so the transporter can't act on it. Two paths that change the same status will also drift apart. | **Transporters act only through delivery-request actions**, which drive the order (as §5 already says). Order-level `mark_*` is **seller only, and only when the order has no active delivery request**. This gives one writer per status. |
| C3 | M | Prompt 4 says notifications "fire after commit through… the notifications table", while rule 6 limits after-commit to external effects. | Write notification **rows inside the action's transaction** so they're atomic, and send **WhatsApp after commit**. |
| C4 | M | Rule 6 fixes the lock order as listing → offer → order but doesn't place delivery requests. Cancelling an order must lock the listing *before* the order, yet only the order knows its listing. | The global lock order is **listing → offer → order → delivery_request**. Cancel reads `order.listing_id` without a lock, locks the listing, then the order, then re-checks the state. |

### 2.3 Gaps in the domain model

| # | Sev | Issue | Recommendation |
|---|---|---|---|
| D1 | **H** | The order `status` enum is never listed. §8 wants a "9-dot rail", and `payment_initiated` appears only in events. | Enum: `created, payment_initiated, payment_confirmed, transport_requested, collected, in_transit, delivered, received, completed, cancelled, disputed`. The rail shows the first nine, and the transport dot is skipped when the order has no delivery. |
| D2 | **H** | Refresh-token "family" revocation needs a family. The `replaced_by` chain alone forces a recursive walk. | Add `refresh_tokens.family_id UUID` (indexed). Reusing a revoked token revokes every token with that `family_id`. |
| D3 | **H** | **Users have no phone column**, yet there is a `phone_verified` flag. Transporters need to reach the buyer at delivery. | Add a nullable `users.phone` (private, E.164 digits), shown only to the parties of an active delivery. `phone_verified` stays admin-set. |
| D4 | **H** | **Mixed currencies are aggregated.** Dashboard revenue, admin GMV/commission and market prices all sum USD with SLSH. | Every money aggregate is **grouped by currency** and returned as `{USD: …, SLSH: …}`. Market prices group by species × region × month × currency. There is no FX conversion. |
| D5 | **H** | **Photo upload ownership is missing.** `POST /uploads/images` returns a key that someone else could attach to their own listing. | Keys are namespaced `uploads/{user_id}/{uuid}`, and listing create/patch rejects keys outside the caller's prefix. Orphan cleanup is noted as future work. |
| D6 | M | View dedup "per IP+listing per 6 h" has no storage, and in-memory dedup breaks with several workers. | Add a small `listing_view_dedup(listing_id, ip_hash, viewed_at)` table with a salted SHA-256 IP hash (no raw IPs stored), pruned on insert. |
| D7 | M | There is no business timezone for "today" (`desired_date`), the AI daily quota or the `XM-YYYYMMDD` order number. | Use **Africa/Mogadishu (EAT, UTC+3)** everywhere a calendar date matters, and store timestamps in UTC. |
| D8 | M | `search_vector` needs a text-search config, and PostgreSQL has no Somali dictionary. | Use `to_tsvector('simple', …)` as a generated column, and query with `websearch_to_tsquery('simple', q)`. |
| D9 | M | The open-request matcher compares free-text `pickup_area` with `service_areas TEXT[]`, so it can't match reliably. | Add `delivery_requests.pickup_region` (one of the 6 regions, defaulting to the listing's region). `service_areas` holds region names, and matching is `pickup_region = ANY(service_areas)`. |
| D10 | M | Listings have one `title`/`description`, but the AI returns both languages. | Keep single fields. The wizard shows both AI versions and the seller inserts the one they want (or both, Somali first) before saving. |
| D11 | L | The `marketplace_id` / `order_number` generators aren't specified. | `XLM-{SPECIES}-{6-digit global sequence}` from a Postgres sequence. `XM-{EAT date}-{6 random Crockford base32}` with retry on a unique violation. |
| D13 | L | `transporter_profiles.base_rate` / `rate_per_km` have no currency. | Added `transporter_profiles.currency` (default USD), like every other money column. |
| D12 | L | `listing_photos` has no thumbnail key. | Derive it by convention: `{key}.webp` for the full image and `{key}_thumb.webp` for the thumbnail. |

### 2.4 State-machine gaps

| # | Sev | Issue | Recommendation |
|---|---|---|---|
| S1 | **H** | **An order can stall at `received` forever.** Completion requires a review, and seller revenue only counts completed orders. | Make the review **optional** inside `complete_with_review`: the action is still the only way to create a review, and the buyer may skip the form. No time-based auto-complete in v1 (noted in STATUS). |
| S2 | **H** | Unlock rule "payment_confirmed or later and not cancelled": is `disputed` included? | Unlocked set = `payment_confirmed, transport_requested, collected, in_transit, delivered, received, completed, disputed`. Any qualifying order by that buyer on that listing unlocks the contact. |
| S3 | **H** | **The transporter can't see the pickup location or seller phone**, because rule 5 only unlocks for the buyer. | Unlock pickup info for the **assigned transporter once the quote is accepted**, while the delivery request is active. This changes rule 5, so it needs your OK. See Q3. |
| S4 | **H** | Open offers when a listing leaves `published` (unpublish/sold/expired/suspended) are undefined. | Set every `pending/countered` offer on that listing to `expired` in the same transaction, and notify the buyers. |
| S5 | M | The listing never becomes `sold` automatically, and reserved stock stays `reserved` after delivery. | When an order completes and the listing has `quantity_available = 0` and no other active orders, the system sets it to `sold`. |
| S6 | M | `resolve_dispute → cancelled` doesn't say whether stock comes back or what the payment status becomes. | Same effects as `cancel`: return the quantity, set reserved → published only if the listing is currently `reserved`, set payment_status `refunded` (demo), and expire any active delivery request. |
| S7 | M | Delivery actions while the order is `disputed` are undefined. | A dispute **freezes** the delivery request: all its actions return 409 `order_disputed` until an admin resolves it. Resolving to `cancelled` cancels the delivery request. |
| S8 | M | The buyer must confirm twice: delivery `confirm` and order `confirm_receipt`. | Delivery `confirm` also moves the order delivered → received in the same transaction. Order `confirm_receipt` stays for orders without transport. |
| S9 | M | A transporter could quote on their own order. | Forbid it: 403 `own_order` if the transporter is the order's buyer or seller. |
| S10 | M | The rules for editing a listing that has open offers or reserved stock aren't specified. | Price edits are allowed and write a `listing_price_history` row. Open offers are unaffected (fixed-price is validated at offer creation only). `quantity` may change only by keeping `quantity_available = quantity − committed ≥ 0`. A `sold` listing can't be edited. |
| S11 | M | Offer `expired` has no time trigger. | Expiry happens only via S4 or a failed accept (SPEC step 2). No timer in v1. |
| S12 | L | `counter_amount` doesn't say whether it is a total or per head. | **Total**, like `amount`. `withdraw_counter` clears it. Amounts must have ≤ 2 decimal places (422 otherwise). |
| S13 | L | Admin "any status" could break stock invariants (e.g. admin sets a reserved listing with active orders to draft). | Admins can suspend, reject and restore freely. Moving out of `reserved` while active orders exist is refused with 409 `active_orders`. Suspension doesn't cancel existing orders. |

### 2.5 API, security and UX gaps

| # | Sev | Issue | Recommendation |
|---|---|---|---|
| A1 | **H** | Account deletion only blocks on payment_confirmed…received. It ignores `disputed` orders, `created` orders and active transport jobs. | Also block on `disputed` and on active delivery requests where the user is the transporter. Auto-cancel the user's `created` orders (returning stock), and deactivate their transporter profile. |
| A2 | M | `GET /listings` doesn't say which statuses appear in browse. | Browse shows `published` and `reserved` (with a "Reserved" badge). `sold` is excluded from browse but stays readable by URL. |
| A3 | M | The `Secure` refresh cookie may not be set over plain-HTTP dev in some browsers. Dev runs on two ports. | Use a `COOKIE_SECURE` env var (default true, false in `.env.example` for dev), and a **Vite proxy** for `/api` so dev is same-origin. Cookie path `/api/v1/auth`. |
| A4 | M | Register has no rate limit value. | 10/hour per IP. Login stays 5/min per IP+email as specified. Offers 20/hour per user, and ai-text at 20/day via the `ai_usage` table. |
| A5 | M | AI quota counting isn't defined (does a failed call count?). | Atomically upsert-increment before the call, and decrement if the provider times out or errors. |
| A6 | M | The LLM "one HTTP implementation" has no wire format. | **Revised in Prompt 5:** `app/integrations/llm.py` defines a provider-agnostic `LLMClient` interface. The one implementation uses Claude through the official `anthropic` SDK (pinned), not hand-written HTTP. JSON output is enforced by the request's JSON schema and validated again with Pydantic. Effort is `low`, the timeout 20 s with no retries, and server-side refusal fallback is on. The model defaults to `claude-opus-5-5` and is overridable with `LLM_MODEL`. The OpenAI-compatible adapter was dropped: another provider can be added as another class. Tests mock the HTTP layer. |
| A7 | M | `video_url` accepts arbitrary URLs (phishing, `javascript:`). | Allow `https://` only, render it as an external link with `rel="noopener noreferrer"`, and never embed it in an iframe. |
| A8 | M | The procurement `budget` doesn't say whether it is per head or total. "Available quantity" in matching is vague. | Budget is the **total**, informational only. A match requires `quantity_available ≥ 1`, and matches are ranked by how much of the request each covers. |
| A9 | M | `transporter_profiles.rating` has no source. | Compute it from `reviews.delivery` on orders whose delivery request reached `confirmed`. Show "No ratings yet" when there are none. |
| A10 | L | The verification "tier" and the 6-dot visualizer aren't defined. | Dots = 3 seller flags + 3 listing flags. Tier by count: 0–1 *Basic*, 2–3 *Checked*, 4–5 *Well checked*, 6 *Fully checked*. The tooltip says "checked by XooloMarket admins, not a government or vet certification". |
| A11 | L | `pending_review` has no flow. | It stays in the enum and is admin-settable only. Owners publish directly in v1. |
| A12 | L | `health_status` and `documents_uploaded` could read as official claims. | Label health as "seller-reported". `documents_uploaded` is admin-set only, with an honest disclaimer. |
| A13 | L | SLSH bulk orders can exceed the `amount ≤ 1e9` cap (≈ 120 camels at $1,000). | Keep the cap for v1, document it in STATUS, and return 422 `amount_too_large`. |
| A14 | L | Seed photos must be royalty-free with recorded sources, and fetching them means downloading third-party files. | Generate simple placeholder images with Pillow (species emoji/silhouette on brand colors) unless you provide photos. See Q4. |
| A16 | M | "Reuse of a revoked refresh token revokes the whole family" also fires when two tabs refresh at the same moment with the same cookie, which would sign the user out everywhere. | A token rotated **less than 30 s ago** that comes back gets 401 `refresh_superseded`. Nothing is issued or revoked, and the client retries with the updated cookie. Later replays still revoke the family. The frontend should also send one refresh at a time (Prompt 6). |
| A17 | L | `verified_only` in browse isn't defined. | A listing counts as verified when an admin has set `veterinarian_verified` **or** `inspection_completed` on it. Seller-level flags show as badges but don't filter. |
| A18 | M | Events written in one transaction share Postgres's `now()`, so pay_demo's two order events had no defined order. | Migration 0002 adds a `seq` identity column to offer, order and delivery events, and timelines are sorted by it. |
| A19 | L | When two people accept the last unit at once, SPEC expects the loser to get `listing_unavailable`. But selling the last unit also expires the other open offers (S4), so the loser usually sees `invalid_transition` (its offer is now expired). | Both are 409 and exactly one order is created. The stock re-check path (`listing_unavailable`) is tested separately with partial stock. The UI treats both codes as "no longer available". |
| A20 | L | SPEC puts the desktop nav at 1024 px, but an admin's seven Somali links don't fit beside the logo there. | The bottom tabs still end at 1024 px. The menu button stays until 1280 px, where the inline links take over. |
| A21 | L | `/admin` isn't clear about guests: login redirect or 403? | Everyone who isn't an admin, guests included, sees the bilingual 403 page (as Prompt 8's negative test expects). |
| A22 | M | The dashboard needs the user's own listings in every status, and account settings need a way to save a profile. SPEC lists neither endpoint. | Added `GET /me/listings` and `PATCH /me` (name, phone, language). Both act only on the signed-in user. |
| A23 | M | A `PATCH` that sends `null` for a required field failed in the database (500). | Update schemas reject `null` for required fields with a 422. |
| A24 | M | People here write phone numbers the local way (`063 4112233`), and that was stored without a country code, so call and WhatsApp links broke. | The server adds `252` to local mobile numbers (`063…` or `63…`). No other number may start with 0. |
| A25 | L | SPEC gives Transport one page for finding, requests, tracking and joining. | Three linked tabs, each with its own URL: `/transport`, `/transport/requests`, `/transport/profile`. |
| A26 | L | The chart library is large for phones on slow connections. | Every page loads on demand, so recharts is downloaded only on Market Prices. |
| A27 | L | §3 puts the browser tests in a top-level `e2e/`. | They live in `frontend/e2e/`, so they share its packages, lint rules and dictionaries (one test drives both languages). |
| A28 | M | `/admin` returns the app's page to everyone, because the server can't know who is asking for a static file. | The 403 is the page a visitor sees. The data is protected by the API, which answers 401 or 403. Both are tested. |
| A29 | L | Playwright and axe are new dependencies. | Development only. SPEC §10 asks for Playwright, and axe checks contrast and labels far more thoroughly than hand-written tests. |
| A15 | L | The CSP will clash with Recharts/shadcn inline styles. | `style-src 'self' 'unsafe-inline'`, everything else strict. Documented in Prompt 8. |

---

## 3. Build order and files

Each prompt runs on its own branch with a test gate, and I report real command output before committing.

### Prompt 1 — Scaffold and tooling
```
.gitignore  .env.example  README.md  docker-compose.yml  .github/workflows/ci.yml
backend/pyproject.toml  backend/alembic.ini
backend/app/__init__.py  backend/app/main.py
backend/app/core/{config.py, db.py, logging.py, errors.py, middleware.py}
backend/app/api/__init__.py  backend/app/api/v1/{__init__.py, health.py}
backend/app/models/__init__.py   (Base + naming convention)
backend/alembic/{env.py, script.py.mako, versions/}
backend/tests/{conftest.py, test_health.py, test_errors.py}
frontend/{package.json, tsconfig.json, tsconfig.node.json, vite.config.ts, tailwind.config.ts,
          postcss.config.js, eslint.config.js, components.json, index.html, vitest.setup.ts}
frontend/src/{main.tsx, App.tsx, index.css, lib/utils.ts, App.test.tsx}
```
Gate: `ruff check`, `ruff format --check`, `mypy app`, `pytest -q` (health + error format, `/readyz` against real Postgres), plus frontend `typecheck/lint/test/build`.

### Prompt 2 — Models, migrations, seed
```
backend/app/models/{enums.py, user.py, auth.py, listing.py, offer.py, order.py, transport.py,
                    procurement.py, review.py, engagement.py, ai_usage.py}
                    (engagement = favorites, notifications, reports, listing_view_dedup)
backend/alembic/versions/0001_initial.py
backend/app/lib/{regions.py, money.py, ids.py}   (regions/districts, round_half_up, id generators)
backend/app/seed.py  backend/app/cli.py  backend/seed_assets/{*.webp, SOURCES.md}
backend/tests/{test_migrations.py, test_constraints.py, test_seed.py, test_money.py}
```

### Prompt 3 — Auth and authorization foundation
```
backend/app/core/security.py           (argon2id, JWT, refresh hashing)
backend/app/core/ratelimit.py          (slowapi, Redis when REDIS_URL set)
backend/app/api/deps.py                (get_current_user, get_optional_user, require_admin, CSRF header)
backend/app/schemas/{common.py, auth.py, user.py}
backend/app/services/{auth.py, permissions.py}
backend/app/api/v1/auth.py
backend/tests/{test_auth.py, test_refresh_rotation.py, test_rate_limit.py, test_authz_matrix.py, factories.py}
```

### Prompt 4 — Listings, uploads, offers, orders
```
backend/app/integrations/{storage.py, whatsapp.py}
backend/app/services/{listings.py, uploads.py, contacts.py, favorites.py, views.py,
                      offers.py, orders.py, notifications.py, side_effects.py}
                      (offers/orders each hold one TRANSITIONS table)
backend/app/schemas/{listing.py, upload.py, offer.py, order.py}
backend/app/api/v1/{listings.py, uploads.py, offers.py, orders.py, favorites.py}
backend/tests/{test_listings.py, test_uploads.py, test_contact_unlock.py, test_offer_machine.py,
               test_order_machine.py, test_commission.py, test_concurrency.py, test_whatsapp.py}
               + test_authz_matrix.py rows
```

### Prompt 5 — Transport, procurement, reviews, notifications, market, AI, admin, account
```
backend/app/integrations/llm.py
backend/app/services/{transport.py, delivery.py, procurement.py, reviews.py, reports.py,
                      dashboard.py, market.py, ai_text.py, admin.py, account.py}
backend/app/schemas/{transport.py, procurement.py, review.py, notification.py, report.py,
                     dashboard.py, market.py, admin.py, account.py}
backend/app/api/v1/{transport.py, procurement.py, engagement.py, dashboard.py, market.py,
                    admin.py, account.py}
backend/alembic/versions/0002_*.py     (only if a schema change is needed)
backend/tests/{test_delivery_machine.py, test_procurement.py, test_ai_text.py, test_dashboard.py,
               test_market.py, test_account_delete.py, test_admin.py, test_reviews.py} + matrix rows
frontend/src/api/generated/schema.ts   (via openapi-typescript, a dev dependency: types only, no runtime)
```

### Prompt 6 — Frontend shell, auth, i18n
```
frontend/src/api/{client.ts, auth.ts, queryClient.ts}
frontend/src/features/auth/{AuthProvider.tsx, useCurrentUser.ts, LoginPage.tsx, RegisterPage.tsx}
frontend/src/routes/{router.tsx, RequireAuth.tsx, RequireAdmin.tsx, useRequireAuthAction.ts}
frontend/src/i18n/{so.json, en.json, useLanguage.ts, LanguageProvider.tsx, errors.ts, notifications.ts}
frontend/src/components/{Layout.tsx, Header.tsx, Footer.tsx, BottomNav.tsx, ScrollToTop.tsx,
                         EmptyState.tsx, Modal.tsx, ThemeToggle.tsx, LanguageToggle.tsx,
                         NotificationBell.tsx, NotFoundPage.tsx}
frontend/src/components/ui/*           (shadcn primitives)
frontend/src/**/*.test.tsx             (guards, i18n key parity, client refresh-once)
```
Manual check at 412 px, light/dark, so/en, against the seeded backend.

### Prompt 7 — Marketplace pages
```
frontend/src/lib/{marketplace.ts, format.ts, actions/{offerActions.ts, orderActions.ts, deliveryActions.ts}}
frontend/src/features/listings/{HomePage, ListingCard, SellerVerificationBadge, FilterDrawer,
                                ListingDetailPage, Gallery, MakeOfferModal, ContactSeller, ReportModal}.tsx
frontend/src/features/sell/{SellWizard.tsx, steps/*.tsx, schemas.ts, PhotoUploader.tsx, AiAssistButton.tsx}
frontend/src/features/offers/OffersPage.tsx
frontend/src/features/orders/{OrdersPage, StatusRail, ReviewModal}.tsx
frontend/src/features/transport/{TransportPage, FindTransporters, MyRequests, TrackRequest, BecomeTransporter}.tsx
frontend/src/features/market/MarketPricesPage.tsx
frontend/src/features/procurement/{ProcurementPage, MatchesDrawer, ProcurementForm}.tsx
frontend/src/features/dashboard/{DashboardPage, AccountSettings, DeleteAccountDialog}.tsx
frontend/src/features/admin/{AdminPage.tsx, tabs/*.tsx}
frontend/src/api/hooks/*.ts            (React Query hooks per feature)
tests: lib/actions/*.test.ts and key component tests
```
Manual walk through the golden path at 412 px, each step reported.

### Prompt 8 — Hardening, E2E, deployment readiness
```
e2e/{playwright.config.ts, golden-path.spec.ts, guest-privacy.spec.ts, fixtures.ts}
backend/app/core/security_headers.py  (+ request-size middleware)
backend/Dockerfile  frontend/Dockerfile  frontend/nginx.conf (or Caddy static)
docker-compose.prod.yml  Caddyfile
DEPLOY.md  docs/STATUS.md  docs/SECURITY-AUDIT.md (pip-audit / npm audit findings)
```

---

## 4. Questions that block me

**Q1 (blocks Prompt 1's verification gate): runtime install.** This machine has no Docker, no PostgreSQL and only Python 3.14. Please install **one** of these:
- (a) **PostgreSQL 16** (EDB Windows installer) **and Python 3.12** from python.org. I'll then create `backend/.venv` on 3.12 and point `DATABASE_URL` at local Postgres. *Recommended: lightest option, and it matches CLAUDE.md's fallback.*
- (b) **Docker Desktop with WSL2.** Then `docker compose up` runs everything, and the Windows event-loop issue (E3) disappears.

Tell me which one, plus the Postgres superuser password/port if you choose (a). Put them in `backend/.env` yourself, or tell me to create a dev role with a password I generate and record only in `.env`.

**Q2 (blocks Prompt 1): repo location.** May I treat a folder outside OneDrive (e.g. `C:\dev\XooloMarket`) as the project root? Moving it is a step you'd do (or approve). If you'd rather stay in OneDrive, I'll proceed and exclude `node_modules`/`.venv` as far as possible, but sync problems are likely.

**Q3 (blocks Prompt 5's tests, so it can wait until then): transporter access to pickup details (S3).** Should the assigned transporter see the seller's phone and exact location once the buyer accepts their quote? This relaxes CLAUDE.md rule 5, so I won't assume it.

Not blocking. I'll use the default shown unless you object:
- **Q4.** Seed photos: generated placeholders (A14), unless you provide royalty-free photos with sources.
- **Q5.** LLM: Anthropic Messages API as the reference adapter, plus an OpenAI-compatible adapter behind the same interface (A6). Only mocked tests; no live calls.
- **Q6.** Git: `git init` locally, one branch per prompt, no remote (E5).
- **Q7.** All recommendations in §2 apply as written. Any you reject, tell me by number (e.g. "reject S1, keep review mandatory").

I'll stop here until you answer Q1–Q3.

---

## 5. Decisions log

| Date | Q | Decision |
|---|---|---|
| 2026-12-19 | Q1 | Native **PostgreSQL 16 + Python 3.12** (option a). The user installs both. `backend/.venv` uses 3.12, and `DATABASE_URL` points at local Postgres. The Windows SelectorEventLoop fix (E3) applies. |
| 2026-12-19 | Q2 | The project moves to **`C:\dev\XooloMarket`**. Claude copied the files there on 2026-12-19 and verified them by SHA-256. The OneDrive copy is left for the user to delete. |
| 2026-12-20 | Q1b | winget installed **PostgreSQL 19.0** instead of 16. Decision: keep 19 for local dev. **CI and docker-compose stay pinned to `postgres:16`**, so 16 is still the test gate and the production version. Don't use features newer than PG 16. |
| 2026-12-20 | Q3 | **Yes.** The assigned transporter may read the seller's contact (phone and exact location) through `GET /listings/{id}/contact` while that order's delivery request is `accepted`, `pickup_scheduled`, `picked_up` or `in_transit`. Access ends at `delivered`, `confirmed` or `cancelled`. CLAUDE.md rule 5 and SPEC §4 are updated to match. The buyer's own phone (`users.phone`) is shown to that transporter on the delivery request for the same window (PLAN D3). |
