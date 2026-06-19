# PRD — Bloom Club Prospectus Portal (Stage 2)

## Status — Content-Complete · 19 Jun 2026 ✅

The portal is now fully populated end-to-end. Every chapter, appendix and document is rendered with the visual block system.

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
A — Financial Examples & Revenue Scenarios
B — Frequently Asked Questions
C — Founding Grower Benefits Summary
D — Grower Readiness Checklist
E — Founding Grower Agreement Plain-English Summary

### 📂 8 Key Documents · All rendered
- Founding Grower Charter (with 6 values, mission)
- Grower Handbook (4-week roadmap + weekly rhythm)
- Brand Standards Guide
- Bloom Box Standards
- Quality Assurance Guide
- Customer Service Standards
- Delivery & Logistics Guide
- Grower Portal User Guide

### 💰 3 Financial Documents · All rendered
- Revenue Share Structure
- Bonus Programme
- Payment Schedule

### ⚖️ 10 Legal Documents · All rendered
- Founding Grower Agreement (the master Independent Contractor Agreement)
- Terms & Conditions
- Privacy Policy
- Data Collection Policy
- Confidentiality Agreement
- Intellectual Property Agreement
- Code Of Conduct
- Dispute Resolution Policy
- Termination Policy
- Health & Safety Acknowledgement

## Architecture (unchanged)
- FastAPI + MongoDB + JWT auth (httpOnly cookies)
- React 19 + Tailwind + Cormorant Garamond / Work Sans
- 15+ reusable visual block types
- Admin dashboard with per-grower drill-down

## Auth
- Admin: `admin@heritagedahlias.co.nz` / `BloomAdmin2026!`
- Saved in `/app/memory/test_credentials.md`

## Next Phase (P2 — when ready)
- Stage 3 module (registration, e-signature, onboarding pipeline)
- Real PDF storage for document downloads
- Email notifications (SendGrid/Resend) on acknowledgement
- Admin CSV export
- Push to GitHub for merge into main Heritage HQ repo
