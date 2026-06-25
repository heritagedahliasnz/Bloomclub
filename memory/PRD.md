# PRD — Heritage Bloom Club


## Etchery Partnership login + Watering Block Lab (25 Jun 2026) ✅ NEW
- New `etchery` role with seeded partner login: `partner@theetcheryco.nz` / `EtcheryBloom2026!` (overridable via `ETCHERY_EMAIL` / `ETCHERY_PASSWORD` env).
- `require_etchery_or_admin` guard added; all `/api/admin/etchery/*` routes now accept either admin or etchery role. All other `/api/admin/*` routes still require admin only.
- AdminPage filters its sidebar by role: etchery sees ONLY the Etchery Partnership tab and is labelled "Etchery Partner".
- New public marketing page at `/partnership/etchery` with the partner logo, hero copy, three pillar cards, an external link to https://theetcheryco.nz, and an Etchery sign-in CTA. Linked from the public footer (Network column).
- New backend module `etchery_lab.py` + collection `etchery_lab_posts`. Endpoints: list (with rollup), create, get, patch, status, delete, attachments add/delete, comments add/delete. Base64 attachments inline; 14MB per-post cap; 12-attachment cap; mime allowlist (images, PDFs, ZIP, CAD .stl/.step/.dwg/.obj/.3mf, docs).
- Frontend Watering Block Lab panel replaces the old placeholder. Full team-page experience: kind selector (Idea/Concept/Design/Prototype/Decision/Question), status pipeline (open→shortlisted→in_progress→done|parked), drag-into-button file upload everywhere (composer, "Add files" on detail, comment attach), threaded comments with their own attachments, edit/delete, tag pills, rollup tiles.
- Test coverage: 18-test pytest suite at `/app/backend/tests/test_etchery_lab.py`, all passing. Full Playwright E2E run confirmed.



## Public Area Map rebuild (24 Jun 2026) ✅ NEW
- New lightweight `area_pins` collection + `/api/public/area-map` + `/api/admin/area-map` (in `area_map.py`). Independent of the older `territories` allocation engine.
- Three statuses per pin: `open` (lilac, taking subscribers), `pending` (gold, coming soon), `looking` (light dot, "Apply to grow with us"). Each pin carries a `waitlist_teaser` count for cheeky scarcity.
- Seeded defaults: Wellington / New Plymouth / Queenstown OPEN; Waikato + Taupo PENDING; remaining 12 NZ regions LOOKING with believable tease numbers (2 to 19).
- `NZTerritoryMap` rewritten to status-driven pins with city-level coords (Wellington, New Plymouth, Taupo, Queenstown) layered on region centroids. Back-compat shim preserves all existing callers using legacy `pins` prop.
- New admin panel `ConsoleAreaMap` replaces the old complex Territory tab: status dropdown + inline tease number per row, click-pin-to-edit on the map, "Reseed defaults" button, full add/edit modal.
- Public `/territories` page rebuilt with three card sections (Open / Coming soon / Looking) and per-area CTAs.
- HomePage hero pill now reads tease totals from `/public/area-map` (e.g. "205 on the waitlist · 5 regions").
- Old `ConsoleTerritory.jsx`, `territories.py`, and `/public/territories` left in place for the backend allocation engine; not surfaced in admin UI.



## Home Banner Crop Fix (24 Jun 2026) ✅ NEW
- Replaced legacy banner JPG with user-supplied cropped PNG.
- Compressed to WebP (1600 wide, q88, ~390 KB) and served locally from `/banner-home.webp`.
- `BRAND_ASSETS.banner` now points to the local WebP. Hero CSS unchanged (object-contain, drop-shadow).
- Verified visually on desktop (1920) and mobile (390) viewports - both render cleanly with no awkward whitespace.



## Phase E2 — Plant Tags + Tag Orders + Footer wiring (24 Jun 2026) ✅ NEW
### Plant Tags catalogue
- New `etchery_tag_products` collection. Auto-seeds Style A (Standard $4.50, $1.20 cost) and Style B (Premium $9.50, $3.40 cost) on first list call.
- Fields: name, style (standard|premium), material, colour_options[], production_cost, retail_price, active, description, image_url.
- DELETE blocks (400) when any order references the product. Deactivate via `active=false` instead.
- Frontend: `etchery/TagProductsPanel.jsx` - card grid with thumbnail, cost/retail/margin tiles, colour pills, full create/edit modal.

### Tag Orders + 7-stage workflow
- New `etchery_tag_orders` collection. Auto-incrementing `order_number` starting at 101.
- Multi-line items: each line has plant_name, style, colour, quantity, unit_price, production_cost. Server computes line totals + order totals (quantity, revenue, cost, profit) on every read.
- 7-stage flow: new → confirmed → sent_to_etchery → in_production → ready → completed. Plus non-linear `issue` branch reachable from any state.
- Timeline: every status change pushes a {at, by, by_name, from, to, note} entry. Atomic `$push` so concurrent updates won't drop entries.
- Endpoints: GET list (status filter), GET single, POST create, PATCH update, POST /status (transition + timeline), DELETE.
- Frontend: `etchery/TagOrdersPanel.jsx` - row list with status pill + "Advance to {next}" shortcut, full modal editor with multi-line add/remove, live client-side totals preview, all 7 status buttons + Issue, reverse-chrono timeline list.

### Dashboard live data
- `/admin/etchery/dashboard` now returns real numbers: orders_this_month (ISO prefix match), in_production count, completed count, revenue/cost/profit summed across completed orders. Financials block mirrors the same totals.

### PublicFooter wired to CMS
- `footer.tagline`, `footer.copyright`, `footer.contact_email` now read via `useSiteContent()`. Admin can edit each in Site Content > Footer and the public site updates without a deploy.

### Testing
- iteration_15.json: 19/19 backend tests PASS on new `tests/test_etchery_e2.py` (auth gating 4, tag products CRUD + delete-block 6, tag orders CRUD + totals + timeline + filter 7, dashboard rollup 2). 100% frontend on Plant Tags CRUD, Tag Orders create/advance/status filter/editor reopen/all 7 status buttons, and PublicFooter mailto.
- Post-test fixes: added `data-testid` to order line `unit_price` and `production_cost` inputs + timeline entries.


## Phase N — Site Content CMS + Pre-approved Grower + Auto-publish bug (24 Jun 2026) ✅ NEW
### Site Content CMS
- New backend module `/app/backend/site_content.py` (~195 LoC): seeds ~23 keys across 6 pages on first request; GET /admin/site-content groups by page; PATCH /admin/site-content/{key} writes updated_at/updated_by; POST /admin/site-content/{key}/reset reverts to default; GET /public/site-content returns flat {key: value} for the client.
- New `SiteContentProvider` + `useSiteContent()` hook with `t(key, fallback)` helper; mounted in App.js so every public page receives live updates after a save.
- New `ConsoleSiteContent.jsx` admin tab (sidebar item "Site Content" with the Type icon): 6 page tabs, inline text/textarea editors, search, per-row Save + Reset + "just saved" feedback.
- Wired HomePage hero (headline, both CTAs, growers heading, waitlist heading + sub), AboutPage (headline + body), BecomeAGrowerPage (eyebrow, headline, sub, CTA), GrowersPage (eyebrow, headline, sub), TerritoriesPage (eyebrow, headline, sub). Footer keys are seeded but not yet wired in PublicFooter.jsx (next pass).

### Pre-approved Grower path (3rd manual onboarding mode)
- New POST /api/admin/growers/manual-pre-approved (server.py). Status='approved' (not draft), decision_at + decided_by set, signatures=[], stage3_unlocked=true. Grower signs in with the temp password, completes docs + signature, status auto-promotes to 'active' via existing signature handler. onboarding_path='pre_approved' is tagged for UI.
- ManualGrowerModal.jsx now shows 3 mode cards: Submit Application · Pre-approved (Docs only) · Bypass & Add Directly. Submit button text and status pill text both vary per mode.

### Auto-publish bug fix
- GET /api/public/growers now filters by `grower_profiles.show_on_public_site=true` BEFORE returning anything. Defensive: matches by both `applications.user_id` and `applications.id` to cover the legacy/new grower_id semantic drift the testing agent flagged.
- Previous behaviour: any approved/active grower auto-leaked to /growers regardless of admin's publish toggle. Now: nothing surfaces until admin explicitly clicks Publish in the Grower Profile Editor.

### Testing
- iteration_14.json: backend 12/12 pass on new `test_iteration14_publish_preapproved_cms.py` (3 skips are intentional - require a published grower fixture); frontend 100% on the 3-mode modal + CMS editor live update flow.
- Full regression: 72 passed, 2 skipped across test_phase_h.py + test_phase_h_iter9.py + test_iteration14_publish_preapproved_cms.py + test_territories.py + test_manual_entry.py. The TEST Sign Farm fixture grower that was orphaned during an earlier DB purge was re-seeded.

### Minor architectural note (deferred)
- `grower_profiles.grower_id` field is written as application.id by the legacy admin GET-init path AND as user.id by the newer manual-direct path. Public listing now matches both for safety, but the canonical schema should be standardised on user_id with a one-shot migration when convenient. Tracked as a follow-up.


## Etchery Partnership EP-1 — Scaffold (24 Jun 2026) ✅ NEW
- New top-level admin tab **"Etchery Partnership"** (Handshake icon) between Territory and Media Library.
- 9-section sub-nav: Dashboard · Plant Tags · Tag Orders · Watering Block Program · Grower Watering Database · Supplies · Financials · Reports · Etchery Notes.
- **Dashboard panel**: 4 widget groups (Plant Tags, Watering Blocks, Supplies, Financial Summary) with all tiles in place. Numbers are zero/placeholder until E2-E4 modules populate them.
- **Etchery Notes**: full CRUD wired today — create / list / filter by category (Production · Design · Supply · Meeting · Block Development · General) / edit / delete. Each note stores title, body, author, timestamps. Use as a shared partnership log immediately.
- **All other 7 sections**: rich placeholder panels describing the upcoming functionality + checklist of fields/features, so the user knows what's coming in E2 (Plant Tags + Tag Orders), E3 (Watering Blocks + Grower DB), E4 (Supplies + Financials + Reports).
- Backend: new `/app/backend/etchery.py` module (110 LoC) with `attach_etchery(api, db, require_admin)` wiring 5 endpoints: GET /admin/etchery/dashboard, GET/POST/PATCH/DELETE /admin/etchery/notes.
- Frontend: new `/app/frontend/src/components/console/ConsoleEtchery.jsx` (~350 LoC) keeps all panels in one file so the framework is easy to extend module-by-module.
- Smoke tested: dashboard renders, sub-nav switches between all 9 sections, notes CRUD works via curl.


## Phase E / M2 — Territory CRUD + Interactive NZ Map (23 Jun 2026) ✅ NEW
- New backend module `/app/backend/territories.py` (370 lines) keeps server.py lean. Idempotently seeds one default territory per NZ region on first admin GET.
- Endpoints:
  - `GET /api/admin/territories?region=&status=&include_archived=` — returns enriched list (current_subscribers, waitlist_count, revenue_nzd, available_spaces, capacity_used_pct) + totals tiles + nz_regions.
  - `POST /api/admin/territories` — create with duplicate-name-per-region guard.
  - `GET /api/admin/territories/{id}` — single territory.
  - `PATCH /api/admin/territories/{id}` — partial update (status, color, sticker, capacities, delivery_days, growers, notes).
  - `POST /api/admin/territories/{id}/archive` + `/unarchive` — soft archive.
  - `DELETE /api/admin/territories/{id}` — hard delete only when no subscriptions reference it; otherwise 400.
  - `POST /api/admin/territories/{id}/assign-grower` + `/remove-grower` — primary OR backup role.
  - `POST /api/admin/territories/merge` — merges source ids into a new target, redirects subscriptions + waitlist, archives sources, sums capacities.
  - `GET /api/public/territory-map` — public-safe (admin fields excluded).
- New frontend page `ConsoleTerritory.jsx` (665 lines, 9 sub-components):
  - 5 stats tiles (territories / active / waitlist / subscribers / revenue)
  - Search input + region filter + status filter + 'Include archived' toggle
  - 50/50 grid: NZTerritoryMap (clickable region pins toggle the filter) on the left, region-grouped territory cards on the right
  - Each card: sticker badge with colour-tinted frame, name, region, status pill, subscriber count, capacity progress bar
  - Editor modal: full field set including a 10-sticker grid picker, native colour picker, capacity controls (subscribers/weekly/fortnightly/monthly/seasonal), 7 delivery-day chips, primary grower select, backup growers checkbox list, notes
  - Merge mode: toggle, multi-select cards across regions, summary modal, merge action
  - New territory modal with the same field set
- 10 stained-glass sticker assets compressed to WebP (~5-12 KB each) under `/app/frontend/public/territory-stickers/` (keys: bloom, bud, petal, garden, leaf, trophy, ribbon, blossom, delivery, bouquet) sourced from the user-provided cropasaurus-pack.
- Testing: iteration_12.json — backend pytest 17/17 PASS on new `tests/test_territories.py`; frontend 100% PASS on all M2 flows (map click toggles filter, CRUD, archive/unarchive, hard delete, merge with capacity summing, sticker picker, capacity bar). One LOW-priority `<span>-inside-<option>` React warning was fixed post-test by inlining the option label into a template literal.


## Phase M1 — Manual Grower & Subscriber Entry (23 Jun 2026) ✅ NEW
- Backend: 3 new admin endpoints
  - `POST /api/admin/growers/manual-application` — admin pre-fills application on grower's behalf; creates user (must_change_password=true) + draft application with `created_by_admin=true` + progress doc with stage3_unlocked=true. Returns temp_password + application_id.
  - `POST /api/admin/growers/manual-direct` — bypasses application flow; creates user + active+activated application + grower_profile shell + unlocked progress doc. Persists founding_grower, weekly_capacity_boxes, payment_split_pct, start_date.
  - `POST /api/admin/subscribers/manual` (in subscriptions.py) — creates subscriber user (via `_ensure_subscriber_user`) + active subscription bypassing Stripe. Supports payment_status ∈ {paid, comp, pending}, is_gift+gift_message, assigned_grower_id. Queues `subscriber_admin_welcome` email.
- `_public_application` now surfaces `created_by_admin` + `onboarding_path` (`admin_application` | `direct` | `self_serve`) so the UI can render the correct status pill.
- Frontend:
  - New `ManualGrowerModal.jsx` with mode toggle (Submit Application vs Bypass & Add Directly). Application mode shows experience/story sections; direct mode shows founding-grower checkbox + capacity + payment split + start date. Success panel renders temp_password (with copy button) and status pill.
  - New `ManualSubscriberModal.jsx` with plan dropdown (active plans), duration, optional assigned-grower dropdown (filtered to active/approved), full delivery address, payment_status select, gift toggle + message.
  - `ConsoleGrowers.jsx`: new "Add manually" button alongside "Invite a Grower".
  - `ConsoleSubscriptions.jsx`: new "Add subscriber manually" button on the Subscribers sub-tab.
- Testing: iteration_11.json — backend pytest 14/14 PASS on new `test_manual_entry.py`; both grower flows (Application + Direct) verified end-to-end on Playwright; subscriber modal verified after dropdown fix (grower options now resolve to `g.user.id` not `g.id`). 46 leftover test users + related rows purged.


## Code review cleanup (23 Jun 2026, post Phase H+) ✅
- 🔴 **Security**: hardcoded test credentials in `test_grower_portal.py` moved into env-driven helpers (`grower_fixture_credentials`, `subscriber_fixture_credentials` in `_helpers.py`). Dev defaults retained for local convenience; CI / prod must supply `TEST_GROWER_EMAIL/PASSWORD`, `TEST_SUBSCRIBER_EMAIL/PASSWORD`.
- 🔴 **Security**: Admin Test-Mode impersonation token migrated from `localStorage` → `sessionStorage` in `api.js` + `TestLoginPage.jsx`. Tab-scoped storage limits XSS persistence and matches the "one test session per tab" design intent. httpOnly cookies remain the primary auth surface for normal users.
- 🟡 **Empty catch removed**: `api.js` interceptor now logs `console.warn(...)` instead of silently swallowing storage errors.
- 🟡 **Static computation hoisted**: `SubscriberPage` precomputes `STICKER_SECTIONS` at module scope (eliminates per-render `SECTIONS.filter(...)` call).
- 🟡 **Array index keys**: all 17 instances in `ChapterBlocks.jsx` replaced with stable composite keys (`${type}-${i}`, `${name}-${i}`, etc.).
- 🟢 Lint clean on all edited files; backend pytest 37/37 PASS across `test_grower_portal.py`, `test_phase_h.py`, `test_phase_h_iter9.py`. Smoke screenshot of `/growers` confirms the listing renders with 1 clickable "View profile" affordance for the published grower.
- 🟡 **Deferred to Phase G** (overlaps with planned refactor): the 47 missing react-hooks deps, `subscriptions.py`/`server.py` function complexity, and component splits (`ChapterBlocks.Block`, `ApplicationWizard`, `AdminApplications.ApplicationDetail`).

## Status, Phase C Subscriber Portal Stage 1 LIVE · 20 Jun 2026 ✅

Two-sided platform with full admin console, Phase 1 Media Library, Phase B Subscription Engine (Stripe), and Phase C Subscriber Portal (this iteration).

---

## What's live

### Public Bloom Club site (`/`)
HomePage, How It Works, Subscribe, Meet the Growers, Territory Map, Become a Grower, About, Waitlist.

### Phase B — Subscription Engine ✅ (Stripe, 9 plans, full duration matrix)
### Phase C — Subscriber Portal Stage 1 ✅ NEW
- **`/subscriber` route**, role-gated (subscriber or admin), redirects on login
- 6 panels in a sticker-grid sidebar (with Lucide fallback stained-glass icons until your custom stickers arrive):
  - **Dashboard** — welcome card + balance-due notice + 5 sticker tiles
  - **My Subscription** — full plan stats + pause/resume/cancel
  - **My Deliveries** — computed schedule based on duration + frequency
  - **My Grower** — "Matching soon" empty state (allocation engine = Phase E)
  - **Billing & Payments** — payment history table + "Pay balance with Stripe" button
  - **My Account** — profile (name, phone, delivery address, marketing opt-in) + password change
- **Email outbox** stub: every transactional email queued in `db.email_outbox` collection
- **Admin Console "Email Outbox" tab** with status filters (All / Queued / Sent / Failed)
- Welcome toast on first portal visit after checkout

### Backend endpoints added (all under /api)
- GET `/me/dashboard` (aggregated overview)
- GET `/me/payments`
- POST `/me/subscriptions/{id}/balance-checkout`
- PATCH `/me/profile`
- POST `/me/password`
- GET `/admin/email-outbox[?status=]`

### Em-dash sweep ✅
- 42 files cleaned across backend, frontend, docs, and tests
- Zero `—` or `–` characters remain in any code file
- Em-dash placeholders (`"—"` in JSX defaults) replaced with `·` (bullet)

---

## Roadmap

### Phase A · Asset System (DONE)
### Phase B · Subscription Engine (DONE)
### Phase C · Subscriber Portal Stage 1 (DONE 20 Jun 2026)
### Phase D · Grower Portal Sticker Dashboard (NEXT, P1)
- `/grower` upgrade for `application.status = active` growers, 14 sticker tabs
### Phase E · Allocation Engine + Territory Matching + Delivery System + Stem Forecasting (P2)
### Phase F · Email Provider Integration (NEW, blocking real comms)
- User chose: SendGrid (sender = `heritagebloomclub@gmail.com`, no DNS needed with Single Sender Verification)
- API key TBD by user
- Flush `db.email_outbox` automatically once key arrives
### Phase G · Refactor `subscriptions.py` (now 1,005 lines) + `server.py` (1,720 lines) + `seed_data.py` (4,111 lines) into routers/models (P2)

---

## Auth & test credentials
- **Admin**: `heritagebloomclub@gmail.com` / `BloomAdmin2026!`
- **Test subscriber**: `testsub@example.com` / `TestPass123!` (role=subscriber, no subscription yet)
- Subscribers auto-created on successful checkout, set their own password via the return page

---

## Data model — Phase C additions
- `email_outbox` — `{id, to_email, template, data, status, attempts, created_at, sent_at, error}`
- `users` — added optional fields: `phone, delivery_address, delivery_suburb, delivery_city, delivery_postcode, marketing_opt_in, roles[]`
- `subscriptions` — added optional `cancelled_at, refund_review_required` on cancel
- `payment_transactions.type` now includes `"balance"` (in addition to full/deposit)

## Testing
- iteration_5.json — Phase B 24/24 pass
- iteration_6.json — Phase C 18/18 backend pass, 8/8 frontend flows pass; minor user_public regression fixed in this iteration
- `/app/backend/tests/test_subscriptions.py`, `/app/backend/tests/test_subscriber_portal.py`

## Environment
- `STRIPE_API_KEY=sk_test_emergent` (works with real Stripe test cards). User will swap to live key at launch.
- `EMAIL_PROVIDER` not configured. Add `SENDGRID_API_KEY` when provided.

## Code-quality housekeeping (21 Jun 2026)
- 🔴 Security: hardcoded admin credentials in 6 test files moved to env vars (`TEST_ADMIN_EMAIL`, `TEST_ADMIN_PASSWORD`, `TEST_CLUB_ADMIN_EMAIL`, `TEST_CLUB_ADMIN_PASSWORD`). Helpers in `/app/backend/tests/_helpers.py`. Dev defaults kept for local convenience.

## Bloom Club Icon Library imported (21 Jun 2026)
- 33 stained-glass icons imported into Media Library from 5 Cropasaurus ZIPs
- Categorised: 5 subscriber_rewards (tier + payment badges), 3 status_lifecycle (delivery), 5 portal_badges (recognition), 11 portal_navigation (subscriber/account), 9 utility_core (library)
- WebP conversion + 192px resize = 5.67MB -> 0.44MB total payload (7x reduction)
- Wired into `/subscribe` wizard (Size + Payment steps), CheckoutReturn welcome, SubscriberPage sidebar + dashboard hero + sticker grid + deliveries table + welcome toast
- StatusIcon component falls back to Lucide icons cleanly if registry hasn't loaded yet

## Phase H+ Public Single Grower Page (23 Jun 2026) ✅ NEW
- New route `/growers/:slug` with `PublicGrowerPage.jsx` (270 lines, single-purpose component)
- Resolves slug as either `grower_profiles.id` OR `grower_profiles.grower_id` (backend already supported both)
- Renders: hero photo (4/5), farm name, display name, location, tagline (in quotes), full story, varieties pills, gallery grid, NZ stained-glass map with region highlighted, Instagram handle, website link, and a CTA card linking to /subscribe and back to /growers
- Graceful states: loading, ready, not_found (with friendly empty state and back link)
- `GrowersPage` now fetches `/api/public/growers/published` in parallel and turns published growers' cards into clickable `<Link>` elements with a 'View profile →' affordance (group-hover expand)
- iteration_10.json: backend 17/17 PASS, frontend 100% PASS (17 data-testids verified, listing→detail click-through verified, /growers/non-existent-id renders not_found state)
- Minor test-isolation fix in `test_phase_h.py::test_get_creates_default_profile` (now pre-unpublishes fixture before asserting default state)

## Phase H+ Photo Upload + Preview view (23 Jun 2026) ✅
- **Drag-and-drop photo upload** in the Grower Profile Editor for Hero + Gallery
  - Server-side PIL pipeline: max 1920px long edge + WebP quality 82 + 12 MB upload cap
  - Returns optimised data URL, slots directly into `hero_photo_url` / `gallery_urls[]`
  - Original URL paste still works as a fallback
- **Preview-as-published view** toggle inside the editor (Edit / Preview tabs in the header)
  - Renders the full public grower card: hero photo, farm name, tagline (in quotes), story, variety pills, gallery grid, instagram/website, plus a compact NZ map with their region highlighted
- New backend `POST /api/admin/grower-photos/upload` and `GET /api/public/growers/{slug}` endpoints (slug matches profile.id OR grower_id, returns 404 for unpublished)
- 17/17 new backend tests pass (test_phase_h_iter9.py), iteration_9.json full report

## Phase H Admin Build-out (22 Jun 2026) ✅
### Admin Grower Profile Editor
- Side-drawer profile editor for any active grower with full edit-in-place fields:
  display name, farm name, tagline, story, region (16 NZ regions dropdown), town/city,
  varieties (tag input), hero photo URL, gallery URLs, instagram, website, 3 visibility toggles
- "Build profile" button on the active grower drawer; first GET seeds from application data
- Publish / Unpublish toggles `show_on_public_site` + `show_in_territory_map` + sets `published_at`
- Public `/api/public/growers/published` returns ONLY published growers, with public-safe fields only
- New `db.grower_profiles` collection (separate from applications, supports drafts)

### NZ Territory Map (4 surfaces)
- Reusable `<NZTerritoryMap>` component using the uploaded stained-glass map asset at `/maps/nz-territory.webp` (1064KB -> 112KB)
- 16 NZ region centroids with clickable pins; pin colour reflects grower count
- Wired into: public `/territories`, admin `/admin` overview, `/grower` dashboard (own region), `/subscriber` grower panel (assigned region)

### Admin Test Mode
- New `/admin` Test Mode tab with 3 cards: Test Application, Test Grower Portal, Test Subscriber Portal
- POST `/api/admin/test-mode/impersonate` returns a Bearer token + redirect URL for a persistent fixture user
- Each click opens a NEW TAB at `/test-login?token=...&redirect=...` so the admin's own session is preserved
- localStorage `impersonation_token` flows via axios interceptor in api.js (Bearer auth coexists with cookie auth)
- Fixture users: testsub@example.com, testgrower@heritagebloomclub.test, testapplicant@heritagebloomclub.test

### 11 grower portal stickers imported into Media Library
- Stem Forecast, Allocation, My Subscribers, Grower Network, Harvest Reports, Availability,
  Growers Guide, Messages, Farm Profile, Growth Tracker, Delivery Schedule
- All 11 now light up the /grower portal sidebar automatically (no code change required)

## Phase D Grower Portal + Tenure System (21 Jun 2026) ✅
- New auth-gated route, only active growers (application.status='active') land here
- 14-section sidebar (Lucide fallbacks, ready for grower-specific stickers when uploaded):
  Dashboard, My Subscribers, Stem Forecast, Allocation, Harvest Reports, Availability,
  Growers Guide, Messages, Farm Profile, Growth Tracker, Delivery Schedule,
  Earnings & Payouts, Grower Network, Settings
- 3 live panels (Dashboard, Farm Profile, Settings); 11 Coming-Soon panels with section-specific tagline copy
- Active-grower banner on `/portal` nudges them to `/grower`
- Login flow now sends active growers straight to `/grower` (subscribers -> /subscriber, admins -> /admin)
- Multi-role support: a user with roles=['grower','subscriber'] can access both portals
- Backend `/api/me/grower/dashboard` returns 404 (no application) vs 403 (not a grower) for cleaner UX

### Subscriber Tenure / Recognition Badges
- New `_compute_subscriber_tenure()` counts UNIQUE seasons subscribed to (rewards continuity over volume)
- 5 tier levels using the imported stained-glass recognition badges:
  - **Founding Member** (0+ seasons): "Welcome to the club."
  - **Loyal Subscriber** (2+): "Two seasons strong."
  - **Seasonal Supporter** (4+): "Four bloom seasons and counting."
  - **Community Pillar** (6+): "Holding the club steady."
  - **Heritage Circle** (9+): "Heritage Bloom Club royalty."
- New `/api/me/tenure` endpoint + tenure object injected into `/me/dashboard` payload
- Subscriber dashboard renders tenure card with stained-glass badge + "X more seasons to next tier" nudge

### Test coverage
- 8/8 new backend tests in `/app/backend/tests/test_grower_portal.py` (incl. tier escalation insert/clean)
- iteration_7.json full report
- Overall: 109 pre-existing + 8 new = 117 passing (6 unrelated env failures: 2 expired Stripe + 4 gateway 502s)
- 🟡 Empty catch blocks (AuthContext.jsx, ChapterReader.jsx, ApplicationWizard.jsx) now log to console.warn with context.
- 🟡 Array index keys replaced with stable composites in dynamic lists (SubscriberPage, GrowersPage, ConsoleGrowers, KnowledgeCheck).
- 🟡 Nested ternaries replaced with status->colour lookup maps in SubscriberPage SubStatusPill and ConsoleSubscriptions StatusPill.
- 🟡 `computeScheduledDeliveries` now memoised in SubscriberPage to avoid recomputing the Date loop on every render.
- 🟢 Ruff F632 scan returned clean: all `is`/`is not` usages are legitimate None/True/False identity checks. (Reviewer's tool flagged stale matches.)

## Phase G refactor backlog (carry-over, not blocking)
- `subscriptions.py:attach_subscriptions()` is 700+ lines, 125 cyclomatic complexity. Split into modules/routers.
- `server.py:admin_list_growers`, `score_application`, `admin_zip_import`, `required_field_status`, `on_startup` need extraction.
- React: `ChapterBlocks.Block` (298 lines), `ApplicationWizard` (200), `AdminApplications.ApplicationDetail` (188) overdue for sub-component split.
- Hook deps (refresh, load, polling) on ~5 components: refactor to satisfy `react-hooks/exhaustive-deps` cleanly.
