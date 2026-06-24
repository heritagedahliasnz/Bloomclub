"""Etchery Partnership - E3 Watering Block Program.

One block-allocation profile per Bloom Club grower. Calculator estimates
the block count using subscribers × subscription mix × delivery frequency
× spare % × replacement allowance. Admin can manually override any
calculated quantity. 8-stage production workflow per grower."""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field


BlockStatus = Literal[
    "not_assessed", "calculated", "approved", "sent_to_etchery",
    "in_production", "ready_for_dispatch", "sent_to_grower",
    "received_by_grower", "replacements_required",
]
DeliveryFrequency = Literal["weekly", "fortnightly", "monthly"]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class BlockProfileUpdate(BaseModel):
    # Subscription snapshot
    active_subscribers: Optional[int] = None
    forecast_subscribers: Optional[int] = None
    small_subscribers: Optional[int] = None
    medium_subscribers: Optional[int] = None
    large_subscribers: Optional[int] = None
    delivery_frequency: Optional[DeliveryFrequency] = None
    # Calculator inputs
    spare_pct: Optional[int] = None
    replacement_allowance: Optional[int] = None
    # Manual override
    blocks_required: Optional[int] = None
    starter_allocation: Optional[int] = None
    # Production tracking
    blocks_produced: Optional[int] = None
    blocks_sent: Optional[int] = None
    blocks_received: Optional[int] = None
    replacement_blocks_required: Optional[int] = None
    spare_blocks_held: Optional[int] = None
    # Logistics
    delivery_method: Optional[str] = None
    tracking_number: Optional[str] = None
    dispatch_date: Optional[str] = None
    receive_date: Optional[str] = None
    # Notes
    internal_notes: Optional[str] = None
    grower_feedback: Optional[str] = None


class BlockStatusIn(BaseModel):
    status: BlockStatus
    note: Optional[str] = ""


class ReplacementEntryIn(BaseModel):
    count: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=500)


def calculate_blocks(profile: dict) -> dict:
    """Pure calculator. Returns {calculated_blocks_required, breakdown}."""
    active = int(profile.get("active_subscribers") or 0)
    forecast = int(profile.get("forecast_subscribers") or 0)
    small = int(profile.get("small_subscribers") or 0)
    medium = int(profile.get("medium_subscribers") or 0)
    large = int(profile.get("large_subscribers") or 0)
    freq = profile.get("delivery_frequency") or "weekly"
    spare_pct = float(profile.get("spare_pct") or 10)
    replacement = int(profile.get("replacement_allowance") or 0)

    # Size-weighted base. Small=1, Medium=2, Large=3 blocks per subscriber.
    if (small + medium + large) > 0:
        size_weighted = (small * 1) + (medium * 2) + (large * 3)
    else:
        size_weighted = active * 1  # No mix data: assume 1 block per active sub.

    # Forecast subs always counted as 1 block each (conservative).
    base = size_weighted + forecast

    # Frequency multiplier - weekly deliveries cycle blocks faster -> need more in rotation.
    freq_mult = {"weekly": 1.5, "fortnightly": 1.2, "monthly": 1.0}.get(freq, 1.0)
    rotational = base * freq_mult

    # Spare buffer for breakage / extras
    spare = math.ceil(rotational * spare_pct / 100.0)

    total = math.ceil(rotational + spare + replacement)

    return {
        "calculated_blocks_required": total,
        "breakdown": {
            "active_subs": active,
            "forecast_subs": forecast,
            "size_weighted": size_weighted,
            "base": round(base, 1),
            "frequency_multiplier": freq_mult,
            "after_rotation": round(rotational, 1),
            "spare_buffer": spare,
            "replacement_allowance": replacement,
            "total": total,
        },
    }


def _new_profile_doc(grower_user: dict, application: Optional[dict], admin_id: str) -> dict:
    now = _utcnow_iso()
    return {
        "id": str(uuid.uuid4()),
        "grower_id": grower_user["id"],
        "grower_name": grower_user.get("name") or grower_user.get("email"),
        "farm_name": grower_user.get("farm_name") or (application or {}).get("data", {}).get("farm_name", ""),
        "region": grower_user.get("region") or (application or {}).get("data", {}).get("region", ""),
        "territory_id": None,
        "active_subscribers": 0,
        "forecast_subscribers": 0,
        "small_subscribers": 0,
        "medium_subscribers": 0,
        "large_subscribers": 0,
        "delivery_frequency": "weekly",
        "spare_pct": 10,
        "replacement_allowance": 5,
        "starter_allocation": 0,
        "calculated_blocks_required": 0,
        "blocks_required": 0,  # Manual override - 0 means "use calculated"
        "blocks_produced": 0,
        "blocks_sent": 0,
        "blocks_received": 0,
        "replacement_blocks_required": 0,
        "spare_blocks_held": 0,
        "delivery_method": "",
        "tracking_number": "",
        "dispatch_date": "",
        "receive_date": "",
        "status": "not_assessed",
        "internal_notes": "",
        "grower_feedback": "",
        "replacement_history": [],
        "timeline": [{
            "at": now, "by": admin_id, "by_name": "System",
            "from": None, "to": "not_assessed", "note": "Profile auto-seeded",
        }],
        "created_at": now,
        "updated_at": now,
    }


async def _seed_one_grower(db, grower_user: dict, admin_id: str) -> Optional[dict]:
    """Create a block profile for one grower if they don't already have one."""
    if await db.etchery_grower_blocks.find_one({"grower_id": grower_user["id"]}):
        return None
    app = await db.applications.find_one({"user_id": grower_user["id"]}, {"_id": 0})
    doc = _new_profile_doc(grower_user, app, admin_id)
    await db.etchery_grower_blocks.insert_one(dict(doc))
    return doc


def attach_watering_blocks(api, db, require_admin):

    @api.post("/admin/etchery/watering-blocks/seed")
    async def seed_blocks(admin: dict = Depends(require_admin)):
        """Idempotent: ensure every Bloom Club grower has a block-allocation profile."""
        cur = db.users.find({"role": "grower"}, {"_id": 0, "password_hash": 0})
        growers = await cur.to_list(length=1000)
        created = 0
        for g in growers:
            if await _seed_one_grower(db, g, admin["id"]):
                created += 1
        return {"created": created, "total_growers": len(growers)}

    @api.get("/admin/etchery/watering-blocks")
    async def list_blocks(status: str = "", region: str = "", admin: dict = Depends(require_admin)):
        # Auto-seed on first list call so the page is never empty for an existing org.
        await seed_blocks(admin)  # idempotent
        q: dict = {}
        if status:
            q["status"] = status
        if region:
            q["region"] = region
        cur = db.etchery_grower_blocks.find(q, {"_id": 0}).sort([("region", 1), ("grower_name", 1)])
        rows = await cur.to_list(length=1000)
        # Rollup for the program dashboard
        rollup = {
            "growers_total": len(rows),
            "growers_requiring": sum(1 for r in rows if r["status"] != "not_assessed"),
            "blocks_required": sum(int(r.get("blocks_required") or r.get("calculated_blocks_required") or 0) for r in rows),
            "blocks_produced": sum(int(r.get("blocks_produced") or 0) for r in rows),
            "blocks_dispatched": sum(int(r.get("blocks_sent") or 0) for r in rows),
            "blocks_received": sum(int(r.get("blocks_received") or 0) for r in rows),
            "blocks_outstanding": sum(max(0, int(r.get("blocks_required") or r.get("calculated_blocks_required") or 0) - int(r.get("blocks_received") or 0)) for r in rows),
            "replacements_outstanding": sum(int(r.get("replacement_blocks_required") or 0) for r in rows),
        }
        return {"profiles": rows, "rollup": rollup}

    @api.get("/admin/etchery/watering-blocks/{profile_id}")
    async def get_block(profile_id: str, admin: dict = Depends(require_admin)):
        p = await db.etchery_grower_blocks.find_one({"id": profile_id}, {"_id": 0})
        if not p:
            raise HTTPException(status_code=404, detail="Profile not found")
        return {"profile": p, "calc": calculate_blocks(p)}

    @api.patch("/admin/etchery/watering-blocks/{profile_id}")
    async def patch_block(profile_id: str, payload: BlockProfileUpdate, admin: dict = Depends(require_admin)):
        existing = await db.etchery_grower_blocks.find_one({"id": profile_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Profile not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        updates["updated_at"] = _utcnow_iso()
        # Recompute calculator if any input changed
        if any(k in updates for k in ("active_subscribers", "forecast_subscribers", "small_subscribers",
                                        "medium_subscribers", "large_subscribers", "delivery_frequency",
                                        "spare_pct", "replacement_allowance")):
            merged = {**existing, **updates}
            updates["calculated_blocks_required"] = calculate_blocks(merged)["calculated_blocks_required"]
        await db.etchery_grower_blocks.update_one({"id": profile_id}, {"$set": updates})
        fresh = await db.etchery_grower_blocks.find_one({"id": profile_id}, {"_id": 0})
        return {"profile": fresh, "calc": calculate_blocks(fresh)}

    @api.post("/admin/etchery/watering-blocks/{profile_id}/status")
    async def set_status(profile_id: str, payload: BlockStatusIn, admin: dict = Depends(require_admin)):
        existing = await db.etchery_grower_blocks.find_one({"id": profile_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Profile not found")
        now = _utcnow_iso()
        entry = {
            "at": now, "by": admin["id"], "by_name": admin.get("name") or admin.get("email"),
            "from": existing.get("status"), "to": payload.status, "note": payload.note or "",
        }
        await db.etchery_grower_blocks.update_one(
            {"id": profile_id},
            {"$set": {"status": payload.status, "updated_at": now}, "$push": {"timeline": entry}},
        )
        fresh = await db.etchery_grower_blocks.find_one({"id": profile_id}, {"_id": 0})
        return {"profile": fresh}

    @api.post("/admin/etchery/watering-blocks/{profile_id}/replacement")
    async def add_replacement(profile_id: str, payload: ReplacementEntryIn, admin: dict = Depends(require_admin)):
        existing = await db.etchery_grower_blocks.find_one({"id": profile_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Profile not found")
        now = _utcnow_iso()
        entry = {
            "at": now, "by": admin["id"], "by_name": admin.get("name") or admin.get("email"),
            "count": payload.count, "reason": payload.reason,
        }
        await db.etchery_grower_blocks.update_one(
            {"id": profile_id},
            {
                "$push": {"replacement_history": entry},
                "$inc": {"replacement_blocks_required": payload.count},
                "$set": {"status": "replacements_required", "updated_at": now},
            },
        )
        fresh = await db.etchery_grower_blocks.find_one({"id": profile_id}, {"_id": 0})
        return {"profile": fresh}

    @api.post("/admin/etchery/watering-blocks/calculator/preview")
    async def preview_calculator(profile: dict, admin: dict = Depends(require_admin)):
        """Calculate without persisting - used by the live preview in the editor."""
        return calculate_blocks(profile)

    @api.delete("/admin/etchery/watering-blocks/{profile_id}")
    async def delete_block(profile_id: str, admin: dict = Depends(require_admin)):
        r = await db.etchery_grower_blocks.delete_one({"id": profile_id})
        if r.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Profile not found")
        return {"ok": True, "deleted": True}

    return api
