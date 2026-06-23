"""Phase E / M2 — Territory management.

Territories are admin-defined service areas. They live ON TOP OF the 16 NZ
regions: each territory belongs to a parent NZ region but can be subdivided
freely (e.g. 'Upper Hutt' and 'Wellington City' both belong to 'Wellington').

This module is attached to the API router by `attach_territories(api, db, ...)`
from server.py to keep server.py lean.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

TerritoryStatus = Literal["active", "waitlist", "closed"]
StickerKey = Literal[
    "bloom", "bud", "petal", "garden", "leaf",
    "trophy", "ribbon", "blossom", "delivery", "bouquet",
]

NZ_REGIONS = [
    "Northland", "Auckland", "Waikato", "Bay of Plenty", "Gisborne", "Hawke's Bay",
    "Taranaki", "Manawatū-Whanganui", "Wellington", "Tasman", "Nelson", "Marlborough",
    "West Coast", "Canterbury", "Otago", "Southland",
]

# Default colour palette - lilac-forward to match the brand. Cycled per index.
DEFAULT_COLORS = [
    "#8B5FBF", "#A878D4", "#6B4A8E", "#B997D6", "#7A5499",
    "#C7AEDD", "#9A6FC4", "#5E3F7E", "#D2B8E3", "#856BAA",
]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------
class TerritoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    region: str = Field(min_length=1, max_length=80)
    description: Optional[str] = ""
    status: TerritoryStatus = "active"
    color: Optional[str] = None
    sticker_key: StickerKey = "bloom"
    capacity_subscribers: int = 0
    capacity_weekly: int = 0
    capacity_fortnightly: int = 0
    capacity_monthly: int = 0
    seasonal_cap: int = 0
    delivery_days: list[str] = Field(default_factory=list)
    primary_grower_id: Optional[str] = None
    backup_grower_ids: list[str] = Field(default_factory=list)
    notes: Optional[str] = ""


class TerritoryUpdate(BaseModel):
    name: Optional[str] = None
    region: Optional[str] = None
    description: Optional[str] = None
    status: Optional[TerritoryStatus] = None
    color: Optional[str] = None
    sticker_key: Optional[StickerKey] = None
    capacity_subscribers: Optional[int] = None
    capacity_weekly: Optional[int] = None
    capacity_fortnightly: Optional[int] = None
    capacity_monthly: Optional[int] = None
    seasonal_cap: Optional[int] = None
    delivery_days: Optional[list[str]] = None
    primary_grower_id: Optional[str] = None
    backup_grower_ids: Optional[list[str]] = None
    notes: Optional[str] = None


class TerritoryMergeIn(BaseModel):
    source_ids: list[str] = Field(min_length=2)
    target_name: str = Field(min_length=2, max_length=120)
    target_region: str = Field(min_length=1, max_length=80)
    target_id: Optional[str] = None  # if provided, merge into an existing territory


class TerritoryAssignGrowerIn(BaseModel):
    user_id: str
    role: Literal["primary", "backup"] = "primary"


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------
async def _territory_subscriber_count(db, territory_id: str) -> int:
    return await db.subscriptions.count_documents({
        "territory_id": territory_id,
        "status": "active",
    })


async def _territory_waitlist_count(db, territory_id: str) -> int:
    return await db.waitlist.count_documents({"territory_id": territory_id})


async def _territory_revenue(db, territory_id: str) -> float:
    """Sum of total_value across active subscriptions assigned to this territory."""
    cur = db.subscriptions.find(
        {"territory_id": territory_id, "status": "active"},
        {"total_value": 1, "_id": 0},
    )
    total = 0.0
    async for s in cur:
        total += float(s.get("total_value") or 0)
    return round(total, 2)


async def _enrich_territory(db, t: dict) -> dict:
    """Add computed counters + capacity-used % to a territory doc."""
    current = await _territory_subscriber_count(db, t["id"])
    waitlist = await _territory_waitlist_count(db, t["id"])
    revenue = await _territory_revenue(db, t["id"])
    cap = max(int(t.get("capacity_subscribers") or 0), 0)
    used_pct = round((current / cap) * 100, 1) if cap > 0 else None
    available = (cap - current) if cap > 0 else None
    return {
        **{k: v for k, v in t.items() if k != "_id"},
        "current_subscribers": current,
        "waitlist_count": waitlist,
        "revenue_nzd": revenue,
        "available_spaces": available,
        "capacity_used_pct": used_pct,
    }


async def _seed_default_territories(db, admin_id: str) -> int:
    """Idempotently seed one territory per NZ region on first request."""
    existing = await db.territories.count_documents({})
    if existing > 0:
        return 0
    now = _utcnow_iso()
    docs = []
    for i, r in enumerate(NZ_REGIONS):
        docs.append({
            "id": str(uuid.uuid4()),
            "name": r,
            "region": r,
            "description": "",
            "status": "active",
            "color": DEFAULT_COLORS[i % len(DEFAULT_COLORS)],
            "sticker_key": "bloom",
            "capacity_subscribers": 0,
            "capacity_weekly": 0,
            "capacity_fortnightly": 0,
            "capacity_monthly": 0,
            "seasonal_cap": 0,
            "delivery_days": [],
            "primary_grower_id": None,
            "backup_grower_ids": [],
            "notes": "",
            "archived": False,
            "created_at": now,
            "updated_at": now,
            "created_by": admin_id,
            "seeded_default": True,
        })
    if docs:
        await db.territories.insert_many(docs)
    return len(docs)


# ---------------------------------------------------------------------------
# Router attachment
# ---------------------------------------------------------------------------
def attach_territories(api, db, require_admin):
    """Mount the territory CRUD + map endpoints on the given api router."""

    @api.get("/admin/territories")
    async def admin_list_territories(
        region: str = "",
        status: str = "",
        include_archived: bool = False,
        admin: dict = Depends(require_admin),
    ):
        await _seed_default_territories(db, admin["id"])
        q: dict = {}
        if not include_archived:
            q["archived"] = {"$ne": True}
        if region:
            q["region"] = region
        if status:
            q["status"] = status
        cur = db.territories.find(q, {"_id": 0}).sort([("region", 1), ("name", 1)])
        rows = await cur.to_list(length=500)
        enriched = [await _enrich_territory(db, t) for t in rows]
        # Roll-up stats for the header tiles
        totals = {
            "territories": len(enriched),
            "active": sum(1 for t in enriched if t["status"] == "active"),
            "waitlist": sum(1 for t in enriched if t["status"] == "waitlist"),
            "closed": sum(1 for t in enriched if t["status"] == "closed"),
            "subscribers": sum(t["current_subscribers"] for t in enriched),
            "waitlist_subscribers": sum(t["waitlist_count"] for t in enriched),
            "revenue_nzd": round(sum(t["revenue_nzd"] for t in enriched), 2),
        }
        return {"territories": enriched, "totals": totals, "nz_regions": NZ_REGIONS}

    @api.post("/admin/territories")
    async def admin_create_territory(payload: TerritoryIn, admin: dict = Depends(require_admin)):
        if payload.region not in NZ_REGIONS:
            raise HTTPException(status_code=400, detail=f"region must be one of: {', '.join(NZ_REGIONS)}")
        # Disallow exact name+region duplicates so admins can't accidentally double-create.
        dupe = await db.territories.find_one({"name": payload.name.strip(), "region": payload.region, "archived": {"$ne": True}})
        if dupe:
            raise HTTPException(status_code=400, detail="A territory with this name already exists in that region.")
        if payload.primary_grower_id:
            gr = await db.users.find_one({"id": payload.primary_grower_id, "role": "grower"})
            if not gr:
                raise HTTPException(status_code=404, detail="Primary grower not found")
        for gid in payload.backup_grower_ids:
            gr = await db.users.find_one({"id": gid, "role": "grower"})
            if not gr:
                raise HTTPException(status_code=404, detail=f"Backup grower {gid} not found")
        now = _utcnow_iso()
        # Assign a default color by hashing the name if not supplied
        color = payload.color or DEFAULT_COLORS[abs(hash(payload.name)) % len(DEFAULT_COLORS)]
        doc = {
            "id": str(uuid.uuid4()),
            **payload.model_dump(),
            "color": color,
            "archived": False,
            "created_at": now,
            "updated_at": now,
            "created_by": admin["id"],
        }
        await db.territories.insert_one(dict(doc))
        enriched = await _enrich_territory(db, doc)
        return {"territory": enriched}

    @api.get("/admin/territories/{territory_id}")
    async def admin_get_territory(territory_id: str, admin: dict = Depends(require_admin)):
        t = await db.territories.find_one({"id": territory_id}, {"_id": 0})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        return {"territory": await _enrich_territory(db, t)}

    @api.patch("/admin/territories/{territory_id}")
    async def admin_update_territory(territory_id: str, payload: TerritoryUpdate, admin: dict = Depends(require_admin)):
        t = await db.territories.find_one({"id": territory_id})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        if "region" in updates and updates["region"] not in NZ_REGIONS:
            raise HTTPException(status_code=400, detail="Invalid region")
        if "primary_grower_id" in updates and updates["primary_grower_id"]:
            gr = await db.users.find_one({"id": updates["primary_grower_id"], "role": "grower"})
            if not gr:
                raise HTTPException(status_code=404, detail="Primary grower not found")
        if "backup_grower_ids" in updates:
            for gid in updates["backup_grower_ids"]:
                gr = await db.users.find_one({"id": gid, "role": "grower"})
                if not gr:
                    raise HTTPException(status_code=404, detail=f"Backup grower {gid} not found")
        updates["updated_at"] = _utcnow_iso()
        await db.territories.update_one({"id": territory_id}, {"$set": updates})
        fresh = await db.territories.find_one({"id": territory_id}, {"_id": 0})
        return {"territory": await _enrich_territory(db, fresh)}

    @api.post("/admin/territories/{territory_id}/archive")
    async def admin_archive_territory(territory_id: str, admin: dict = Depends(require_admin)):
        t = await db.territories.find_one({"id": territory_id})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        await db.territories.update_one({"id": territory_id}, {"$set": {"archived": True, "status": "closed", "updated_at": _utcnow_iso()}})
        return {"ok": True, "archived": True}

    @api.post("/admin/territories/{territory_id}/unarchive")
    async def admin_unarchive_territory(territory_id: str, admin: dict = Depends(require_admin)):
        t = await db.territories.find_one({"id": territory_id})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        await db.territories.update_one({"id": territory_id}, {"$set": {"archived": False, "updated_at": _utcnow_iso()}})
        return {"ok": True, "archived": False}

    @api.delete("/admin/territories/{territory_id}")
    async def admin_delete_territory(territory_id: str, admin: dict = Depends(require_admin)):
        t = await db.territories.find_one({"id": territory_id})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        # Hard-delete only if no subscriptions reference it. Otherwise archive.
        subs_count = await db.subscriptions.count_documents({"territory_id": territory_id})
        if subs_count > 0:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot delete: {subs_count} subscription(s) still assigned. Archive instead.",
            )
        await db.territories.delete_one({"id": territory_id})
        return {"ok": True, "deleted": True}

    @api.post("/admin/territories/{territory_id}/assign-grower")
    async def admin_assign_grower(
        territory_id: str,
        payload: TerritoryAssignGrowerIn,
        admin: dict = Depends(require_admin),
    ):
        t = await db.territories.find_one({"id": territory_id})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        gr = await db.users.find_one({"id": payload.user_id, "role": "grower"})
        if not gr:
            raise HTTPException(status_code=404, detail="Grower not found")
        if payload.role == "primary":
            await db.territories.update_one(
                {"id": territory_id},
                {"$set": {"primary_grower_id": payload.user_id, "updated_at": _utcnow_iso()}},
            )
        else:
            await db.territories.update_one(
                {"id": territory_id},
                {"$addToSet": {"backup_grower_ids": payload.user_id}, "$set": {"updated_at": _utcnow_iso()}},
            )
        fresh = await db.territories.find_one({"id": territory_id}, {"_id": 0})
        return {"territory": await _enrich_territory(db, fresh)}

    @api.post("/admin/territories/{territory_id}/remove-grower")
    async def admin_remove_grower(
        territory_id: str,
        payload: TerritoryAssignGrowerIn,
        admin: dict = Depends(require_admin),
    ):
        t = await db.territories.find_one({"id": territory_id})
        if not t:
            raise HTTPException(status_code=404, detail="Territory not found")
        if payload.role == "primary":
            await db.territories.update_one(
                {"id": territory_id},
                {"$set": {"primary_grower_id": None, "updated_at": _utcnow_iso()}},
            )
        else:
            await db.territories.update_one(
                {"id": territory_id},
                {"$pull": {"backup_grower_ids": payload.user_id}, "$set": {"updated_at": _utcnow_iso()}},
            )
        fresh = await db.territories.find_one({"id": territory_id}, {"_id": 0})
        return {"territory": await _enrich_territory(db, fresh)}

    @api.post("/admin/territories/merge")
    async def admin_merge_territories(payload: TerritoryMergeIn, admin: dict = Depends(require_admin)):
        """Merge multiple source territories into a single target. All subscriptions
        + waitlist rows pointing at source ids are redirected to the target.
        Source territories are archived (not deleted) for the audit trail.
        """
        if payload.target_region not in NZ_REGIONS:
            raise HTTPException(status_code=400, detail="Invalid target region")
        sources = await db.territories.find({"id": {"$in": payload.source_ids}}).to_list(None)
        if len(sources) != len(payload.source_ids):
            raise HTTPException(status_code=404, detail="One or more source territories not found")

        now = _utcnow_iso()
        # If target_id provided -> merge into existing. Otherwise create new.
        if payload.target_id:
            target = await db.territories.find_one({"id": payload.target_id})
            if not target:
                raise HTTPException(status_code=404, detail="Target territory not found")
            target_id = payload.target_id
        else:
            target_doc = {
                "id": str(uuid.uuid4()),
                "name": payload.target_name.strip(),
                "region": payload.target_region,
                "description": "",
                "status": "active",
                "color": sources[0].get("color") or DEFAULT_COLORS[0],
                "sticker_key": sources[0].get("sticker_key") or "bloom",
                "capacity_subscribers": sum(int(s.get("capacity_subscribers") or 0) for s in sources),
                "capacity_weekly": sum(int(s.get("capacity_weekly") or 0) for s in sources),
                "capacity_fortnightly": sum(int(s.get("capacity_fortnightly") or 0) for s in sources),
                "capacity_monthly": sum(int(s.get("capacity_monthly") or 0) for s in sources),
                "seasonal_cap": sum(int(s.get("seasonal_cap") or 0) for s in sources),
                "delivery_days": [],
                "primary_grower_id": sources[0].get("primary_grower_id"),
                "backup_grower_ids": [],
                "notes": f"Merged from: {', '.join(s['name'] for s in sources)}",
                "archived": False,
                "created_at": now,
                "updated_at": now,
                "created_by": admin["id"],
                "merged_from": payload.source_ids,
            }
            await db.territories.insert_one(dict(target_doc))
            target_id = target_doc["id"]

        # Redirect subscriptions + waitlist
        await db.subscriptions.update_many(
            {"territory_id": {"$in": payload.source_ids}},
            {"$set": {"territory_id": target_id, "updated_at": now}},
        )
        await db.waitlist.update_many(
            {"territory_id": {"$in": payload.source_ids}},
            {"$set": {"territory_id": target_id}},
        )
        # Archive sources
        await db.territories.update_many(
            {"id": {"$in": payload.source_ids}},
            {"$set": {"archived": True, "status": "closed", "merged_into": target_id, "updated_at": now}},
        )

        fresh = await db.territories.find_one({"id": target_id}, {"_id": 0})
        return {"territory": await _enrich_territory(db, fresh), "merged_count": len(sources)}

    @api.get("/public/territory-map")
    async def public_territory_map():
        """Public-safe territory list for the public site (only non-archived).
        Excludes admin-only fields like notes, payment_split, etc."""
        cur = db.territories.find(
            {"archived": {"$ne": True}},
            {
                "_id": 0,
                "id": 1, "name": 1, "region": 1, "status": 1,
                "color": 1, "sticker_key": 1, "description": 1,
            },
        ).sort([("region", 1), ("name", 1)])
        rows = await cur.to_list(length=1000)
        return {"territories": rows}

    return api
