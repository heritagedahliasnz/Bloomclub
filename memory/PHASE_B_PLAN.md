# Phase B — Subscription Engine · Build Plan

## Stripe integration (per integration_playbook_expert_v2)
- Library: `from emergentintegrations.payments.stripe.checkout import StripeCheckout, CheckoutSessionResponse, CheckoutStatusResponse, CheckoutSessionRequest`
- Env: `STRIPE_API_KEY=sk_test_emergent` (already in `/app/backend/.env`)
- Mandatory: `payment_transactions` collection · webhook `POST /api/webhook/stripe` · frontend polling for status
- Security: amounts are SERVER-CONFIGURED only. Frontend sends `plan_id` + `origin_url`.

## Data model (MongoDB collections to add)
1. **seasons** — `{id, name, starts_on, ends_on, is_current, created_at}`
2. **subscription_plans** — `{id, size: small|medium|large, frequency: weekly|fortnightly|monthly, length_weeks: 4|6|8|10|"season", price_nzd, deposit_pct: 0.25, season_id, active, sort_order}`
3. **subscriptions** — `{id, subscriber_user_id, plan_id, season_id, start_date, end_date, frequency, length_weeks, total_value, status: pending|active|paused|completed|cancelled, payment_mode: full|plan, deposit_paid_at, balance_paid_at, schedule[], grower_id (filled by allocation engine later), created_at}`
4. **payment_transactions** — per Stripe playbook: `{id, session_id, user_id, subscription_id, amount, currency, type: deposit|balance|full, status: initiated|paid|failed|expired, metadata, created_at, updated_at}`
5. Add `role: "subscriber"` to existing users collection (auto-created on first checkout success)

## Backend endpoints to add
- `GET  /api/public/seasons/current` — current season + active plans
- `POST /api/checkout/subscription` — body `{plan_id, payment_mode: 'full'|'plan', start_date, origin_url, recipient_email, recipient_name, gift?}` → creates `payment_transactions` row, returns Stripe session URL
- `GET  /api/checkout/status/{session_id}` — polls Stripe, idempotently activates subscription on first success
- `POST /api/webhook/stripe` — server-to-server confirmation
- Admin: `GET/POST/PATCH /api/admin/seasons`, `GET/POST/PATCH /api/admin/subscription-plans`
- Admin: `GET /api/admin/subscriptions` (lifecycle table)
- Subscriber: `GET /api/me/subscription`, `POST /api/me/subscription/pause|resume|cancel`

## Frontend deliverables
- `/subscribe` public wizard (size → frequency → length → start date → pay full vs 25% deposit → Stripe checkout)
- `/checkout/return` polls status, shows success animation, prompts subscriber to set password (account auto-created)
- Console: **Season Manager** + **Plan Editor** in a new "Subscriptions" tab
- Replace the Console "Subscribers" tab subtitle so the waitlist coexists with real subscribers

## Phase C preview (Subscriber Portal Stage 1)
- New `/subscriber` route, auth-gated by `role: "subscriber"`
- `<StickerGrid category="portal_navigation" />` filtered by `subcategory: subscriber`
- Tabs: Dashboard · My Subscription · My Deliveries · My Grower · Billing & Payments · My Account

## Phase E preview (Grower Portal Sticker Dashboard)
- New `/grower` route or upgrade `/portal` for `application.status = active` growers
- `<StickerGrid category="portal_navigation" />` filtered by `subcategory: grower`
- 14 tabs as listed in MASTER_SPEC

## Sequencing across turns
- **Turn N (next)**: backend models + endpoints + Stripe checkout + Season Manager admin UI + public `/subscribe` wizard + `/checkout/return` page
- **Turn N+1**: Subscriber Portal Stage 1 (Phase C)
- **Turn N+2**: Grower Portal Sticker Dashboard (Phase E) once user has uploaded the portal_navigation icons
