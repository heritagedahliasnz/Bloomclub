# PRD — Heritage Bloom Club

## Status — Public Site + Grower Portal · 20 Jun 2026 ✅

The app is now a **two-sided platform**:
1. **Public Bloom Club site** at `/` — marketing, waitlist, growers directory, territory map, manifesto.
2. **Grower Portal** at `/portal` → `/application` → `/admin` — Stage 2 prospectus, Stage 3 application with digital signing, admin pipeline.

---

## Public Bloom Club Site (NEW · 20 Jun 2026)

### Routes
- `/` — HomePage with hero, 3-pillar "why", manifesto, growers preview, waitlist form, dark Grower CTA section, closing scene
- `/how-it-works` — 5-step subscriber journey
- `/growers` — Auto-populated directory of approved + active Founding Growers (region filter, photos, vision quote)
- `/territories` — Aggregated region map with growers and waitlist counts per region
- `/become-a-grower` — Marketing page for prospective growers + 6-step journey, links to `/register`
- `/about` — Manifesto + brand mark
- `/waitlist` — Standalone waitlist form

### Backend additions
- New `waitlist` collection. Endpoints:
  - `POST /api/waitlist` (public — idempotent on email)
  - `GET /api/admin/waitlist` + `GET /api/admin/waitlist/export.csv`
- New public endpoints:
  - `GET /api/public/growers` (approved + active applications only)
  - `GET /api/public/territories` (region aggregation + waitlist counts)

### Frontend additions
- `/app/frontend/src/components/PublicHeader.jsx` (nav: The Club · How It Works · Meet the Growers · Territory Map · Become a Grower · About + Waitlist CTA + Grower Sign In)
- `/app/frontend/src/components/PublicFooter.jsx`
- `/app/frontend/src/components/WaitlistForm.jsx`
- `/app/frontend/src/components/AdminWaitlist.jsx` (admin table + CSV export)
- Pages: HomePage, GrowersPage, TerritoriesPage, HowItWorksPage, BecomeAGrowerPage, AboutPage, WaitlistPage

### Brand assets wired (in `/app/frontend/src/lib/brandAssets.js`)
- Master Bloom Club marks: `logo_circle`, `logo_tile`, `logo_card`
- Brand flowers (stained-glass): `peony`, `dahlia_purple`, `echinacea`, `zinnia`
- 11 grower tab icons reserved for upcoming Grower Dashboard:
  farm_profile, growth_tracker, delivery_schedule, messages, grower_documents, availability, harvest_reports, grower_network, my_subscribers, allocations, stem_forecaster

---

## Grower Portal (Stage 2 + Stage 3 · already complete)

- Stage 2: 15 chapters · 5 appendices · 21 documents · revenue calc · knowledge check · acknowledgement
- Stage 3: 7-step application wizard · admin review · 7-document e-signature pack · `approved → active` auto-transition · Acceptance Letter PDF

Architecture, auth (JWT + httpOnly cookies), and admin pipeline unchanged.

## Auth
- Admin: `admin@heritagedahlias.co.nz` / `BloomAdmin2026!`
- Approved/active test grower: `stage3test_1781840436@example.com` / `Tester123!`
- See `/app/memory/test_credentials.md`

## Testing
- `/app/test_reports/iteration_1.json` — Stage 2 (26/26)
- `/app/test_reports/iteration_2.json` — Stage 3 application (19/19)
- `/app/test_reports/iteration_3.json` — Stage 3 signing + Acceptance Letter
- Public site smoke-tested via curl + screenshots; testing agent run pending after user preview

## Next Phase (Backlog)
- **P0 — Grower Dashboard (Stage 4)**: 11-tab dashboard for active growers using the stained-glass icons (Farm Profile, Growth Tracker, Delivery Schedule, Messages, Grower Documents, Availability, Harvest Reports, Grower Network, My Subscribers, Allocations, Stem Forecaster)
- **P1 — Subscriber Accounts**: full subscriber sign-up flow, box management, Stripe checkout
- **P1 — Founding Growers Map** with NZ SVG, region pins, hover/click to show grower(s)
- **P1 — Email notifications** (Resend) on waitlist confirm + application status change + signature complete
- **P2 — PDF generation/download** for the 21 prospectus documents
- **P2 — Refactor:** split `server.py` into `/routers/*.py`, modularise `seed_data.py`
- **P2 — Photo S3 storage** instead of base64 once volume warrants
