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
- **DB collections**: `users`, `progress`
- **Brand aesthetic**: Heritage flower farm — cream `#FDFBF7`, ink green `#2D3720`, brand `#4A5D23`

## What's Been Implemented — Checkpoint at 19 Jun 2026 ✅

### 📖 Prospectus Chapters (15 of 15 complete)
1. Letter From The Founder
2. Executive Summary
3. The Problem Facing Flower Farmers
4. The Heritage Solution
5. The Bloom Club Model (with subscription tiers + financials)
6. Founding Grower Program & Benefits
7. The Growers Portal & Technology Platform
8. Operations & Payment Structure (Who Does What, Payment Flow, Independence Checklist, Infographic)
9. Marketing & Subscriber Growth (Channels, Benefits, Customer Acquisition Funnel)
10. Territory Management & National Network (with stylized NZ network map)
11. Brand Standards & Customer Experience (Presentation Standards, Experience Checklist, Why Subscribers Stay)
12. Quality Standards, Risk Management & Operational Excellence
13. Governance & Operating Framework (Who Owns What, Bloom Club Values)
14. Five-Year Vision (Year-by-year Roadmap, Future Opportunities, What Success Looks Like)
15. Becoming A Founding Grower (Application Journey 8-step flow)

### 📎 Appendices (5 of 5 complete)
- A — Financial Examples & Revenue Scenarios (S/M/L × 5 subscriber tiers × Year 1/2 tables)
- B — Frequently Asked Questions (8 Q&As)
- C — Founding Grower Benefits Summary (14-row table + bonus tiers + why join)
- D — Grower Readiness Checklist (9-item self-qualification)
- E — Founding Grower Agreement Plain-English Summary

### 📂 Key Documents (2 of 9 complete)
- ✅ Founding Grower Charter (full visual block treatment with 6 values)
- ✅ Grower Handbook (4-week roadmap, weekly rhythm, packing flow, quality self-check)
- ⏳ Brand Standards Guide, Bloom Box Standards, Quality Assurance Guide, Customer Service Standards, Delivery & Logistics Guide, Grower Portal User Guide, FAQs

### 💰 Financial Documents (0 of 6) — still placeholder
### ⚖️ Legal Documents (0 of 10) — still placeholder (Stage 3 territory)

### 🎨 Visual Block System (built from scratch this session)
Reusable block types available for any chapter, appendix or document:
`text` · `heading` · `tagline` · `callout` · `two_column` · `columns` (N-col) · `flow` · `funnel` · `checklist` (with custom headers) · `table` (multi-column) · `infographic` (icon row) · `nz_map` · `values` (leaf-iconed) · `roadmap` (year cards)

### 🛠 Backend Endpoints
- Auth: `/api/auth/register`, `/login`, `/logout`, `/me`
- Content: `/api/prospectus/chapters`, `/api/documents`, `/api/appendices`, `/api/knowledge-check`
- Progress: `/api/me/progress`, `/api/progress/chapter`, `/api/progress/document`
- Submission: `/api/knowledge-check/submit`, `/api/acknowledgement/submit`
- Admin: `/api/admin/growers`, `/api/admin/growers/{id}`

### 🔐 Auth & Admin
- Admin seeded: `admin@heritagedahlias.co.nz` / `BloomAdmin2026!`
- Test report iteration_1: 26/26 backend tests pass, all frontend flows pass

## Prioritized Backlog

### P1 — Remaining content
- 7 Key Documents (Brand Standards, Bloom Box Standards, QA Guide, Customer Service, Delivery & Logistics, Portal Guide, FAQs)
- 6 Financial Documents
- 10 Legal Documents (for Stage 2 read-only; signed in Stage 3)

### P2 — Platform features (post-content)
- Real PDF generation/storage for document downloads
- Email notifications on acknowledgement (SendGrid/Resend)
- Admin: bulk CSV export of grower progress
- Replace `@app.on_event` with FastAPI lifespan handlers

### P3 — Stage 3 module (future)
- Grower registration (full profile)
- E-signature canvas for legal documents
- Onboarding centre + grower status pipeline
- Grower Dashboard

## How To Merge Into Heritage HQ Later
- Routes: `/login`, `/register`, `/portal`, `/admin` — namespace-safe
- All API endpoints prefixed `/api`
- Push to GitHub via "Save to GitHub" button → merge into main Heritage HQ repo
