# PRD — Heritage Bloom Club

## Status — Deploy-Ready · 19 Jun 2026 ✅

The app is now a complete two-sided platform with a fully featured admin console.

---

## What's live

### Public Bloom Club site (`/`)
Pages: `/`, `/how-it-works`, `/growers`, `/territories`, `/become-a-grower`, `/about`, `/waitlist`.
Themed with lavender/plum `club-theme`; brand stained-glass assets centralised in `lib/brandAssets.js`.

### Grower Portal
- **Stage 2 — Prospectus** (`/portal`): 15 chapters · 5 appendices · 21 documents · revenue calc · knowledge check · acknowledgement
- **Stage 3 — Founding Grower Application** (`/application`): 7-step wizard, draft auto-save with completeness badge ("X/12 required fields complete"), live "Saving…/Saved ✓" auto-save indicator, photo upload with client-side compression, 7-document e-signature pack post-approval (auto-transitions `approved → active`), downloadable Acceptance Letter PDF

### The Club Console (`/admin`)
Sidebar navigation with 5 sections:
1. **Overview** — KPI cards, pipeline bar, subscriber funnel, network health, recent applications & waitlist
2. **Growers** — Full lifecycle management: 6 stage filters (Registered → Reading → Ready → Applicant → Approved → Active), search, table, detail drawer with progress/application/signatures, **"Invite a Grower" modal** with temp-password issue/copy, **"Reset password"** action in drawer
3. **Applications** — Submission pipeline + admin decisions (under review · more info · approve · reject)
4. **Subscribers** — Waitlist with status workflow (New → Invited → Subscribed → Declined), search, CSV export, delete
5. **Territory** — Region cards with supply/demand flags (Live / Demand / Quiet)

---

## Architecture
- FastAPI + MongoDB + JWT auth (httpOnly cookies)
- React 19 + Tailwind + Cormorant Garamond / Work Sans
- 15+ reusable visual block types for the prospectus
- Two scoped themes: default earthy/parchment (portal) + `.club-theme` lavender/plum (public site & console)

## Auth & credentials
See `/app/memory/test_credentials.md` for admin + test growers + knowledge check answers.

## Testing
- `/app/test_reports/iteration_1.json` — Stage 2 (26/26)
- `/app/test_reports/iteration_2.json` — Stage 3 application wizard (19/19)
- `/app/test_reports/iteration_3.json` — Stage 3 signing + Acceptance Letter
- `/app/test_reports/iteration_4.json` — The Club Console (13/13 backend, all 5 sections frontend)
- Invite & reset endpoints smoke-tested via curl

---

## Next Phase (Backlog)
- **P0 — Grower Dashboard (Stage 4)** — 11-tab dashboard for active growers using the stained-glass icons (Farm Profile · Growth Tracker · Delivery Schedule · Messages · Grower Documents · Availability · Harvest Reports · Grower Network · My Subscribers · Allocations · Stem Forecaster)
- **P0 — Force password change on first login** for invited growers (`must_change_password` flag set; UI prompt to be added)
- **P1 — Email notifications** (Resend): invite welcome email, application status change, signing complete, waitlist confirm
- **P1 — Subscriber accounts + Stripe checkout** (real subscriptions, not just waitlist)
- **P1 — Animated NZ SVG map** on `/territories` with region pins linking to growers
- **P2 — PDF download** for the 21 prospectus documents
- **P2 — Refactor** `server.py` into `/routers/*.py`, modularise `seed_data.py`
- **P2 — S3 photo storage** once application photo volume warrants
