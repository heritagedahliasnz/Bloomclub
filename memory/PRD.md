# PRD — Heritage Bloom Club

## Status — Deploy-Ready · 20 Jun 2026 ✅

Two-sided platform with full admin console + Phase 1 Media Library.

---

## What's live

### Public Bloom Club site (`/`)
HomePage, How It Works, Meet the Growers, Territory Map, Become a Grower, About, Waitlist.
Lavender / plum `club-theme` palette; brand stained-glass assets centralised in `lib/brandAssets.js`.
Tiny `· Admin ·` link in the footer.

### Grower Portal
- **Stage 2 — Prospectus** (`/portal`): 15 chapters · 5 appendices · 21 documents · revenue calc · knowledge check · acknowledgement
- **Stage 3 — Application** (`/application`): 7-step wizard with debounced auto-save, completeness badge, photo upload, 7-document e-signature pack (`approved → active`), downloadable Acceptance Letter PDF

### The Club Console (`/admin`)
Sidebar navigation with 6 sections:
1. **Overview** — KPIs, pipeline bar, funnel
2. **Growers** — Full lifecycle management with stage tiles, search across application content fields, **Invite a Grower**, **Reset Password**, **Unlock Stage 3** admin shortcut, **Delete grower** (cascades application/progress)
3. **Applications** — Pipeline + decisions + **Delete application**
4. **Subscribers** — Waitlist with status workflow, CSV export, delete
5. **Territory** — Region cards with supply/demand flags
6. **Media Library** (NEW) — Phase 1 asset management

### Media Library — Phase 1
- Backend collection `media_assets` with fields: name, category, subcategory, status_key, tags, description, data_url, file_name, mime, size, version, archived
- 19 categories matching the Icon Category Guide (Status & Lifecycle, Payments & Billing, Capacity & Availability, Communications, Portal Badges, Portal Navigation, Grower Operations, Console / System, Subscriber Rewards & Milestones, Community & Events, Utility / Core Interface + Website Graphics, Banners & Hero, Territory Maps, Certificates, Promotional, Training, Seasonal Campaign, Other)
- Endpoints: `POST/GET/PATCH/DELETE /api/admin/media`, `POST /api/admin/media/{id}/replace`, `GET /api/admin/media/categories`, public `GET /api/status-icons`
- Console UI: category sidebar with live counts, search across all metadata, transparent-checker preview grid, upload modal, edit drawer with replace + archive + delete + version increment, archived view toggle
- 5MB per file, PNG transparency preserved, base64 storage (MongoDB), responsive grid

### Auth
- **Club admin**: `heritagebloomclub@gmail.com` / `BloomAdmin2026!`
- **Legacy admin**: `admin@heritagedahlias.co.nz` / `BloomAdmin2026!`
- `/login` and `/register` now always accessible (with "you're signed in" notice if already authenticated) so admins can sign out and create test grower accounts

---

## Asset System Roadmap (per spec)

### Phase 1 (DONE)
- Media Library single-file upload, search, browse, categorise, tag, archive, replace, delete

### Phase 2 (NEXT)
- `<StatusIcon name="grower.active"/>` component reading from `/api/status-icons` registry, used everywhere status is shown (Console, Public site, Grower Portal, Subscriber Portal)
- Sticker Grid component for the Grower Portal navigation (the 11 stained-glass tabs)
- ZIP pack ingestion (server unpacks PNG zip, auto-categorises by filename pattern)

### Phase 3 (later)
- Subscriber Portal sticker navigation
- Certificate generator (Founding Grower certificate)
- Seasonal campaign templating

---

## Backend endpoints (all prefixed with /api)
### Admin / Club Console
- `GET /admin/overview` · `GET /admin/growers?q=&status=` · `GET /admin/growers/{id}`
- `POST /admin/growers` (invite) · `POST /admin/growers/{id}/reset-password` · `POST /admin/growers/{id}/unlock-stage3` · `DELETE /admin/growers/{id}`
- `GET /admin/applications[?status=]` · `GET /admin/applications/{id}` · `POST /admin/applications/{id}/decision` · `DELETE /admin/applications/{id}`
- `GET /admin/waitlist` · `GET /admin/waitlist/export.csv` · `POST /admin/waitlist/{id}/status` · `DELETE /admin/waitlist/{id}`
- `GET/POST/PATCH/DELETE /admin/media` · `POST /admin/media/{id}/replace` · `GET /admin/media/categories`

### Grower / Public
- Standard auth + content + waitlist + public growers/territories + status-icons registry

## Testing
See `/app/test_reports/iteration_*.json` (1-4 passing). New Media Library endpoints smoke-tested via curl (upload, list, categories, status-icons registry all confirmed).
