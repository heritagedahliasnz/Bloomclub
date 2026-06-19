# PRD — Bloom Club Prospectus Portal (Stage 2)

## Original Problem Statement
Build the internal "Bloom Club Prospectus Portal" component of the Heritage Dahlias website
(https://heritagedahlias.co.nz/bloom-club/grower/apply) separately so it can later be merged
into the main Heritage HQ application. Stage 2 must become a guided **due-diligence +
education + commitment journey** rather than a simple document list, ensuring prospective
Founding Growers fully understand the opportunity, model, legal relationship, and financials
before progressing to Stage 3 (contract signing).

## Architecture
- **Backend**: FastAPI + Motor (MongoDB async) + PyJWT + bcrypt
- **Frontend**: React 19 + react-router-dom 7 + Tailwind 3 + Lucide icons + Cormorant Garamond / Work Sans
- **Auth**: JWT (HS256), 12hr access + 7day refresh, httpOnly+Secure+SameSite=none cookies
- **DB collections**: `users` (unique email), `progress` (unique user_id)
- **Brand aesthetic**: Heritage flower farm — cream `#FDFBF7`, ink green `#2D3720`, brand `#4A5D23`, accent terracotta `#C86B52`

## User Personas
- **Prospective Grower** — Reads prospectus, reviews documents, models revenue, passes knowledge check, signs acknowledgement.
- **Heritage Admin** — Reviews each grower's progress (chapters read, time spent, docs read, KC score, acknowledgement on file) before approving for Stage 3.

## Core Requirements (static)
1. Six-section guided journey: Prospectus → Key Docs → Financial (+ Calculator) → Legal (read-only) → Knowledge Check → Acknowledgement.
2. 16 prospectus chapters with full-screen reader, time tracking, completion status.
3. 25 documents across Key (9), Financial (6), Legal (10) categories.
4. Interactive Revenue Calculator: 10-100 subscribers, Year 1 (60/40) and Year 2+ (65/35), $45/box × 26 fortnights.
5. Knowledge Check: 5 questions, 100% required, locked until all 16 chapters complete.
6. Final Acknowledgement: 5 checkboxes + typed full legal name → unlocks Stage 3.
7. Admin dashboard with per-grower progress, stats, detail drawer.

## What's Been Implemented — 19 Jun 2026 ✅
- Full JWT auth (register/login/logout/me) with seeded admin (`admin@heritagedahlias.co.nz` / `BloomAdmin2026!`).
- All 6 sections wired end-to-end with persistent progress.
- 16 chapters + 25 documents seeded as placeholder content (replaceable via admin later).
- Revenue Calculator math verified: 25 subs × Year 1 = $17,550 grower revenue; 50 subs × Year 2+ = $38,025.
- Knowledge Check gating and 100% requirement enforced server-side.
- Acknowledgement enforces server-side validation (all checkboxes + KC passed + legal name).
- Admin Dashboard with stats, table, and per-grower detail drawer.
- Heritage editorial design: Cormorant Garamond serif, drop-caps, hairline dividers, botanical noise overlay.
- **Test report iteration_1**: 26/26 backend tests pass, all frontend flows pass.

## Prioritized Backlog

### P1 (next steps when user is ready)
- Replace placeholder chapter & document content with real Heritage copy (admin upload UI).
- Real PDF generation/storage for document downloads (currently a text blob client-side).
- Email notifications on acknowledgement (SendGrid/Resend) — informs admin a grower is Stage-3-ready.
- Tighten CORS once integrated into main Heritage HQ (explicit origins, move middleware before router).

### P2 (post-integration)
- Stage 3 module (registration, contract e-sign via canvas, status pipeline Ready → In Review → Approved → Onboarded).
- Admin: bulk export of grower progress CSV.
- Grower-side resume-where-you-left-off banner.
- Replace deprecated `@app.on_event` with FastAPI lifespan handlers.

### Future / Backlog
- Council voting tools (governance per Chapter 14).
- Multi-language (Te Reo Māori support).
- Mobile app shell for offline reading on the farm.

## How to merge into Heritage HQ later
- Routes live under `/login`, `/register`, `/portal`, `/admin` — namespace-safe.
- All API endpoints prefixed `/api`.
- Components are self-contained under `/app/frontend/src/components` and `/app/frontend/src/pages`.
- Recommended: push to GitHub via "Save to GitHub", then merge into the main Heritage HQ repo.
