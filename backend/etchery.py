"""Etchery Partnership — minimal scaffold.

Phase EP-1: just the Notes feed is wired. Everything else (Plant Tags, Tag
Orders, Watering Blocks, Supplies, Financials, Reports) is reserved for
follow-up milestones (E2-E4)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field


NoteCategory = Literal["production", "design", "supply", "meeting", "block_dev", "general"]


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EtcheryNoteIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)
    category: NoteCategory = "general"


class EtcheryNoteUpdate(BaseModel):
    title: Optional[str] = None
    body: Optional[str] = None
    category: Optional[NoteCategory] = None


def attach_etchery(api, db, require_admin):

    # ---- Dashboard rollup (returns mostly zeros until E2-E4 ship) -----
    @api.get("/admin/etchery/dashboard")
    async def etchery_dashboard(admin: dict = Depends(require_admin)):
        notes_count = await db.etchery_notes.count_documents({})
        return {
            "tags": {
                "orders_this_month": 0,
                "in_production": 0,
                "completed": 0,
                "revenue_nzd": 0,
                "production_cost_nzd": 0,
                "gross_profit_nzd": 0,
            },
            "watering_blocks": {
                "growers_requiring": 0,
                "blocks_required": 0,
                "blocks_produced": 0,
                "blocks_dispatched": 0,
                "blocks_outstanding": 0,
                "project_cost_nzd": 0,
            },
            "supplies": {
                "low_stock_alerts": 0,
                "due_for_reorder": 0,
                "inventory_value_nzd": 0,
            },
            "financials": {
                "revenue_nzd": 0,
                "costs_nzd": 0,
                "profit_nzd": 0,
                "owed_to_etchery_nzd": 0,
                "retained_by_bloom_nzd": 0,
            },
            "notes_count": notes_count,
        }

    # ---- Notes feed ------------------------------------------------------
    @api.get("/admin/etchery/notes")
    async def list_notes(category: str = "", admin: dict = Depends(require_admin)):
        q: dict = {}
        if category:
            q["category"] = category
        cur = db.etchery_notes.find(q, {"_id": 0}).sort([("created_at", -1)])
        return {"notes": await cur.to_list(length=500)}

    @api.post("/admin/etchery/notes")
    async def create_note(payload: EtcheryNoteIn, admin: dict = Depends(require_admin)):
        now = _utcnow_iso()
        doc = {
            "id": str(uuid.uuid4()),
            "title": payload.title.strip(),
            "body": payload.body.strip(),
            "category": payload.category,
            "author_id": admin["id"],
            "author_name": admin.get("name") or admin.get("email"),
            "created_at": now,
            "updated_at": now,
        }
        await db.etchery_notes.insert_one(dict(doc))
        return {"note": doc}

    @api.patch("/admin/etchery/notes/{note_id}")
    async def update_note(note_id: str, payload: EtcheryNoteUpdate, admin: dict = Depends(require_admin)):
        existing = await db.etchery_notes.find_one({"id": note_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Note not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        updates["updated_at"] = _utcnow_iso()
        await db.etchery_notes.update_one({"id": note_id}, {"$set": updates})
        fresh = await db.etchery_notes.find_one({"id": note_id}, {"_id": 0})
        return {"note": fresh}

    @api.delete("/admin/etchery/notes/{note_id}")
    async def delete_note(note_id: str, admin: dict = Depends(require_admin)):
        r = await db.etchery_notes.delete_one({"id": note_id})
        if r.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Note not found")
        return {"ok": True, "deleted": True}

    return api
