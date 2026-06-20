# ROADMAP — The Bloom Club Platform

Sequenced phases to deliver `/app/memory/MASTER_SPEC.md`. Each phase ships standalone value.
Marked `[DONE]` items are already live in the current build.

---

## ✅ DONE
- Public Bloom Club site shell (Home, About, How It Works, Meet Growers, Territory page, Become a Grower, Waitlist)
- Auth + Grower Portal Stage 2 (Prospectus: 15 chapters, 5 appendices, 21 docs, knowledge check, acknowledgement)
- Grower Portal Stage 3 (7-step application wizard with auto-save, photo upload, eligibility scoring, signature pack with audit trail, Acceptance Letter PDF)
- **The Club Console** (Overview, Growers, Applications, Subscribers, Territory, Media Library Phase 1)
- Admin "Invite a Grower" + "Reset password" + "Unlock Stage 3" + "Delete grower/application"
- Media Library Phase 1 (upload, browse, search, categorise, tag, archive, replace, public `/api/status-icons` registry)
- 17 brand assets centralised in `lib/brandAssets.js`

---

## PHASE A — Asset System Phase 2 (1-2 turns)
Foundation for everything visual the user has already supplied.
- `<StatusIcon name="grower.active" />` component reading from `/api/status-icons`
- Wire status icons into Console (Applications pipeline, Growers stage tiles, Subscribers status, Delivery status)
- Wire status icons into Public Site (grower cards, territory cards)
- ZIP pack ingestion endpoint: drop a `.zip` of named PNGs, server unpacks each, auto-creates `media_assets` based on filename → status_key convention
- Sticker Grid component (`<StickerGrid category="portal_navigation" />`) used by Grower + Subscriber Portals

## PHASE B — Subscription Engine (3-4 turns)
Replace waitlist with real subscriptions.
- DB models: `subscription_plans` (size + frequency + length pricing matrix, admin-editable), `subscriptions` (subscriber_id, plan_id, start_date, end_date, status, delivery_schedule, payments[]), `seasons` (current season window)
- Public site: subscription wizard at `/subscribe` (size → cadence → length → start date → checkout)
- **Stripe integration** (via integration_playbook_expert_v2): pay-in-full + 25% deposit/balance plan
- Console: Subscriptions tab replacing/extending Subscribers, season manager, plan editor
- Subscriber accounts (`role: subscriber`) created automatically on first paid subscription

## PHASE C — Subscriber Portal Stage 1 (2-3 turns)
Premium membership experience.
- Sticker grid navigation (uploaded portal_navigation icons)
- Dashboard · My Subscription (view, pause, resume, cancel) · My Deliveries · My Grower · Billing & Payments · My Account
- Phase 2 additions later: Flower Preferences · Bulletin Board · Rewards · Gift Subscriptions

## PHASE D — Gift Subscriptions (1-2 turns)
- Standalone gift purchase flow on public site
- Recipient details + gift message + delivery scheduling
- Gift Certificate PDF (jsPDF, like Acceptance Letter)
- Console fulfilment task list

## PHASE E — Grower Portal Stage 4 — Sticker Dashboard (3-4 turns)
The grower's command centre. Uses the 11 stained-glass tab icons already in brandAssets.
- Sticker grid landing page
- Tabs: Dashboard · My Subscribers · Allocations · Delivery Schedule · Availability · Stem Forecaster · Harvest Reports · Payments · Messages · Documents · Grower Network · Farm Profile · Growth Tracker · Settings (14 tabs total per spec)
- Each tab implemented with at least skeleton + the data flow Phase B/F established

## PHASE F — Territory + Allocation Engines (3-4 turns)
- Interactive NZ SVG outline map (custom, not Google Maps) on public `/territories` and Console
- Grower territory editor: radius, collection points, capacity ceiling
- Allocation engine: subscriber joins → match by region + capacity + availability → assign grower → notify
- Waitlist → allocation upgrade path

## PHASE G — Delivery Engine (2-3 turns)
- Grower marks deliveries through Scheduled → Packed → Out → Delivered (or Collection Ready / Delivery Issue)
- Delivery photo upload
- Subscriber sees real-time status in their portal
- Delivery status icons everywhere

## PHASE H — Messaging System (2-3 turns)
- 3-way: Admin ↔ Grower, Admin ↔ Subscriber, Grower ↔ Subscriber
- Threads + attachments + announcements + notification badges
- Long-polling (no websockets needed at this scale)

## PHASE I — Document System Extension (1-2 turns)
- Lift current Stage 3 signature pack to a general document system with `viewed / read / signed / expired` tracking
- Admin can upload new docs (Information Memorandum, Handbook, etc.) into the library
- Per-grower document compliance dashboard

## PHASE J — Forecasting + Reporting (2-3 turns)
- Stem forecast form (Grower Portal) + aggregate to Console regional supply view
- Harvest report form
- Reports tab in Console: subscriber growth · revenue · territory performance · grower performance · delivery success · retention · CSV export

## PHASE K — Rewards & Recognition (1-2 turns)
- Auto-award badges based on triggers (first delivery, 12 weeks, referral, etc.)
- Badge display on subscriber + grower portals
- Recognition icons from Media Library

## PHASE L — Email System (1 turn)
Resend integration. Triggered welcome emails for grower invite, application status change, signature complete, subscription confirmed, delivery updates.

---

## Estimated total: ~25-30 build turns
Each phase produces a shippable, testable increment.
