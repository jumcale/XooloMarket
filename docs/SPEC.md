# XooloMarket — Product & Technical Specification

The source of truth for behavior. When code and this spec disagree, fix the code or propose a spec change explicitly.

## 1. Stack

| Layer | Choice | Why |
|---|---|---|
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async, psycopg 3), Alembic | Typed, fast to build, good async story |
| DB | PostgreSQL 16 | Transactions and row locks prevent overselling; NUMERIC money; full-text search |
| Auth | Email + password (argon2id), JWT access token (15 min) + rotating refresh token (30 days, stored hashed, httpOnly Secure SameSite=Lax cookie) | No third-party dependency. Phone OTP can be added later behind the same interface |
| Rate limiting | slowapi (in-memory for dev; Redis-backed when `REDIS_URL` is set) | Protects login, register, offers and AI text |
| Files | `StorageBackend` interface: `LocalStorage` (dev), `S3Storage` (any S3-compatible: R2, MinIO, Spaces) | Swap without code changes |
| LLM | `LLMClient` interface with one HTTP implementation configured by env (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`) | Provider-agnostic; disabled cleanly when unset |
| WhatsApp | Meta WhatsApp Cloud API client in `integrations/whatsapp.py` | Optional; no-op when unconfigured |
| Frontend | React 18, TypeScript (strict), Vite, Tailwind, shadcn/ui, lucide-react, react-router-dom, @tanstack/react-query, recharts, next-themes, date-fns, react-hook-form + zod | Typed forms and validation that mirror the API schemas |
| Tests | pytest + pytest-asyncio + httpx AsyncClient; Vitest + Testing Library; Playwright for the end-to-end golden path | |
| Run | docker-compose (postgres, api, web); GitHub Actions CI with a Postgres service | |

## 2. Domain model (PostgreSQL)

All tables have `id UUID PK default gen_random_uuid()`, `created_at timestamptz default now()`, `updated_at timestamptz`. Money is `NUMERIC(12,2)`. Enums are PostgreSQL enums or CHECK constraints.

**users**
- `email` (unique, lowercased), `password_hash`, `full_name`, `role (user|admin)`, `is_active`, `deleted_at`, `preferred_lang (so|en)`.
- Seller verification flags live here, because they describe the seller: `phone_verified`, `identity_verified`, `business_verified`.

**refresh_tokens**
- `user_id`, `token_hash`, `expires_at`, `revoked_at`, `replaced_by`.

**listings**
- `marketplace_id` (unique, e.g. `XLM-CAMEL-000123`), `seller_id → users`, `seller_name_snapshot`, `seller_type (pastoralist|farmer|trader|exporter|cooperative)`.
- `title`, `species (camel|cattle|sheep|goat)`, `breed`, `sex (male|female|mixed)`, `age_years NUMERIC(4,1)`, `weight_kg NUMERIC(7,1)`, `color`.
- `health_status (healthy|vaccinated|needs_attention|unknown)`, `purpose (meat|milk|breeding|sacrifice|export|mixed)`.
- `quantity INT ≥1`, `quantity_available INT ≥0`, `description` (≤3000 characters), `price` (per head, >0), `currency (USD|SLSH)`, `price_type (fixed|negotiable|accept_offers)`.
- `region`, `district`, `public_location` (area name only), `video_url`.
- `status (draft|pending_review|published|reserved|sold|expired|suspended|rejected)`.
- Listing-level verification: `veterinarian_verified`, `inspection_completed`, `documents_uploaded`.
- `delivery_available`, `featured`, `views_count`, `search_vector tsvector` (generated from title, breed, description, district).
- Indexes on (status, species, region), price and `search_vector` (GIN).

**listing_photos**
- `listing_id`, `storage_key`, `position`, `width`, `height`.

**listing_price_history**
- `listing_id`, `price`, `note`, `created_at`.

**seller_contacts** (private, 1:1 with listings)
- `listing_id` (unique), `phone` (E.164 digits), `exact_location`.

**offers**
- `listing_id`, `buyer_id`, `seller_id`, `amount` (total for `quantity`), `quantity`, `currency`, `message` (≤500), `desired_date`, `delivery_required`.
- `status (pending|countered|accepted|rejected|withdrawn|expired)`, `counter_amount`, `order_id`.
- A partial unique index on `(listing_id, buyer_id) WHERE status IN ('pending','countered')` allows one open offer per buyer per listing.

**offer_events**
- `offer_id`, `actor_id`, `action`, `amount`, `created_at`.

**orders**
- `order_number` (unique, `XM-YYYYMMDD-XXXXXX`), `offer_id` (unique), `listing_id`, `buyer_id`, `seller_id`.
- Snapshots: `listing_title`, `species`.
- `quantity`, `amount`, `currency`, `delivery_required`.
- `status` (§5), `payment_status (pending|simulated_paid|confirmed|failed|refunded)`, `payment_method`, `payment_provider`.
- `commission_rate NUMERIC(4,3) = 0.050`, `commission_amount`, `seller_payout`.

**order_events**
- `order_id`, `actor_id` (null for system), `from_status`, `to_status`, `note`, `created_at`.

**transporter_profiles**
- `user_id` (unique), `business_name`, `owner_name`, `phone` (public by the transporter's choice), `vehicle_info`, `vehicle_capacity`, `service_areas TEXT[]`, `base_rate`, `rate_per_km`.
- `verified`, `rating`, `completed_jobs`, `active`.

**delivery_requests**
- `order_id` (unique for active requests), `transporter_profile_id`, `pickup_area`, `destination`, `preferred_date`, `special_requirements`, `quote_price`, `currency`.
- `status (requested|quoted|accepted|pickup_scheduled|picked_up|in_transit|delivered|confirmed|cancelled)`.

**delivery_events**
- Same shape as `order_events`.

**procurement_requests**
- `owner_id`, `company_name`, `contact_name`, `species`, `quantity`, `sex`, `age_min_years`, `age_max_years`, `weight_min_kg`, `weight_max_kg`, `health_requirements`, `origin_region`, `required_date`, `budget`, `currency`, `documentation_requirements`.
- `status (open|matched|in_progress|fulfilled|closed)`.

**reviews**
- `order_id` (unique per reviewer), `listing_id`, `reviewer_id`, `reviewee_id`, `reviewer_role (buyer)`, `rating 1–5`, optional `accuracy`, `condition`, `communication`, `reliability`, `delivery` (each 1–5), `comment` (≤1000).

**favorites**
- `user_id`, `listing_id`, unique on the pair.

**notifications**
- `user_id`, `type`, `params JSONB`, `link`, `read_at`.

**reports**
- `reporter_id`, `target_type (listing|user)`, `target_id`, `reason`, `details`, `status (open|reviewing|resolved|dismissed)`, `admin_note`.

**ai_usage**
- `user_id`, `day DATE`, `count`, unique on `(user_id, day)`.

Out of scope for v1: in-app chat (WhatsApp deep links cover it once contact unlocks) and real payments.

## 3. Authentication
- `POST /api/v1/auth/register` `{email, password (≥10 chars), full_name, preferred_lang}`
- `POST /api/v1/auth/login` (rate limit: 5/min per IP + email)
- `POST /api/v1/auth/refresh` (rotates the refresh token; reuse of a revoked token revokes the whole family)
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- Access token in memory on the client (not localStorage). The refresh token lives in an httpOnly cookie; the client refreshes silently on a 401.
- CORS allows only `FRONTEND_ORIGIN`. CSRF: the refresh/logout endpoints require a custom header (`X-Requested-With: xoolomarket`) in addition to SameSite=Lax.
- First admin: the `python -m app.cli create-admin` command. No self-promotion endpoint.

## 4. Authorization matrix (each row needs a test)

| Resource / action | Guest | Owner / party | Other user | Admin |
|---|---|---|---|---|
| Read published / reserved / sold listing | ✓ | ✓ | ✓ | ✓ |
| Read draft / suspended / rejected listing | ✗ | owner ✓ | ✗ | ✓ |
| Create listing | ✗ | ✓ | ✓ | ✓ |
| Edit listing fields | ✗ | owner, unless suspended or rejected | ✗ | ✓ |
| Set verification flags, `featured`, suspend or reject | ✗ | ✗ | ✗ | ✓ |
| Read seller contact | ✗ | owner; buyer with an order in payment_confirmed or later and not cancelled; the assigned transporter while that order's delivery request is accepted, pickup_scheduled, picked_up or in_transit | ✗ | ✓ |
| Create offer | ✗ | not on own listing | ✓ | ✓ |
| Read offer / order | ✗ | buyer or seller | ✗ | ✓ |
| Offer / order / delivery actions | ✗ | per state machines §5 | ✗ | per state machines |
| Read delivery request | ✗ | buyer, seller, assigned transporter | ✗ | ✓ |
| Create review | ✗ | order buyer, via `complete_with_review` | ✗ | ✗ |
| Notifications | ✗ | own only | ✗ | own only |
| Reports: create / read | ✗ | create; read own | ✗ | all; resolve |
| Admin endpoints | ✗ | ✗ | ✗ | ✓ |

Responses: 401 when unauthenticated. **404 (not 403) when a non-party asks for a private resource**, so IDs aren't confirmed to outsiders. 403 when the user can see the resource but may not perform the action. 409 for invalid state transitions.

## 5. State machines (in `services/`, one transition table each)

### Offer
| Action | From | Actor | To / effect |
|---|---|---|---|
| accept | pending | seller | → accepted, creates Order (below) |
| reject | pending | seller | → rejected |
| counter | pending | seller | → countered, sets `counter_amount` (>0, ≤1e9) |
| withdraw | pending | buyer | → withdrawn |
| accept | countered | buyer | → accepted at `counter_amount`, creates Order |
| reject | countered | buyer | → rejected |
| withdraw_counter | countered | seller | → pending at the original amount |

**Accept procedure (one transaction):**
1. Lock the listing row (`FOR UPDATE`), then the offer row.
2. Re-check that the listing is `published`, the offer is still in the expected status, and `quantity_available ≥ offer.quantity`. If not, set the offer to `expired` and return 409 `listing_unavailable`.
3. Decrement `quantity_available`. If it reaches 0, set the listing to `reserved`.
4. Create the Order with `amount` = the agreed amount, `commission_amount = round_half_up(amount × 0.05, 2)` and `seller_payout = amount − commission_amount`, then write the order and offer events.
5. Commit, then notify the other party.

**Offer creation rules:**
- The listing must be `published` and the buyer must not be its owner.
- `1 ≤ quantity ≤ quantity_available`; `0 < amount ≤ 1e9`.
- A fixed-price listing requires `amount == price × quantity`.
- `desired_date` must be today or later.
- One open offer per buyer per listing (enforced by the DB index and turned into 409 `duplicate_offer`).

### Order
| Action | From | Actor | To |
|---|---|---|---|
| pay_demo | created | buyer | payment_confirmed (events: created→payment_initiated by buyer, then payment_initiated→payment_confirmed by system; payment_status `simulated_paid`, method `demo`, provider `sandbox`) |
| mark_collected | payment_confirmed, transport_requested | seller, or the assigned transporter | collected |
| mark_in_transit | collected | seller, or the assigned transporter | in_transit |
| mark_delivered | in_transit | seller, or the assigned transporter | delivered |
| confirm_receipt | delivered | buyer | received |
| complete_with_review | received | buyer | completed + Review |
| cancel | created | buyer, seller, admin | cancelled; returns quantity (listing reserved → published) |
| dispute | payment_confirmed … received | buyer, seller | disputed |
| resolve_dispute | disputed | admin | completed or cancelled (with note) |

`transport_requested` is set by the system when a delivery request is created for the order.

### Delivery request
| Action | From | Actor | To |
|---|---|---|---|
| (create) | — | order buyer; order must be payment_confirmed | requested (order → transport_requested) |
| quote | requested | assigned transporter, or any active verified transporter if unassigned (who then becomes assigned) | quoted |
| accept_quote | quoted | buyer | accepted |
| schedule_pickup | accepted | transporter | pickup_scheduled |
| mark_picked_up | pickup_scheduled | transporter | picked_up (order → collected) |
| mark_in_transit | picked_up | transporter | in_transit (order → in_transit) |
| mark_delivered | in_transit | transporter | delivered (order → delivered) |
| confirm | delivered | buyer | confirmed (transporter `completed_jobs` + 1) |
| cancel | requested, quoted, accepted | buyer | cancelled (order → payment_confirmed) |

### Listing status
- Owner: draft→published, published→draft, published→sold, published→expired, reserved→published (only if no active order exists).
- Admin: any status.
- Suspended and rejected listings can't be edited or republished by the owner.

## 6. API surface (`/api/v1`)

All list endpoints use cursor or page pagination (`limit` ≤ 50). All errors return `{ "code": "snake_case", "message": "English fallback", "details": {...} }`.

**Listings**
- `GET /listings?q&species&region&district&max_price&verified_only&delivery&sort&page`
- `GET /listings/featured`
- `GET /listings/{id}`
- `POST /listings` (creates the listing, its contact, photos and initial price-history entry in one transaction)
- `PATCH /listings/{id}`
- `POST /listings/{id}/status {status}`
- `POST /listings/{id}/view` (guests allowed; deduplicated per IP+listing per 6 hours)
- `GET /listings/{id}/contact`
- `POST /listings/ai-text` (20 calls per user per day)

**Uploads**
- `POST /uploads/images`
- Validate by magic bytes (JPEG, PNG, WebP), max 8 MB, max 8 per listing.
- Re-encode with Pillow, strip EXIF, resize to max 1600 px, generate a 400 px thumbnail.
- Returns a `storage_key` and URLs.

**Offers**
- `POST /listings/{id}/offers`
- `GET /me/offers?role=buyer|seller&status`
- `POST /offers/{id}/actions {action, counter_amount?}`

**Orders**
- `GET /me/orders?role&status`
- `GET /orders/{id}` (with its events)
- `POST /orders/{id}/actions {action, note?, review?}`

**Transport**
- `GET /transporters?region`
- `PUT /me/transporter-profile`
- `POST /orders/{id}/delivery-requests`
- `GET /me/delivery-requests?as=buyer|seller|transporter`
- `POST /delivery-requests/{id}/actions {action, quote_price?}`
- `GET /delivery-requests/open` (requested and unassigned, in the transporter's service areas)

**Procurement**
- `GET /procurement`
- `POST /procurement`
- `PATCH /procurement/{id}`
- `GET /procurement/{id}/matches` (published listings that match species, region, sex, age, weight and available quantity)

**Engagement**
- `GET /me/favorites`, `PUT /listings/{id}/favorite`, `DELETE /listings/{id}/favorite`
- `POST /reports`
- `GET /me/notifications`, `POST /me/notifications/read {ids | all}`
- `GET /users/{id}/reviews` (public: rating summary + recent reviews)

**Dashboard**
- `GET /me/dashboard`: the user's own counts plus revenue = sum of `seller_payout` on completed orders as seller.

**Market**
- `GET /market/prices?region&months=6`
- Computed by SQL from published, reserved and sold listings: average, min, max and sample count per species × region × month.
- Responses carry `data_type: "asking"` and are cached for 10 minutes.

**Account**
- `DELETE /me {confirm: "DELETE"}`: returns 409 `active_orders` while any order is in payment_confirmed…received.
- Otherwise: expire the user's listings, delete their contacts, favorites and notifications, withdraw open offers, anonymize the user (email → `deleted+{id}@invalid`, name → "Deleted user", `is_active=false`, `deleted_at`) and revoke all refresh tokens.
- Orders and reviews are kept for the counterparty's records.

**Admin**
- `GET /admin/overview` (GMV from completed orders, commission, counts by status, open reports, users)
- `GET /admin/listings`, `PATCH /admin/listings/{id}` (status, verification flags, featured)
- `PATCH /admin/users/{id}` (seller verification flags, `is_active`)
- `GET /admin/reports`, `PATCH /admin/reports/{id}`
- `PATCH /admin/transporters/{id}` (verified)
- `POST /admin/orders/{id}/resolve`

**Ops**
- `GET /healthz` (liveness)
- `GET /readyz` (DB reachable)

## 7. Integrations

**WhatsApp (`integrations/whatsapp.py`)**
- `send_text(to, body) -> SendResult`
- Configuration: `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_GRAPH_VERSION`. If any is missing, return `SendResult(sent=False, reason="whatsapp_not_configured")` without raising.
- Normalize phone numbers to digits, drop a leading `00`, add `252` to a local mobile number (`063…` or `63…`), and require at least 8 digits. Bodies are capped at 1000 characters; messages are bilingual with Somali first.
- Called after commit for: new offer → seller, counter accepted → seller, buyer order actions → seller.
- Failures are logged with a reason code and never surface to the user. No endpoint exposes arbitrary sending.
- Known platform limit: free-form text only reaches users inside Meta's 24-hour customer-service window; business-initiated messages need approved templates. Keep `send_template()` stubbed behind the same interface, and verify the current Graph API version in Meta's docs.

**LLM (`integrations/llm.py`)**
- `generate_listing_text(attrs, lang) -> {title_en, title_so, description_en, description_so}`
- Strict JSON output, validated with Pydantic, with a 20 s timeout.
- The system prompt forbids inventing health claims, certifications or prices.
- When unconfigured, the endpoint returns 503 `ai_unavailable` and the UI hides the button.

**Storage (`integrations/storage.py`)**
- `put`, `url`, `delete`. `LocalStorage` serves from `/media` in dev; `S3Storage` uses presigned or public-read URLs, depending on config.

## 8. Frontend

**Design**
- Warm off-white `#faf8f3` base, emerald-800 brand, stone text palette.
- White `rounded-2xl` cards with `border-stone-200`. Species emoji chips 🐪🐄🐑🐐. Uppercase tracking-wide section labels.
- Mobile-first at 410–430 px: fixed 5-tab bottom nav (Browse, Sell, Orders, Transport, Dashboard) below 1024 px, `env(safe-area-inset-*)` padding, `pb-20 lg:pb-0` on `<main>`.
- `user-select: none` on interactive elements, with a `.selectable` utility for descriptions. Modals become bottom sheets on mobile. 44 px touch targets, visible focus rings.
- Dark mode with System/Light/Dark plus a quick toggle; every surface stays readable.

**i18n**
- `so.json` and `en.json` dictionaries, Somali by default, choice persisted, `useLanguage()` returns `{lang, toggle, isSo, t}`.
- API error `code` → dictionary key. Notification `type` + `params` → dictionary template.

**Auth UX**
- Header shows "Gal / Sign in" when signed out. When signed in: avatar menu with name, Dashboard and "Ka bax / Sign out".
- Login and register pages; register asks for the preferred language.
- Route guards: `RequireAuth` for `/dashboard`, `/offers`, `/orders`, `/sell`, `/transport/requests`; `RequireAdmin` for `/admin` (shows a bilingual 403).
- `useRequireAuthAction()` wraps every mutating button and redirects to login with a return URL.

**Pages**
- **Home `/`:** hero + search, species chips, featured row, market snapshot ("asking prices"), results grid, a filter drawer synced to URL params, skeletons, empty state, "how it works", seller CTA.
- **ListingCard and SellerVerificationBadge:** tier + a 6-dot visualizer with an honest tooltip.
- **ListingDetail `/listing/:id`:**
  - Gallery with arrows, thumbnails and a counter; attributes; health & verification panel; seller panel with rating; description; price history; favorite; view ping.
  - Make Offer modal; Contact Seller (contact endpoint → phone + WhatsApp deep link, or the "unlocks after a confirmed order" message); Report modal; Request Transport link.
  - The owner sees Edit instead of Make Offer.
- **Sell `/sell`, `/sell/:id/edit`:**
  - 7-step wizard (type → photos → info → location → price → health → preview) with react-hook-form + zod per step.
  - Photo upload with progress. AI assistant button (hidden on 503). Cascading region/district.
  - Phone and exact location marked "Private — shown only to buyers with a confirmed order".
  - Honest documents disclaimer. Publish → toast → Dashboard.
- **Offers `/offers`:** Received/Sent tabs with an event timeline per offer; only allowed actions are shown, with an inline counter input.
- **Orders `/orders`:** 9-dot status rail and only allowed actions. Pay Demo shows a 1.5 s "Processing (Demo)" state. The review modal has stars, sub-ratings and a comment.
- **Transport `/transport`:** Find Transporters; My Requests (as buyer, seller or transporter) with quote, accept and progress actions; Track; Become a Transporter form; `?order=<id>` preselects an order.
- **Market Prices `/market-prices`:** region filter, stat cards, recharts bar chart, regional breakdown, species table with sample counts; labeled as asking prices.
- **Procurement `/procurement`:** request cards, a matches drawer, a post form, and close for owners.
- **Dashboard `/dashboard`:** own stats, my listings with status actions, recent offers and orders, quick actions, account settings (theme, language, profile, delete account).
- **Admin `/admin`:** Overview, Listings, Users, Orders/disputes, Reports, Transporters.
- **Notifications:** header bell with unread count and a dropdown list.
- **404 page.**

**Data**
- React Query for all server state; invalidate after mutations.
- The typed API client attaches the access token and refreshes once on 401.
- Optimistic UI only for favorites.

## 9. Seed (`python -m app.seed`, idempotent, dev only)
- 1 admin and 8 users (sellers, buyers, 2 transporters, 1 exporter) with known dev passwords, printed once.
- 24 listings across all species and all six regions (Awdal, Sanaag, Sool, Togdheer, Maroodi Jeex, Saaxil) with realistic districts, varied verification and 4 featured.
- Photos from `backend/seed_assets/` (royalty-free; record their sources in `seed_assets/SOURCES.md`).
- Contacts, offers, orders and delivery requests in every state; reviews; 3 procurement requests.

## 10. Quality bar
- **Backend:** ruff + mypy clean. Tests cover every row of §4, every transition in §5 (allowed and forbidden), money rounding, and a **concurrency test** where two simultaneous accepts on the last unit result in exactly one order.
- **Frontend:** strict TypeScript and ESLint clean. Unit tests for the state-to-actions mapping, i18n completeness (both dictionaries have identical keys) and the route guards.
- **E2E (Playwright, mobile viewport 412×915):** register → list an animal → second user offers → counter → accept → pay demo → transport → deliver → confirm → review, once in Somali and once in English.
- **Security:** no secrets in the repo; security headers (CSP, HSTS in prod, X-Content-Type-Options, Referrer-Policy); request size limits; structured JSON logs with request IDs and no PII.
- **Accessibility:** labeled inputs, focus trap in modals, color contrast AA in both themes.
