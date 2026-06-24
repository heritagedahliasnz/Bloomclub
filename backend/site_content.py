"""Phase N - Site Content CMS.

A flat key/value store backing all editable copy on the public site. Each
record has:
  key      - dotted identifier, e.g. 'home.hero.headline'
  value    - the current string
  default  - the original copy (used by the reset button)
  page     - grouping label (home, about, grower, growers, territories, footer)
  label    - human-friendly label shown to admins
  kind     - 'text' | 'textarea' (presentation hint for the editor)

The frontend fetches GET /api/public/site-content (returns {key: value}) once
on app load and exposes a t(key, fallback) helper so JSX stays a one-liner.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SEED: list[dict] = [
    # ----- Home -----
    {"key": "home.hero.eyebrow", "label": "Eyebrow (small text above hero)", "page": "home", "kind": "text",
     "default": "Heritage Bloom Club"},
    {"key": "home.hero.headline", "label": "Hero headline", "page": "home", "kind": "textarea",
     "default": "A small, considered subscription for people who love seasonal flowers, dahlias and the slow craft of growing."},
    {"key": "home.hero.cta_primary", "label": "Primary CTA button text", "page": "home", "kind": "text",
     "default": "Join the Waitlist"},
    {"key": "home.hero.cta_secondary", "label": "Secondary CTA button text", "page": "home", "kind": "text",
     "default": "Become a Grower"},
    {"key": "home.section.growers.heading", "label": "Growers section heading", "page": "home", "kind": "text",
     "default": "Meet our growers."},
    {"key": "home.section.growers.sub", "label": "Growers section subtext", "page": "home", "kind": "textarea",
     "default": "A small network of independent flower farms across Aotearoa, each shaping the Bloom Club from their own corner of the country."},
    {"key": "home.section.waitlist.heading", "label": "Waitlist section heading", "page": "home", "kind": "text",
     "default": "Join the waitlist."},
    {"key": "home.section.waitlist.sub", "label": "Waitlist section subtext", "page": "home", "kind": "textarea",
     "default": "We open new memberships region by region. Tell us your postcode and we'll be in touch the moment your area is ready."},

    # ----- About -----
    {"key": "about.headline", "label": "About headline", "page": "about", "kind": "text",
     "default": "An heirloom flower society."},
    {"key": "about.body", "label": "About body (long form)", "page": "about", "kind": "textarea",
     "default": "Heritage Bloom Club is a slow, considered flower subscription. We work with a small network of independent growers across Aotearoa to bring you seasonal, locally-grown blooms."},

    # ----- Become a Grower -----
    {"key": "grower.eyebrow", "label": "Become-a-Grower eyebrow", "page": "grower", "kind": "text",
     "default": "Chapter I · Become a Grower"},
    {"key": "grower.headline", "label": "Become-a-Grower headline", "page": "grower", "kind": "text",
     "default": "Grow with us."},
    {"key": "grower.sub", "label": "Become-a-Grower subtext", "page": "grower", "kind": "textarea",
     "default": "We're carefully accepting Founding Growers one region at a time. If you grow with care, we'd love to talk."},
    {"key": "grower.cta", "label": "Become-a-Grower CTA button", "page": "grower", "kind": "text",
     "default": "Begin your application"},

    # ----- Growers index -----
    {"key": "growers.eyebrow", "label": "Growers index eyebrow", "page": "growers", "kind": "text",
     "default": "Chapter II · The Network"},
    {"key": "growers.headline", "label": "Growers index headline", "page": "growers", "kind": "text",
     "default": "Meet our growers."},
    {"key": "growers.sub", "label": "Growers index subtext", "page": "growers", "kind": "textarea",
     "default": "A small, independent network of flower farms across Aotearoa. Each one shaping the Bloom Club from their own corner of the country."},

    # ----- Territories index -----
    {"key": "territories.eyebrow", "label": "Territory eyebrow", "page": "territories", "kind": "text",
     "default": "Chapter III · Aotearoa"},
    {"key": "territories.headline", "label": "Territory headline", "page": "territories", "kind": "text",
     "default": "Our corners of the country."},
    {"key": "territories.sub", "label": "Territory subtext", "page": "territories", "kind": "textarea",
     "default": "The Bloom Club grows region by region. Each territory has its own grower, its own season, and its own rhythm."},

    # ----- Footer -----
    {"key": "footer.tagline", "label": "Footer tagline", "page": "footer", "kind": "text",
     "default": "Heritage Bloom Club · Aotearoa New Zealand"},
    {"key": "footer.copyright", "label": "Footer copyright line", "page": "footer", "kind": "text",
     "default": "© Heritage Bloom Club. All rights reserved."},
    {"key": "footer.contact_email", "label": "Footer contact email", "page": "footer", "kind": "text",
     "default": "heritagebloomclub@gmail.com"},
]


class SiteContentUpdate(BaseModel):
    value: str = Field(max_length=8000)


def attach_site_content(api, db, require_admin):

    async def _seed_if_needed():
        existing = await db.site_content.count_documents({})
        if existing > 0:
            return
        now = _utcnow_iso()
        docs = []
        for s in SEED:
            docs.append({
                "id": str(uuid.uuid4()),
                "key": s["key"],
                "value": s["default"],
                "default": s["default"],
                "page": s["page"],
                "label": s["label"],
                "kind": s["kind"],
                "updated_at": now,
                "updated_by": None,
            })
        await db.site_content.insert_many(docs)

    async def _backfill_new_keys():
        """Insert seed keys that aren't yet in the DB (idempotent forward-additions)."""
        existing = {d["key"] async for d in db.site_content.find({}, {"key": 1, "_id": 0})}
        missing = [s for s in SEED if s["key"] not in existing]
        if not missing:
            return
        now = _utcnow_iso()
        await db.site_content.insert_many([
            {
                "id": str(uuid.uuid4()),
                "key": s["key"],
                "value": s["default"],
                "default": s["default"],
                "page": s["page"],
                "label": s["label"],
                "kind": s["kind"],
                "updated_at": now,
                "updated_by": None,
            }
            for s in missing
        ])

    @api.get("/public/site-content")
    async def public_site_content():
        """Public flat map of {key: value} consumed by the React client."""
        await _seed_if_needed()
        cur = db.site_content.find({}, {"_id": 0, "key": 1, "value": 1})
        rows = await cur.to_list(length=2000)
        return {"content": {r["key"]: r["value"] for r in rows}}

    @api.get("/admin/site-content")
    async def admin_list_site_content(admin: dict = Depends(require_admin)):
        await _seed_if_needed()
        await _backfill_new_keys()
        cur = db.site_content.find({}, {"_id": 0}).sort([("page", 1), ("key", 1)])
        rows = await cur.to_list(length=2000)
        # Group by page for the editor UI
        by_page: dict[str, list[dict]] = {}
        for r in rows:
            by_page.setdefault(r["page"], []).append(r)
        return {"by_page": by_page, "total": len(rows)}

    @api.patch("/admin/site-content/{key}")
    async def admin_update_site_content(
        key: str,
        payload: SiteContentUpdate,
        admin: dict = Depends(require_admin),
    ):
        existing = await db.site_content.find_one({"key": key})
        if not existing:
            raise HTTPException(status_code=404, detail=f"Unknown site-content key: {key}")
        await db.site_content.update_one(
            {"key": key},
            {"$set": {
                "value": payload.value,
                "updated_at": _utcnow_iso(),
                "updated_by": admin["id"],
            }},
        )
        fresh = await db.site_content.find_one({"key": key}, {"_id": 0})
        return {"entry": fresh}

    @api.post("/admin/site-content/{key}/reset")
    async def admin_reset_site_content(key: str, admin: dict = Depends(require_admin)):
        existing = await db.site_content.find_one({"key": key})
        if not existing:
            raise HTTPException(status_code=404, detail=f"Unknown site-content key: {key}")
        await db.site_content.update_one(
            {"key": key},
            {"$set": {
                "value": existing["default"],
                "updated_at": _utcnow_iso(),
                "updated_by": admin["id"],
            }},
        )
        fresh = await db.site_content.find_one({"key": key}, {"_id": 0})
        return {"entry": fresh}

    return api
