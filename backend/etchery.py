"""Etchery Partnership - EP-1 (Notes + Dashboard) + E2 (Plant Tags + Tag Orders)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field


NoteCategory = Literal["production", "design", "supply", "meeting", "block_dev", "general"]
TagStyle = Literal["standard", "premium"]
OrderStatus = Literal[
    "new", "confirmed", "sent_to_etchery", "in_production", "ready", "completed", "issue",
]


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


class TagProductIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    style: TagStyle = "standard"
    material: Optional[str] = ""
    colour_options: list[str] = Field(default_factory=list)
    production_cost: float = 0.0
    retail_price: float = 0.0
    active: bool = True
    description: Optional[str] = ""
    image_url: Optional[str] = ""


class TagProductUpdate(BaseModel):
    name: Optional[str] = None
    style: Optional[TagStyle] = None
    material: Optional[str] = None
    colour_options: Optional[list[str]] = None
    production_cost: Optional[float] = None
    retail_price: Optional[float] = None
    active: Optional[bool] = None
    description: Optional[str] = None
    image_url: Optional[str] = None


class TagOrderLine(BaseModel):
    plant_name: str = Field(min_length=1, max_length=200)
    tag_product_id: Optional[str] = ""
    style: Optional[TagStyle] = "standard"
    colour: Optional[str] = ""
    quantity: int = Field(ge=1)
    unit_price: float = 0.0
    production_cost: float = 0.0


class TagOrderIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=200)
    grower_name: Optional[str] = ""
    email: Optional[str] = ""
    phone: Optional[str] = ""
    lines: list[TagOrderLine] = Field(min_length=1)
    artwork_url: Optional[str] = ""
    notes_url: Optional[str] = ""
    design_url: Optional[str] = ""
    notes: Optional[str] = ""


class TagOrderUpdate(BaseModel):
    customer_name: Optional[str] = None
    grower_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    lines: Optional[list[TagOrderLine]] = None
    artwork_url: Optional[str] = None
    notes_url: Optional[str] = None
    design_url: Optional[str] = None
    notes: Optional[str] = None


class TagOrderStatusIn(BaseModel):
    status: OrderStatus
    note: Optional[str] = ""


def _line_totals(line: dict) -> dict:
    qty = int(line.get("quantity") or 0)
    up = float(line.get("unit_price") or 0)
    pc = float(line.get("production_cost") or 0)
    return {"total": round(up * qty, 2), "total_cost": round(pc * qty, 2), "profit": round((up - pc) * qty, 2)}


def _order_totals(lines: list[dict]) -> dict:
    revenue, cost, qty = 0.0, 0.0, 0
    for ln in lines or []:
        t = _line_totals(ln)
        revenue += t["total"]
        cost += t["total_cost"]
        qty += int(ln.get("quantity") or 0)
    return {"quantity": qty, "revenue": round(revenue, 2), "cost": round(cost, 2), "profit": round(revenue - cost, 2)}


def _enrich_order(order: dict) -> dict:
    lines = order.get("lines") or []
    return {
        **{k: v for k, v in order.items() if k != "_id"},
        "lines": [{**ln, **_line_totals(ln)} for ln in lines],
        "totals": _order_totals(lines),
    }


async def _seed_default_tag_products(db, admin_id: str):
    if await db.etchery_tag_products.count_documents({}) > 0:
        return
    now = _utcnow_iso()
    await db.etchery_tag_products.insert_many([
        {"id": str(uuid.uuid4()), "name": "Standard Custom Plant Tag", "style": "standard",
         "material": "Birch ply, laser etched", "colour_options": ["Natural", "Black", "White"],
         "production_cost": 1.20, "retail_price": 4.50, "active": True,
         "description": "Heritage Bloom Club's everyday plant tag. Hand-lettered look, machine-finished, NZ-made.",
         "image_url": "", "created_at": now, "updated_at": now, "created_by": admin_id},
        {"id": str(uuid.uuid4()), "name": "Premium Custom Plant Tag", "style": "premium",
         "material": "Cast acrylic, etched + filled", "colour_options": ["Brass on Black", "White on Lilac", "Gold on Walnut"],
         "production_cost": 3.40, "retail_price": 9.50, "active": True,
         "description": "The premium tag for gift sets and showpiece beds. Hand-finished, weatherproof.",
         "image_url": "", "created_at": now, "updated_at": now, "created_by": admin_id},
    ])


def attach_etchery(api, db, require_admin):

    @api.get("/admin/etchery/dashboard")
    async def etchery_dashboard(admin: dict = Depends(require_admin)):
        month_prefix = datetime.now(timezone.utc).strftime("%Y-%m")
        in_prod = ["sent_to_etchery", "in_production"]
        orders = await db.etchery_tag_orders.find({}, {"_id": 0}).to_list(length=2000)
        revenue, cost = 0.0, 0.0
        for o in orders:
            if o.get("status") == "completed":
                t = _order_totals(o.get("lines") or [])
                revenue += t["revenue"]
                cost += t["cost"]
        notes_count = await db.etchery_notes.count_documents({})
        # Watering blocks rollup
        blocks_cur = db.etchery_grower_blocks.find({}, {"_id": 0})
        blocks = await blocks_cur.to_list(length=1000)
        blocks_required = sum(int(b.get("blocks_required") or b.get("calculated_blocks_required") or 0) for b in blocks)
        blocks_produced = sum(int(b.get("blocks_produced") or 0) for b in blocks)
        blocks_sent = sum(int(b.get("blocks_sent") or 0) for b in blocks)
        return {
            "tags": {
                "orders_this_month": sum(1 for o in orders if (o.get("created_at") or "").startswith(month_prefix)),
                "in_production": sum(1 for o in orders if o.get("status") in in_prod),
                "completed": sum(1 for o in orders if o.get("status") == "completed"),
                "revenue_nzd": round(revenue, 2),
                "production_cost_nzd": round(cost, 2),
                "gross_profit_nzd": round(revenue - cost, 2),
            },
            "watering_blocks": {
                "growers_requiring": sum(1 for b in blocks if b.get("status") != "not_assessed"),
                "blocks_required": blocks_required,
                "blocks_produced": blocks_produced,
                "blocks_dispatched": blocks_sent,
                "blocks_outstanding": max(0, blocks_required - blocks_sent),
                "project_cost_nzd": 0,
            },
            "supplies": {"low_stock_alerts": 0, "due_for_reorder": 0, "inventory_value_nzd": 0},
            "financials": {"revenue_nzd": round(revenue, 2), "costs_nzd": round(cost, 2),
                           "profit_nzd": round(revenue - cost, 2), "owed_to_etchery_nzd": round(cost, 2),
                           "retained_by_bloom_nzd": round(revenue - cost, 2)},
            "notes_count": notes_count,
        }

    # ---- Notes ----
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
        doc = {"id": str(uuid.uuid4()), "title": payload.title.strip(), "body": payload.body.strip(),
               "category": payload.category, "author_id": admin["id"],
               "author_name": admin.get("name") or admin.get("email"),
               "created_at": now, "updated_at": now}
        await db.etchery_notes.insert_one(dict(doc))
        return {"note": doc}

    @api.patch("/admin/etchery/notes/{note_id}")
    async def update_note(note_id: str, payload: EtcheryNoteUpdate, admin: dict = Depends(require_admin)):
        if not await db.etchery_notes.find_one({"id": note_id}):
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

    # ---- Tag products ----
    @api.get("/admin/etchery/tag-products")
    async def list_tag_products(include_inactive: bool = True, admin: dict = Depends(require_admin)):
        await _seed_default_tag_products(db, admin["id"])
        q = {} if include_inactive else {"active": True}
        cur = db.etchery_tag_products.find(q, {"_id": 0}).sort([("style", 1), ("name", 1)])
        return {"products": await cur.to_list(length=500)}

    @api.post("/admin/etchery/tag-products")
    async def create_tag_product(payload: TagProductIn, admin: dict = Depends(require_admin)):
        now = _utcnow_iso()
        doc = {"id": str(uuid.uuid4()), **payload.model_dump(),
               "created_at": now, "updated_at": now, "created_by": admin["id"]}
        await db.etchery_tag_products.insert_one(dict(doc))
        return {"product": doc}

    @api.patch("/admin/etchery/tag-products/{product_id}")
    async def update_tag_product(product_id: str, payload: TagProductUpdate, admin: dict = Depends(require_admin)):
        if not await db.etchery_tag_products.find_one({"id": product_id}):
            raise HTTPException(status_code=404, detail="Tag product not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        updates["updated_at"] = _utcnow_iso()
        await db.etchery_tag_products.update_one({"id": product_id}, {"$set": updates})
        fresh = await db.etchery_tag_products.find_one({"id": product_id}, {"_id": 0})
        return {"product": fresh}

    @api.delete("/admin/etchery/tag-products/{product_id}")
    async def delete_tag_product(product_id: str, admin: dict = Depends(require_admin)):
        used = await db.etchery_tag_orders.count_documents({"lines.tag_product_id": product_id})
        if used > 0:
            raise HTTPException(status_code=400, detail=f"Cannot delete: {used} order(s) reference this product. Deactivate instead.")
        r = await db.etchery_tag_products.delete_one({"id": product_id})
        if r.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Tag product not found")
        return {"ok": True, "deleted": True}

    # ---- Tag orders ----
    @api.get("/admin/etchery/tag-orders")
    async def list_tag_orders(status: str = "", admin: dict = Depends(require_admin)):
        q: dict = {}
        if status:
            q["status"] = status
        cur = db.etchery_tag_orders.find(q, {"_id": 0}).sort([("created_at", -1)])
        rows = await cur.to_list(length=500)
        return {"orders": [_enrich_order(o) for o in rows], "count": len(rows)}

    @api.get("/admin/etchery/tag-orders/{order_id}")
    async def get_tag_order(order_id: str, admin: dict = Depends(require_admin)):
        o = await db.etchery_tag_orders.find_one({"id": order_id}, {"_id": 0})
        if not o:
            raise HTTPException(status_code=404, detail="Order not found")
        return {"order": _enrich_order(o)}

    @api.post("/admin/etchery/tag-orders")
    async def create_tag_order(payload: TagOrderIn, admin: dict = Depends(require_admin)):
        now = _utcnow_iso()
        last = await db.etchery_tag_orders.find_one({}, sort=[("order_number", -1)])
        next_num = (last["order_number"] + 1) if last and last.get("order_number") else 101
        doc = {
            "id": str(uuid.uuid4()),
            "order_number": next_num,
            **payload.model_dump(),
            "status": "new",
            "timeline": [{"at": now, "by": admin["id"], "by_name": admin.get("name") or admin.get("email"),
                          "from": None, "to": "new", "note": "Order created"}],
            "created_at": now, "updated_at": now, "created_by": admin["id"],
        }
        await db.etchery_tag_orders.insert_one(dict(doc))
        return {"order": _enrich_order(doc)}

    @api.patch("/admin/etchery/tag-orders/{order_id}")
    async def update_tag_order(order_id: str, payload: TagOrderUpdate, admin: dict = Depends(require_admin)):
        if not await db.etchery_tag_orders.find_one({"id": order_id}):
            raise HTTPException(status_code=404, detail="Order not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        if "lines" in updates:
            updates["lines"] = [ln if isinstance(ln, dict) else ln.model_dump() for ln in updates["lines"]]
        updates["updated_at"] = _utcnow_iso()
        await db.etchery_tag_orders.update_one({"id": order_id}, {"$set": updates})
        fresh = await db.etchery_tag_orders.find_one({"id": order_id}, {"_id": 0})
        return {"order": _enrich_order(fresh)}

    @api.post("/admin/etchery/tag-orders/{order_id}/status")
    async def update_tag_order_status(order_id: str, payload: TagOrderStatusIn, admin: dict = Depends(require_admin)):
        existing = await db.etchery_tag_orders.find_one({"id": order_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Order not found")
        now = _utcnow_iso()
        entry = {"at": now, "by": admin["id"], "by_name": admin.get("name") or admin.get("email"),
                 "from": existing.get("status"), "to": payload.status, "note": payload.note or ""}
        await db.etchery_tag_orders.update_one(
            {"id": order_id},
            {"$set": {"status": payload.status, "updated_at": now}, "$push": {"timeline": entry}},
        )
        fresh = await db.etchery_tag_orders.find_one({"id": order_id}, {"_id": 0})
        return {"order": _enrich_order(fresh)}

    @api.delete("/admin/etchery/tag-orders/{order_id}")
    async def delete_tag_order(order_id: str, admin: dict = Depends(require_admin)):
        r = await db.etchery_tag_orders.delete_one({"id": order_id})
        if r.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Order not found")
        return {"ok": True, "deleted": True}

    return api
