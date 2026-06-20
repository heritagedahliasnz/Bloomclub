# PRD — Heritage Bloom Club

## Status — Phase B Subscription Engine LIVE · 20 Jun 2026 ✅

Two-sided platform with full admin console, Phase 1 Media Library, and Phase B Subscription Engine (Stripe).

---

## What's live

### Public Bloom Club site (`/`)
HomePage, How It Works, **Subscribe (NEW)**, Meet the Growers, Territory Map, Become a Grower, About, Waitlist.
Lavender / plum `club-theme` palette; brand stained-glass assets centralised in `lib/brandAssets.js`.

### Phase B — Subscription Engine (NEW) ✅
- **Public `/subscribe` wizard** — 6-step flow (Size → Frequency → Duration → Payment → Details → Review)
- **Duration options**: Single delivery · January only · February only · March only · Whole season (Jan–Mar)
- **Payment modes**: Pay in full, or 25% deposit + balance closer to first delivery (single-delivery orders are full only)
- **Stripe checkout** via `emergentintegrations.payments.stripe.checkout` (server-controlled amounts in NZD)
- **/checkout/return** polling page, auto-creates subscriber account on payment success and prompts for password setup
- **Console "Subscriptions" tab** with 4 sub-panels:
  - **Plans** — grid + create/edit/duplicate/delete (status: active / paused / full / waitlist_only / closed)
  - **Seasons** — create/edit/delete; one current season at a time (auto-toggled)
  - **Subscribers** — lifecycle table with pause/resume/cancel actions
  - **Reports** — totals + revenue by tier + revenue by frequency + projected seasonal revenue
- **Seeded defaults**:
  - Season: Bloom Box Season 2027 (2027-01-01 → 2027-03-31, marked current)
  - 9 plans: Small/Medium/Large × Weekly/Fortnightly/Monthly at $65 / $90 / $120 per delivery
- **Subscriber self-service** endpoints: GET `/me/subscriptions`, POST `/me/subscriptions/{id}/pause|resume|cancel`

### Grower Portal
- **Stage 2 — Prospectus** (`/portal`): 15 chapters, knowledge check, acknowledgement
- **Stage 3 — Application** (`/application`): 7-step wizard with auto-save, signature pack, Acceptance Letter PDF

### The Club Console (`/admin`)
1. Overview · 2. Growers · 3. Applications · 4. **Subscriptions (NEW)** · 5. Waitlist · 6. Territory · 7. Media Library

### Media Library — Phase 1
- 19 categories, single/ZIP upload, search, archive, replace, delete
- `<StatusIcon name="..."/>` dynamic registry powered by `/api/status-icons`

### Auth
- **Club admin**: `heritagebloomclub@gmail.com` / `BloomAdmin2026!`
- **Legacy admin**: `admin@heritagedahlias.co.nz` / `BloomAdmin2026!`
- Subscriber accounts auto-created on successful checkout; subscriber sets their own password on the return page

---

## Roadmap

### Phase A · Asset System (DONE)
### Phase B · Subscription Engine (DONE 20 Jun 2026)
### Phase C · Subscriber Portal Stage 1 (NEXT — P1)
- New `/subscriber` route, auth-gated by `role: "subscriber"`
- Sticker-grid dashboard: My Subscription · My Deliveries · My Grower · Billing & Payments · My Account
### Phase D · Grower Portal Sticker Dashboard (P1)
- `/grower` upgrade for `application.status = active` growers, 14 sticker tabs
### Phase E · Allocation, Territory Matching, Delivery System, Stem Forecasting (P2)
### Phase F · Refactor — `server.py` & `seed_data.py` modularisation (P2)

---

## Backend endpoints (all prefixed with /api)

### Phase B · Subscription Engine
- `GET /public/seasons/current` — current season + active plans (with duration_options pricing matrix)
- `POST /checkout/subscription` — body `{plan_id, duration_mode, payment_mode, origin_url, recipient_*, delivery_*, is_gift, gift_message, preferred_start_date}`
- `GET /checkout/status/{session_id}` — idempotent polling, activates subscription on first paid response
- `POST /checkout/set-password` — for newly auto-created subscriber accounts
- `POST /webhook/stripe` — server-to-server confirmation
- `GET/POST/PATCH/DELETE /admin/seasons[/{id}]`
- `GET/POST/PATCH/DELETE /admin/subscription-plans[/{id}]` · `POST /admin/subscription-plans/{id}/duplicate`
- `GET /admin/subscriptions[?status=&season_id=]` · `GET /admin/subscriptions/report` · `POST /admin/subscriptions/{id}/status`
- `GET /me/subscriptions` · `POST /me/subscriptions/{id}/pause|resume|cancel`

### Admin / Club Console (admin auth required)
- `GET /admin/overview` · `GET /admin/growers` · `POST /admin/growers` (invite) · etc.
- `GET /admin/applications[?status=]` · decision + delete
- `GET/POST/PATCH/DELETE /admin/media`
- Waitlist CRUD

### Grower / Public
- Standard auth + content + waitlist + public growers/territories + status-icons registry

---

## Data model — Phase B collections

- `seasons` — `{id, name, starts_on, ends_on, is_current, notes, created_at}`
- `subscription_plans` — `{id, name, description, size, frequency, price_nzd, season_id, status, max_subscribers, delivery_radius_km, delivery_fee, pickup_option, courier_option, free_delivery_threshold, sort_order, tags, created_at}`
- `subscriptions` — `{id, subscriber_user_id, plan_id, plan_name, plan_size, plan_frequency, season_id, season_name, duration_mode, duration_label, start_date, end_date, delivery_count, total_value, payment_mode, deposit_paid_at, balance_paid_at, balance_due, status, delivery, is_gift, gift_message, schedule, grower_id, created_at}`
- `payment_transactions` — `{id, session_id, subscription_id, plan_id, season_id, duration_mode, delivery_count, preferred_start_date, recipient_email, recipient_name, amount, currency, type, status, metadata, delivery, is_gift, gift_message, total_value, created_at, updated_at, stripe_payment_status, stripe_session_status}`
- `users.role = "subscriber"` and optional `roles[]` list (grower can also subscribe)

## Pricing logic (server-controlled)
- Per-delivery price × delivery_count per duration_mode:
  - single = 1
  - january = 4 weekly / 2 fortnightly / 1 monthly
  - february = 4 weekly / 2 fortnightly / 1 monthly
  - march = 5 weekly / 2 fortnightly / 1 monthly
  - full_season = 13 / 6 / 3
- Deposit = 25% of total_value (full mode = 100%)
- Single-delivery orders are coerced server-side to payment_mode='full'

## Testing
- `/app/backend/tests/test_subscriptions.py` — 24/24 passing, 1 xfail documenting max_subscribers=0 edge case (now fixed)
- `/app/test_reports/iteration_5.json` — Phase B end-to-end report (100% pass rate)
- Earlier iterations 1-4 still green

## Environment
- `STRIPE_API_KEY=sk_test_emergent` (Emergent test key — works end-to-end with checkout.stripe.com test mode). User will swap to their own key when ready to launch.
