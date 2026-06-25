"""Etchery Lab - team page where the Bloom Club + The Etchery share ideas,
concepts, designs, and decisions for the watering block program (and beyond).

Each `post` is a small social-style update with:
  - kind: idea | concept | design | prototype | decision | question
  - title + body (markdown-light: plain text with line breaks)
  - attachments: list of base64 data URLs (images, PDFs, CAD files)
  - comments: threaded replies
  - status: open | shortlisted | in_progress | done | parked
  - author (admin or etchery partner)

Files are stored inline as base64 data URLs (same pattern as media_assets).
A per-post size cap protects the 16MB Mongo doc limit.
"""
from __future__ import annotations

import base64
import re
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

PostKind = Literal["idea", "concept", "design", "prototype", "decision", "question"]
PostStatus = Literal["open", "shortlisted", "in_progress", "done", "parked"]

MAX_POST_BYTES = 14 * 1024 * 1024  # 14MB, leaves room for metadata under the 16MB doc cap
MAX_ATTACHMENTS = 12

ALLOWED_MIME_PREFIXES = (
    "image/",            # png, jpg, webp, heic
    "application/pdf",
    "application/vnd.openxmlformats",      # docx, xlsx, pptx
    "application/msword",
    "application/zip",
    "application/octet-stream",            # CAD, STL etc fall here when no specific mime
    "text/plain",
    "model/",                               # .stl, .obj, .3mf when properly typed
)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- Models ---------------------------------------------------------------
class AttachmentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    mime: str = Field(min_length=1, max_length=120)
    data_url: str  # data:<mime>;base64,xxxx


class PostIn(BaseModel):
    kind: PostKind = "idea"
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=8000)
    tags: list[str] = Field(default_factory=list)
    attachments: list[AttachmentIn] = Field(default_factory=list)


class PostUpdate(BaseModel):
    kind: Optional[PostKind] = None
    title: Optional[str] = None
    body: Optional[str] = None
    tags: Optional[list[str]] = None


class PostStatusIn(BaseModel):
    status: PostStatus


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    attachments: list[AttachmentIn] = Field(default_factory=list)


# --- Helpers --------------------------------------------------------------
def _validate_attachments(atts: list[AttachmentIn]) -> list[dict]:
    """Validate mime + size, normalise to stored dict. Strict but kind."""
    if len(atts) > MAX_ATTACHMENTS:
        raise HTTPException(status_code=400, detail=f"Too many attachments (max {MAX_ATTACHMENTS}).")
    total = 0
    out = []
    for a in atts:
        if not a.data_url.startswith("data:"):
            raise HTTPException(status_code=400, detail=f"{a.name}: must be a data: URL")
        m = re.match(r"^data:([^;]+);base64,(.*)$", a.data_url)
        if not m:
            raise HTTPException(status_code=400, detail=f"{a.name}: invalid data URL format")
        mime, b64 = m.group(1), m.group(2)
        if not any(mime.startswith(p) for p in ALLOWED_MIME_PREFIXES):
            raise HTTPException(status_code=400, detail=f"{a.name}: file type {mime} not allowed")
        try:
            raw = base64.b64decode(b64, validate=True)
        except Exception:
            raise HTTPException(status_code=400, detail=f"{a.name}: base64 decode failed")
        size = len(raw)
        total += size
        out.append({
            "id": str(uuid.uuid4()),
            "name": a.name[:200],
            "mime": mime,
            "size_bytes": size,
            "data_url": a.data_url,
            "uploaded_at": _utcnow_iso(),
        })
    if total > MAX_POST_BYTES:
        mb = round(total / (1024 * 1024), 1)
        raise HTTPException(status_code=400, detail=f"Attachments total {mb}MB exceeds the 14MB per-post cap.")
    return out


def _author(user: dict) -> dict:
    return {
        "id": user.get("id"),
        "name": user.get("name") or user.get("email"),
        "role": user.get("role", "admin"),
    }


def attach_etchery_lab(api, db, require_etchery_or_admin):

    @api.get("/admin/etchery/lab/posts")
    async def list_posts(kind: str = "", status: str = "",
                          user: dict = Depends(require_etchery_or_admin)):
        q: dict = {}
        if kind:
            q["kind"] = kind
        if status:
            q["status"] = status
        cur = db.etchery_lab_posts.find(q, {"_id": 0}).sort([("created_at", -1)])
        rows = await cur.to_list(length=500)
        # Roll-up stats so the header tiles never need a second call
        all_cur = db.etchery_lab_posts.find({}, {"_id": 0, "kind": 1, "status": 1, "attachments": 1, "comments": 1})
        all_rows = await all_cur.to_list(length=2000)
        rollup = {
            "total": len(all_rows),
            "open": sum(1 for r in all_rows if r.get("status") == "open"),
            "in_progress": sum(1 for r in all_rows if r.get("status") == "in_progress"),
            "done": sum(1 for r in all_rows if r.get("status") == "done"),
            "attachments": sum(len(r.get("attachments") or []) for r in all_rows),
            "comments": sum(len(r.get("comments") or []) for r in all_rows),
        }
        return {"posts": rows, "rollup": rollup}

    @api.post("/admin/etchery/lab/posts")
    async def create_post(payload: PostIn, user: dict = Depends(require_etchery_or_admin)):
        atts = _validate_attachments(payload.attachments)
        now = _utcnow_iso()
        doc = {
            "id": str(uuid.uuid4()),
            "kind": payload.kind,
            "status": "open",
            "title": payload.title.strip(),
            "body": payload.body or "",
            "tags": [t.strip() for t in payload.tags if t.strip()][:10],
            "attachments": atts,
            "comments": [],
            "author": _author(user),
            "created_at": now,
            "updated_at": now,
        }
        await db.etchery_lab_posts.insert_one(dict(doc))
        return {"post": doc}

    @api.get("/admin/etchery/lab/posts/{post_id}")
    async def get_post(post_id: str, user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        return {"post": p}

    @api.patch("/admin/etchery/lab/posts/{post_id}")
    async def update_post(post_id: str, payload: PostUpdate, user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        updates = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        if "title" in updates:
            updates["title"] = updates["title"].strip()
        if "tags" in updates:
            updates["tags"] = [t.strip() for t in updates["tags"] if t.strip()][:10]
        updates["updated_at"] = _utcnow_iso()
        await db.etchery_lab_posts.update_one({"id": post_id}, {"$set": updates})
        fresh = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        return {"post": fresh}

    @api.post("/admin/etchery/lab/posts/{post_id}/status")
    async def change_status(post_id: str, payload: PostStatusIn, user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        await db.etchery_lab_posts.update_one(
            {"id": post_id},
            {"$set": {"status": payload.status, "updated_at": _utcnow_iso()}},
        )
        fresh = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        return {"post": fresh}

    @api.delete("/admin/etchery/lab/posts/{post_id}")
    async def delete_post(post_id: str, user: dict = Depends(require_etchery_or_admin)):
        r = await db.etchery_lab_posts.delete_one({"id": post_id})
        if r.deleted_count == 0:
            raise HTTPException(status_code=404, detail="Post not found")
        return {"ok": True}

    @api.post("/admin/etchery/lab/posts/{post_id}/attachments")
    async def add_attachments(post_id: str, payload: list[AttachmentIn],
                              user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        existing = p.get("attachments") or []
        if len(existing) + len(payload) > MAX_ATTACHMENTS:
            raise HTTPException(status_code=400, detail=f"Cannot exceed {MAX_ATTACHMENTS} attachments per post.")
        new_atts = _validate_attachments(payload)
        merged = existing + new_atts
        await db.etchery_lab_posts.update_one(
            {"id": post_id},
            {"$set": {"attachments": merged, "updated_at": _utcnow_iso()}},
        )
        fresh = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        return {"post": fresh}

    @api.delete("/admin/etchery/lab/posts/{post_id}/attachments/{attachment_id}")
    async def delete_attachment(post_id: str, attachment_id: str,
                                 user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        remaining = [a for a in (p.get("attachments") or []) if a.get("id") != attachment_id]
        await db.etchery_lab_posts.update_one(
            {"id": post_id},
            {"$set": {"attachments": remaining, "updated_at": _utcnow_iso()}},
        )
        fresh = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        return {"post": fresh}

    @api.post("/admin/etchery/lab/posts/{post_id}/comments")
    async def add_comment(post_id: str, payload: CommentIn,
                           user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        atts = _validate_attachments(payload.attachments)
        comment = {
            "id": str(uuid.uuid4()),
            "body": payload.body.strip(),
            "attachments": atts,
            "author": _author(user),
            "created_at": _utcnow_iso(),
        }
        await db.etchery_lab_posts.update_one(
            {"id": post_id},
            {"$push": {"comments": comment}, "$set": {"updated_at": _utcnow_iso()}},
        )
        fresh = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        return {"post": fresh}

    @api.delete("/admin/etchery/lab/posts/{post_id}/comments/{comment_id}")
    async def delete_comment(post_id: str, comment_id: str,
                              user: dict = Depends(require_etchery_or_admin)):
        p = await db.etchery_lab_posts.find_one({"id": post_id})
        if not p:
            raise HTTPException(status_code=404, detail="Post not found")
        remaining = [c for c in (p.get("comments") or []) if c.get("id") != comment_id]
        await db.etchery_lab_posts.update_one(
            {"id": post_id},
            {"$set": {"comments": remaining, "updated_at": _utcnow_iso()}},
        )
        fresh = await db.etchery_lab_posts.find_one({"id": post_id}, {"_id": 0})
        return {"post": fresh}

    return api
