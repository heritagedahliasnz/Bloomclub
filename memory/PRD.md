# PRD — Bloom Club Prospectus Portal

## Status — Stage 3 Application System Complete · 19 Jun 2026 ✅

The portal now spans **Stage 2 (Prospectus)** end-to-end **and Stage 3 (Founding Grower Application)**.
Prospective growers can read the prospectus, pass the knowledge check, sign the acknowledgement,
then complete and submit a multi-step Founding Grower application that is reviewed by admins.

---

## Stage 2 — Prospectus Portal (Content-Complete · earlier)

### 📖 15 Prospectus Chapters · All rendered
1. Letter From The Founder
2. Executive Summary
3. The Problem Facing Flower Farmers
4. The Heritage Solution
5. The Bloom Club Model
6. Founding Grower Program & Benefits
7. The Growers Portal & Technology Platform
8. Operations & Payment Structure
9. Marketing & Subscriber Growth
10. Territory Management & National Network (with stylized NZ map)
11. Brand Standards & Customer Experience
12. Quality Standards, Risk Management & Operational Excellence
13. Governance & Operating Framework
14. Five-Year Vision (roadmap)
15. Becoming A Founding Grower

### 📎 5 Appendices · All rendered
A — Financial Examples · B — FAQs · C — Founding Grower Benefits · D — Readiness Checklist · E — Plain-English Agreement Summary

### 📂 8 Key Documents
Founding Grower Charter, Grower Handbook, Brand Standards, Bloom Box Standards, QA Guide,
Customer Service Standards, Delivery & Logistics, Grower Portal User Guide.

### 💰 3 Financial · ⚖️ 10 Legal
All rendered as read-only documents inside the portal.

---

## Stage 3 — Founding Grower Application (NEW · 19 Jun 2026)

### Applicant flow
- Unlocked automatically after Knowledge Check (100%) + Acknowledgement.
- 7-step wizard at `/application`:
  1. About You · 2. Land & Experience · 3. Logistics · 4. Bloom Club Plan ·
  5. References · 6. Your Story · 7. Photos · plus a Review & Submit step.
- Save Draft at any time. Resubmittable when status is `more_info_requested`.
- Client-side photo compression to ~1400px JPEG, stored as base64 data URLs.
- Transparent eligibility scoring (Experience · Logistics · Capacity · Fit · References+Photos = /100).

### Admin flow
- New "Stage Three Pipeline · Applications" section in `/admin`.
- Status filter, count tiles, sortable table, full detail drawer with score breakdown.
- 4 decision actions: Mark Under Review · Request More Info · Approve · Reject.
- Reviewer notes are stored on the application and shown to the applicant.

### Backend (added to `/app/backend/server.py`)
- New collection `applications` (unique per user).
- Endpoints:
  - `GET /api/me/application`
  - `PUT /api/me/application` (save draft)
  - `POST /api/me/application/submit`
  - `GET /api/admin/applications[?status=...]`
  - `GET /api/admin/applications/{id}`
  - `POST /api/admin/applications/{id}/decision`
- Helpers: `score_application()`, `required_field_status()`.

### Frontend (added)
- `/app/frontend/src/pages/ApplicationPage.jsx`
- `/app/frontend/src/components/ApplicationWizard.jsx`
- `/app/frontend/src/components/ApplicationStatus.jsx`
- `/app/frontend/src/components/AdminApplications.jsx`
- Routing in `App.js` and `PortalHeader.jsx` updated for Stage 3 nav.
- Acknowledgement.jsx now routes to `/application`.

---

## Architecture
- FastAPI + MongoDB + JWT auth (httpOnly cookies)
- React 19 + Tailwind + Cormorant Garamond / Work Sans
- 15+ reusable visual block types
- Admin dashboard with per-grower drill-down + applications pipeline

## Auth
- Admin: `admin@heritagedahlias.co.nz` / `BloomAdmin2026!`
- Saved in `/app/memory/test_credentials.md`

## Testing
- `/app/test_reports/iteration_1.json` — Stage 2 (26/26 pytest passing)
- `/app/test_reports/iteration_2.json` — Stage 3 (19/19 pytest + full Playwright walkthrough, no functional bugs)

## Next Phase (Backlog · in priority order)
- **P1 — Digital signing of legal documents** (Founding Grower Agreement + 9 others) post-approval.
- **P1 — Founding Growers map + testimonials** widget on prospectus.
- **P2 — Onboarding Centre** post-approval (4-week roadmap, training videos, payment setup).
- **P2 — Email notifications** (Resend/SendGrid) on submit, decision, more-info-requested.
- **P2 — PDF generation/download** for the 21 documents.
- **P2 — Refactor `server.py` into `/routers/*.py`** and split `seed_data.py` into JSON files.
- **P2 — Pagination + CSV export** on admin applications table.
- **P3 — Photo size caps and S3 storage** instead of inline base64 for large photo sets.
