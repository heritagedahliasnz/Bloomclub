"""Public Area Map - simple, one-pin-per-area system that drives the public
NZ map on the home page and territories page.

Separate from `territories.py` (which handles allocation/capacity for live
subscriptions). This module is intentionally lightweight: an admin can flip
each region's status between "open" / "pending" / "looking" and tune a cheeky
waitlist teaser number per area.

Statuses:
  open     - we have grower(s) serving this area, taking subscribers now
  pending  - coming soon, collecting interest
  looking  - no grower yet, "Apply to grow with us" CTA
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

AreaStatus = Literal["open", "pending", "looking"]

NZ_REGIONS = [
    "Northland", "Auckland", "Waikato", "Bay of Plenty", "Gisborne", "Hawke's Bay",
    "Taranaki", "Manawatu-Whanganui", "Wellington", "Tasman", "Nelson", "Marlborough",
    "West Coast", "Canterbury", "Otago", "Southland",
]

# Each entry: (region, city or None, status, waitlist_teaser)
# Seeded on first request. Admin can edit each row from the console.
DEFAULT_AREAS = [
    # OPEN
    ("Wellington", "Wellington", "open", 47),
    ("Taranaki", "New Plymouth", "open", 18),
    ("Otago", "Queenstown", "open", 23),
    # PENDING
    ("Waikato", None, "pending", 14),
    ("Waikato", "Taupo", "pending", 12),
    # LOOKING (no grower yet, cheeky tease numbers)
    ("Northland", None, "looking", 7),
    ("Auckland", None, "looking", 19),
    ("Bay of Plenty", None, "looking", 9),
    ("Gisborne", None, "looking", 3),
    ("Hawke's Bay", None, "looking", 11),
    ("Manawatu-Whanganui", None, "looking", 6),
    ("Tasman", None, "looking", 4),
    ("Nelson", None, "looking", 8),
    ("Marlborough", None, "looking", 5),
    ("West Coast", None, "looking", 2),
    ("Canterbury", None, "looking", 12),
    ("Southland", None, "looking", 5),
]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AreaPinIn(BaseModel):
    region: str = Field(min_length=1, max_length=80)
    city: Optional[str] = None
    status: AreaStatus = "looking"
    waitlist_teaser: int = Field(0, ge=0, le=999)
    grower_id: Optional[str] = None
    notes: Optional[str] = ""


class AreaPinUpdate(BaseModel):
    region: Optional[str] = None
    city: Optional[str] = None
    status: Optional[AreaStatus] = None
    waitlist_teaser: Optional[int] = Field(None, ge=0, le=999)
    grower_id: Optional[str] = None
    notes: Optional[str] = None


async def _seed_default_areas(db) -> int:
    existing = await db.area_pins.count_documents({})
    if existing > 0:
        return 0
    now = _utcnow_iso()
    docs = []
    for region, city, status, teaser in DEFAULT_AREAS:
        docs.append({
            "id": str(uuid.uuid4()),
            "region": region,
            "city": city,
            "status": status,
            "waitlist_teaser": teaser,
            "grower_id": None,
            "notes": "",
            "created_at": now,
            "updated_at": now,
        })
    if docs:
        await db.area_pins.insert_many(docs)
    return len(docs)


def _label(p: dict) -> str:
    if p.get("city"):
        return p["city"]
    return p.get("region") or ""


async def _enrich(db, p: dict) -> dict:
    """Strip _id and (for public consumption) attach grower name if known."""
    out = {k: v for k, v in p.items() if k != "_id"}
    out["label"] = _label(p)
    if p.get("grower_id"):
        u = await db.users.find_one({"id": p["grower_id"]}, {"_id": 0, "name": 1, "id": 1})
        out["grower_name"] = (u or {}).get("name")
    return out


def attach_area_map(api, db, require_admin):
    # ---------------- Public ----------------
    @api.get("/public/area-map")
    async def public_area_map():
        await _seed_default_areas(db)
        cur = db.area_pins.find({}, {"_id": 0}).sort([("region", 1), ("city", 1)])
        rows = await cur.to_list(length=200)
        enriched = []
        for r in rows:
            enriched.append(await _enrich(db, r))
        totals = {
            "open": sum(1 for r in rows if r["status"] == "open"),
            "pending": sum(1 for r in rows if r["status"] == "pending"),
            "looking": sum(1 for r in rows if r["status"] == "looking"),
            "total_waitlist_teaser": sum(int(r.get("waitlist_teaser") or 0) for r in rows),
        }
        return {"areas": enriched, "totals": totals}

    # ---------------- Admin -----------------
    @api.get("/admin/area-map")
    async def admin_area_map(admin: dict = Depends(require_admin)):
        await _seed_default_areas(db)
        cur = db.area_pins.find({}, {"_id": 0}).sort([("region", 1), ("city", 1)])
        rows = await cur.to_list(length=200)
        # Also pull all growers for the dropdown
        gcur = db.users.find({"role": "grower"}, {"_id": 0, "id": 1, "name": 1, "farm_name": 1, "region": 1})
        growers = await gcur.to_list(length=500)
        enriched = []
        for r in rows:
            enriched.append(await _enrich(db, r))
        return {
            "areas": enriched,
            "nz_regions": NZ_REGIONS,
            "growers": growers,
        }

    @api.post("/admin/area-map")
    async def admin_create_area(payload: AreaPinIn, admin: dict = Depends(require_admin)):
        if payload.region not in NZ_REGIONS:
            raise HTTPException(status_code=400, detail=f"region must be one of: {', '.join(NZ_REGIONS)}")
        if payload.grower_id:
            g = await db.users.find_one({"id": payload.grower_id, "role": "grower"})
            if not g:
                raise HTTPException(status_code=404, detail="Grower not found")
        now = _utcnow_iso()
        doc = {
            "id": str(uuid.uuid4()),
            **payload.model_dump(),
            "created_at": now,
            "updated_at": now,
        }
        await db.area_pins.insert_one(dict(doc))
        return {"area": await _enrich(db, doc)}

    @api.patch("/admin/area-map/{area_id}")
    async def admin_update_area(area_id: str, payload: AreaPinUpdate, admin: dict = Depends(require_admin)):
        p = await db.area_pins.find_one({"id": area_id})
        if not p:
            raise HTTPException(status_code=404, detail="Area not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        if "region" in updates and updates["region"] not in NZ_REGIONS:
            raise HTTPException(status_code=400, detail="Invalid region")
        if "grower_id" in updates and updates["grower_id"]:
            g = await db.users.find_one({"id": updates["grower_id"], "role": "grower"})
            if not g:
                raise HTTPException(status_code=404, detail="Grower not found")
        updates["updated_at"] = _utcnow_iso()
        await db.area_pins.update_one({"id": area_id}, {"$set": updates})
        fresh = await db.area_pins.find_one({"id": area_id}, {"_id": 0})
        return {"area": await _enrich(db, fresh)}

    @api.delete("/admin/area-map/{area_id}")
    async def admin_delete_area(area_id: str, admin: dict = Depends(require_admin)):
        res = await db.area_pins.delete_one({"id": area_id})
        if res.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Area not found")
        return {"ok": True}

    @api.post("/admin/area-map/reseed")
    async def admin_reseed(admin: dict = Depends(require_admin)):
        """Wipe + reseed the defaults. Useful when iterating on the starting data."""
        await db.area_pins.delete_many({})
        n = await _seed_default_areas(db)
        return {"ok": True, "seeded": n}

    return api
