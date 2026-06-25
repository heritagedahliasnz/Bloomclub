from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import uuid
import hashlib
import json
import logging
import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal

from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, EmailStr, Field

from seed_data import (
    PROSPECTUS_CHAPTERS,
    KNOWLEDGE_CHECK,
    all_documents,
    public_chapters,
    public_knowledge_check,
    public_appendices,
)
from subscriptions import attach_subscriptions, seed_default_season_and_plans

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]
JWT_SECRET = os.environ["JWT_SECRET"]
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@heritagedahlias.co.nz")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "BloomAdmin2026!")
JWT_ALGORITHM = "HS256"

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("bloom-portal")

app = FastAPI(title="Bloom Club Prospectus Portal")
api = APIRouter(prefix="/api")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(hours=12),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "type": "refresh",
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def set_auth_cookies(response: Response, access: str, refresh: str):
    response.set_cookie("access_token", access, httponly=True, secure=True, samesite="none", max_age=12 * 3600, path="/")
    response.set_cookie("refresh_token", refresh, httponly=True, secure=True, samesite="none", max_age=7 * 24 * 3600, path="/")


def clear_auth_cookies(response: Response):
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def user_public(u: dict) -> dict:
    return {
        "id": u["id"],
        "email": u["email"],
        "name": u.get("name", ""),
        "role": u.get("role", "grower"),
        "roles": u.get("roles", []),
        "created_at": u.get("created_at"),
        # Subscriber profile fields (Phase C)
        "phone": u.get("phone", ""),
        "delivery_address": u.get("delivery_address", ""),
        "delivery_suburb": u.get("delivery_suburb", ""),
        "delivery_city": u.get("delivery_city", ""),
        "delivery_postcode": u.get("delivery_postcode", ""),
        "marketing_opt_in": u.get("marketing_opt_in", True),
    }


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


async def require_etchery_or_admin(user: dict = Depends(get_current_user)) -> dict:
    """Etchery partner OR admin can access. Used for Etchery Partnership routes."""
    role = user.get("role")
    if role not in ("admin", "etchery"):
        raise HTTPException(status_code=403, detail="Etchery partner access required")
    return user


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=200)
    farm_name: Optional[str] = ""
    region: Optional[str] = ""


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ChapterViewIn(BaseModel):
    chapter_id: str
    time_seconds: int = 0
    completed: bool = False


class DocumentReadIn(BaseModel):
    document_id: str


class KnowledgeAnswer(BaseModel):
    question_id: str
    answer_index: int


class KnowledgeSubmitIn(BaseModel):
    answers: List[KnowledgeAnswer]


class AcknowledgementIn(BaseModel):
    reviewed_prospectus: bool
    understood_model: bool
    understood_revenue: bool
    understood_legal: bool
    wish_to_proceed: bool
    full_legal_name: str = Field(min_length=2, max_length=120)


# ---- Stage 3 application models ------------------------------------------
ApplicationStatus = Literal[
    "draft",
    "submitted",
    "under_review",
    "more_info_requested",
    "approved",
    "rejected",
    "active",
]


class ApplicantReference(BaseModel):
    name: str = ""
    role: str = ""
    email: str = ""
    phone: str = ""
    relationship: str = ""


class ApplicationPhoto(BaseModel):
    # base64 data URL string (data:image/...;base64,xxx)
    data_url: str
    caption: Optional[str] = ""


class ApplicationData(BaseModel):
    # 1. About you
    full_legal_name: Optional[str] = ""
    phone: Optional[str] = ""
    farm_name: Optional[str] = ""
    address_line: Optional[str] = ""
    town_city: Optional[str] = ""
    region: Optional[str] = ""
    postcode: Optional[str] = ""
    ownership: Optional[Literal["owned", "leased", "shared", "other"]] = None
    # 2. Land & growing experience
    growing_area_sqm: Optional[int] = 0
    years_growing: Optional[int] = 0
    dahlia_years: Optional[int] = 0
    crops_grown: List[str] = []
    current_outlets: List[str] = []
    scale_description: Optional[str] = ""
    # 3. Logistics & capability
    has_refrigeration: Optional[bool] = False
    has_packing_space: Optional[bool] = False
    has_reliable_vehicle: Optional[bool] = False
    can_deliver_locally: Optional[bool] = False
    delivery_radius_km: Optional[int] = 0
    # 4. Bloom Club plan
    target_subscribers: Optional[int] = 0
    season_start_month: Optional[str] = ""
    season_end_month: Optional[str] = ""
    weekly_capacity_boxes: Optional[int] = 0
    # 5. References
    references: List[ApplicantReference] = []
    # 6. Motivation
    why_join: Optional[str] = ""
    vision_statement: Optional[str] = ""
    unique_strengths: Optional[str] = ""
    # 7. Photos (base64 data URLs)
    photos: List[ApplicationPhoto] = []


class ApplicationSaveIn(BaseModel):
    data: ApplicationData


class ApplicationDecisionIn(BaseModel):
    status: ApplicationStatus
    notes: Optional[str] = ""


class SignDocumentIn(BaseModel):
    document_id: str
    signed_name: str = Field(min_length=2, max_length=120)
    confirm: bool


def score_application(d: dict) -> dict:
    """Lightweight, transparent eligibility scoring (0-100)."""
    breakdown = {}
    score = 0

    # Land & experience (35)
    years = int(d.get("years_growing") or 0)
    dahlia_years = int(d.get("dahlia_years") or 0)
    growing_area = int(d.get("growing_area_sqm") or 0)
    exp_pts = min(15, years * 1.5) + min(10, dahlia_years * 2.5) + (10 if growing_area >= 200 else 6 if growing_area >= 80 else 3 if growing_area >= 20 else 0)
    breakdown["experience"] = round(exp_pts)
    score += exp_pts

    # Logistics (25)
    log_pts = 0
    if d.get("has_refrigeration"):
        log_pts += 8
    if d.get("has_packing_space"):
        log_pts += 6
    if d.get("has_reliable_vehicle"):
        log_pts += 6
    if d.get("can_deliver_locally"):
        log_pts += 5
    breakdown["logistics"] = round(log_pts)
    score += log_pts

    # Capacity (20)
    target = int(d.get("target_subscribers") or 0)
    cap = int(d.get("weekly_capacity_boxes") or 0)
    cap_pts = (10 if target >= 30 else 6 if target >= 15 else 3 if target >= 5 else 0) + (10 if cap >= 40 else 6 if cap >= 20 else 3 if cap >= 8 else 0)
    breakdown["capacity"] = round(cap_pts)
    score += cap_pts

    # Storytelling / fit (10)
    fit = 0
    if len((d.get("why_join") or "").strip()) >= 120:
        fit += 4
    if len((d.get("vision_statement") or "").strip()) >= 80:
        fit += 3
    if len((d.get("unique_strengths") or "").strip()) >= 60:
        fit += 3
    breakdown["fit"] = fit
    score += fit

    # References & photos (10)
    refs = d.get("references") or []
    completed_refs = sum(1 for r in refs if (r.get("name") or "").strip() and ((r.get("phone") or "").strip() or (r.get("email") or "").strip()))
    photos = d.get("photos") or []
    rp = min(6, completed_refs * 3) + min(4, len(photos))
    breakdown["references_photos"] = rp
    score += rp

    final = int(round(min(100, max(0, score))))
    breakdown["total"] = final
    tier = "strong" if final >= 75 else "promising" if final >= 55 else "needs_review"
    return {"score": final, "tier": tier, "breakdown": breakdown}


def required_field_status(d: dict) -> dict:
    """Returns which required fields are missing for submission."""
    missing = []
    def check(field, label):
        v = d.get(field)
        if v in (None, "", 0):
            missing.append(label)
    check("full_legal_name", "Full legal name")
    check("phone", "Phone")
    check("farm_name", "Farm name")
    check("address_line", "Address")
    check("town_city", "Town / City")
    check("region", "Region")
    check("ownership", "Land ownership")
    if not (int(d.get("growing_area_sqm") or 0) > 0):
        missing.append("Growing area")
    if not (int(d.get("years_growing") or 0) > 0):
        missing.append("Years growing")
    if not (int(d.get("target_subscribers") or 0) > 0):
        missing.append("Target subscribers")
    if not (int(d.get("weekly_capacity_boxes") or 0) > 0):
        missing.append("Weekly capacity")
    if len((d.get("why_join") or "").strip()) < 60:
        missing.append("Why join (60+ chars)")
    refs = d.get("references") or []
    valid_refs = sum(1 for r in refs if (r.get("name") or "").strip() and ((r.get("phone") or "").strip() or (r.get("email") or "").strip()))
    if valid_refs < 2:
        missing.append("At least 2 references with contact")
    if len(d.get("photos") or []) < 1:
        missing.append("At least 1 photo")
    return {"complete": len(missing) == 0, "missing": missing}


# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------
@api.post("/auth/register")
async def register(payload: RegisterIn, response: Response):
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists")
    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(payload.password),
        "role": "grower",
        "farm_name": payload.farm_name or "",
        "region": payload.region or "",
        "created_at": utcnow_iso(),
    }
    await db.users.insert_one(user_doc)
    # initial progress
    await db.progress.insert_one({
        "user_id": user_doc["id"],
        "chapters": {},
        "documents": {},
        "knowledge_check": None,
        "acknowledgement": None,
        "stage3_unlocked": False,
        "updated_at": utcnow_iso(),
    })
    access = create_access_token(user_doc["id"], email, "grower")
    refresh = create_refresh_token(user_doc["id"])
    set_auth_cookies(response, access, refresh)
    return {"user": user_public(user_doc), "access_token": access}


@api.post("/auth/login")
async def login(payload: LoginIn, response: Response):
    email = payload.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    access = create_access_token(user["id"], user["email"], user.get("role", "grower"))
    refresh = create_refresh_token(user["id"])
    set_auth_cookies(response, access, refresh)
    out = user_public(user)
    if out.get("role") == "grower":
        app_doc = await db.applications.find_one({"user_id": user["id"]}, {"_id": 0, "status": 1})
        out["application_status"] = (app_doc or {}).get("status")
    return {"user": out, "access_token": access}


@api.post("/auth/logout")
async def logout(response: Response):
    clear_auth_cookies(response)
    return {"ok": True}


@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    payload = user_public(user)
    # Enrich with application status so the SPA can route growers between /portal and /grower
    if payload.get("role") == "grower":
        app_doc = await db.applications.find_one({"user_id": user["id"]}, {"_id": 0, "status": 1})
        payload["application_status"] = (app_doc or {}).get("status")
    return {"user": payload}


# ---------------------------------------------------------------------------
# Content endpoints
# ---------------------------------------------------------------------------
@api.get("/prospectus/chapters")
async def get_chapters():
    return {"chapters": public_chapters()}


@api.get("/documents")
async def get_documents():
    return {"documents": all_documents()}


@api.get("/appendices")
async def get_appendices():
    return {"appendices": public_appendices()}


@api.get("/knowledge-check")
async def get_knowledge_check():
    return {"questions": public_knowledge_check()}


@api.get("/signature-pack")
async def get_signature_pack():
    """Public: lists the documents required to be signed in Stage 3 post-approval."""
    docs = []
    for doc_id in SIGNATURE_REQUIRED_DOCS:
        d = _document_by_id(doc_id)
        if d:
            docs.append({
                "id": d["id"],
                "title": d["title"],
                "description": d.get("description", ""),
                "pages": d.get("pages", 0),
                "category": d.get("category", "legal"),
                "is_primary": d["id"] == SIGNATURE_PRIMARY_DOC,
            })
    return {"documents": docs, "primary": SIGNATURE_PRIMARY_DOC}


# ---------------------------------------------------------------------------
# Progress tracking
# ---------------------------------------------------------------------------
async def _get_progress(user_id: str) -> dict:
    p = await db.progress.find_one({"user_id": user_id}, {"_id": 0})
    if not p:
        p = {
            "user_id": user_id,
            "chapters": {},
            "documents": {},
            "knowledge_check": None,
            "acknowledgement": None,
            "stage3_unlocked": False,
            "updated_at": utcnow_iso(),
        }
        await db.progress.insert_one(dict(p))
    return p


def _build_summary(progress: dict) -> dict:
    chapter_ids = [c["id"] for c in PROSPECTUS_CHAPTERS]
    doc_ids = [d["id"] for d in all_documents()]
    chapters = progress.get("chapters", {})
    docs = progress.get("documents", {})
    chapters_completed = sum(1 for cid in chapter_ids if chapters.get(cid, {}).get("completed"))
    docs_read = sum(1 for did in doc_ids if docs.get(did, {}).get("read"))
    time_seconds = sum(int(c.get("time_seconds", 0)) for c in chapters.values())
    kc = progress.get("knowledge_check")
    ack = progress.get("acknowledgement")
    return {
        "chapters_total": len(chapter_ids),
        "chapters_completed": chapters_completed,
        "documents_total": len(doc_ids),
        "documents_read": docs_read,
        "time_seconds": time_seconds,
        "knowledge_check_score": (kc or {}).get("score"),
        "knowledge_check_passed": bool(kc and kc.get("passed")),
        "acknowledgement_completed": bool(ack and ack.get("submitted_at")),
        "stage3_unlocked": bool(progress.get("stage3_unlocked")),
    }


@api.get("/me/progress")
async def my_progress(user: dict = Depends(get_current_user)):
    p = await _get_progress(user["id"])
    return {"progress": p, "summary": _build_summary(p)}


@api.post("/progress/chapter")
async def track_chapter(payload: ChapterViewIn, user: dict = Depends(get_current_user)):
    valid_ids = {c["id"] for c in PROSPECTUS_CHAPTERS}
    if payload.chapter_id not in valid_ids:
        raise HTTPException(status_code=404, detail="Chapter not found")
    p = await _get_progress(user["id"])
    chapters = p.get("chapters", {}) or {}
    existing = chapters.get(payload.chapter_id, {"time_seconds": 0, "completed": False, "first_viewed_at": utcnow_iso()})
    existing["time_seconds"] = int(existing.get("time_seconds", 0)) + max(0, int(payload.time_seconds))
    existing["last_viewed_at"] = utcnow_iso()
    if "first_viewed_at" not in existing:
        existing["first_viewed_at"] = utcnow_iso()
    if payload.completed:
        existing["completed"] = True
        existing["completed_at"] = utcnow_iso()
    chapters[payload.chapter_id] = existing
    await db.progress.update_one(
        {"user_id": user["id"]},
        {"$set": {"chapters": chapters, "updated_at": utcnow_iso()}},
    )
    p["chapters"] = chapters
    return {"progress": p, "summary": _build_summary(p)}


@api.post("/progress/document")
async def mark_document_read(payload: DocumentReadIn, user: dict = Depends(get_current_user)):
    valid_ids = {d["id"] for d in all_documents()}
    if payload.document_id not in valid_ids:
        raise HTTPException(status_code=404, detail="Document not found")
    p = await _get_progress(user["id"])
    docs = p.get("documents", {}) or {}
    docs[payload.document_id] = {
        "read": True,
        "read_at": utcnow_iso(),
    }
    await db.progress.update_one(
        {"user_id": user["id"]},
        {"$set": {"documents": docs, "updated_at": utcnow_iso()}},
    )
    p["documents"] = docs
    return {"progress": p, "summary": _build_summary(p)}


@api.post("/knowledge-check/submit")
async def submit_knowledge_check(payload: KnowledgeSubmitIn, user: dict = Depends(get_current_user)):
    correct_map = {q["id"]: q["correct_index"] for q in KNOWLEDGE_CHECK}
    total = len(correct_map)
    given = {a.question_id: a.answer_index for a in payload.answers}
    correct = 0
    per_question = {}
    for qid, expected in correct_map.items():
        is_correct = given.get(qid) == expected
        per_question[qid] = is_correct
        if is_correct:
            correct += 1
    passed = correct == total
    score = int(round((correct / total) * 100))
    kc_record = {
        "score": score,
        "correct": correct,
        "total": total,
        "passed": passed,
        "per_question": per_question,
        "submitted_at": utcnow_iso(),
    }
    await db.progress.update_one(
        {"user_id": user["id"]},
        {"$set": {"knowledge_check": kc_record, "updated_at": utcnow_iso()}},
    )
    return {"result": kc_record}


@api.post("/acknowledgement/submit")
async def submit_acknowledgement(payload: AcknowledgementIn, user: dict = Depends(get_current_user)):
    if not all([
        payload.reviewed_prospectus,
        payload.understood_model,
        payload.understood_revenue,
        payload.understood_legal,
        payload.wish_to_proceed,
    ]):
        raise HTTPException(status_code=400, detail="All acknowledgements must be checked before submitting")

    p = await _get_progress(user["id"])
    summary = _build_summary(p)
    if not summary["knowledge_check_passed"]:
        raise HTTPException(status_code=400, detail="Knowledge check must be passed with 100% before acknowledging")

    ack_record = {
        "reviewed_prospectus": True,
        "understood_model": True,
        "understood_revenue": True,
        "understood_legal": True,
        "wish_to_proceed": True,
        "full_legal_name": payload.full_legal_name.strip(),
        "submitted_at": utcnow_iso(),
    }
    await db.progress.update_one(
        {"user_id": user["id"]},
        {"$set": {
            "acknowledgement": ack_record,
            "stage3_unlocked": True,
            "updated_at": utcnow_iso(),
        }},
    )
    p["acknowledgement"] = ack_record
    p["stage3_unlocked"] = True
    return {"progress": p, "summary": _build_summary(p)}


# ---------------------------------------------------------------------------
# Admin endpoints
# ---------------------------------------------------------------------------
@api.get("/admin/growers")
async def admin_list_growers(admin: dict = Depends(require_admin), q: Optional[str] = None, status: Optional[str] = None):
    matched_user_ids: Optional[set] = None
    user_query = {"role": "grower"}
    if q:
        ql = q.strip()
        user_query["$or"] = [
            {"email": {"$regex": ql, "$options": "i"}},
            {"name": {"$regex": ql, "$options": "i"}},
            {"farm_name": {"$regex": ql, "$options": "i"}},
            {"region": {"$regex": ql, "$options": "i"}},
        ]
        # Also search inside application data so admin can find by town, address, vision, etc.
        app_q = {"$or": [
            {"data.full_legal_name": {"$regex": ql, "$options": "i"}},
            {"data.farm_name": {"$regex": ql, "$options": "i"}},
            {"data.town_city": {"$regex": ql, "$options": "i"}},
            {"data.region": {"$regex": ql, "$options": "i"}},
            {"data.address_line": {"$regex": ql, "$options": "i"}},
            {"data.postcode": {"$regex": ql, "$options": "i"}},
            {"data.phone": {"$regex": ql, "$options": "i"}},
            {"data.why_join": {"$regex": ql, "$options": "i"}},
            {"data.vision_statement": {"$regex": ql, "$options": "i"}},
            {"data.unique_strengths": {"$regex": ql, "$options": "i"}},
            {"data.scale_description": {"$regex": ql, "$options": "i"}},
            {"data.crops_grown": {"$regex": ql, "$options": "i"}},
            {"data.current_outlets": {"$regex": ql, "$options": "i"}},
            {"data.references.name": {"$regex": ql, "$options": "i"}},
            {"data.references.role": {"$regex": ql, "$options": "i"}},
        ]}
        matching_apps = await db.applications.find(app_q, {"user_id": 1, "_id": 0}).to_list(length=2000)
        matched_user_ids = {a["user_id"] for a in matching_apps}
    growers_cur = db.users.find(user_query, {"_id": 0, "password_hash": 0})
    growers = await growers_cur.to_list(length=2000)
    if matched_user_ids is not None:
        # union: include both name/email/region hits AND application-content hits
        existing_ids = {g["id"] for g in growers}
        extra_ids = matched_user_ids - existing_ids
        if extra_ids:
            extra = await db.users.find({"id": {"$in": list(extra_ids)}, "role": "grower"}, {"_id": 0, "password_hash": 0}).to_list(length=2000)
            growers.extend(extra)
    result = []
    for g in growers:
        p = await db.progress.find_one({"user_id": g["id"]}, {"_id": 0}) or {}
        summary = _build_summary(p)
        a = await db.applications.find_one({"user_id": g["id"]}, {"_id": 0}) or {}
        # derive lifecycle stage
        app_status = a.get("status") if a else None
        if app_status == "active":
            stage = "active"
        elif app_status == "approved":
            stage = "approved"
        elif app_status in ("submitted", "under_review", "more_info_requested"):
            stage = "applicant"
        elif summary.get("acknowledgement_completed"):
            stage = "ready_to_apply"
        elif summary.get("chapters_completed", 0) > 0:
            stage = "reading"
        else:
            stage = "registered"
        result.append({
            "user": user_public(g) | {"farm_name": g.get("farm_name", ""), "region": g.get("region", "")},
            "summary": summary,
            "application_status": app_status,
            "stage": stage,
            "score": (a.get("score") or {}).get("score") if a else None,
            "submitted_at": a.get("submitted_at") if a else None,
            "activated_at": a.get("activated_at") if a else None,
            "signatures_count": len(a.get("signatures") or []),
            "updated_at": p.get("updated_at") or g.get("created_at"),
        })
    if status:
        result = [r for r in result if r["stage"] == status]
    result.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return {"growers": result, "count": len(result)}


@api.get("/admin/growers/{user_id}")
async def admin_grower_detail(user_id: str, admin: dict = Depends(require_admin)):
    g = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    if not g:
        raise HTTPException(status_code=404, detail="Grower not found")
    p = await db.progress.find_one({"user_id": user_id}, {"_id": 0}) or {}
    a = await db.applications.find_one({"user_id": user_id}, {"_id": 0})
    return {
        "user": user_public(g) | {"farm_name": g.get("farm_name", ""), "region": g.get("region", "")},
        "progress": p,
        "summary": _build_summary(p),
        "application": _public_application(a) if a else None,
        "signature_status": _signature_status(a) if a else None,
    }


# ---- Console Overview ----------------------------------------------------
@api.get("/admin/overview")
async def admin_overview(admin: dict = Depends(require_admin)):
    growers_total = await db.users.count_documents({"role": "grower"})
    apps_cursor = db.applications.find({}, {"status": 1, "_id": 0})
    apps = await apps_cursor.to_list(length=2000)
    by_status = {}
    for a in apps:
        s = a.get("status", "draft")
        by_status[s] = by_status.get(s, 0) + 1
    waitlist_total = await db.waitlist.count_documents({})
    waitlist_invited = await db.waitlist.count_documents({"status": "invited"})
    waitlist_new = waitlist_total - waitlist_invited

    # Recent activity
    recent_apps = await db.applications.find({"submitted_at": {"$ne": None}}, {"_id": 0}).sort("submitted_at", -1).to_list(length=5)
    recent_waitlist = await db.waitlist.find({}, {"_id": 0}).sort("created_at", -1).to_list(length=5)
    recent_growers = await db.users.find({"role": "grower"}, {"_id": 0, "password_hash": 0}).sort("created_at", -1).to_list(length=5)

    # Decorate recent_apps with applicant name
    recent_app_rows = []
    for a in recent_apps:
        u = await db.users.find_one({"id": a["user_id"]}, {"_id": 0, "name": 1, "email": 1})
        recent_app_rows.append({
            "id": a["id"],
            "status": a["status"],
            "submitted_at": a.get("submitted_at"),
            "applicant_name": (u or {}).get("name", "·"),
            "applicant_email": (u or {}).get("email", ""),
            "farm_name": (a.get("data") or {}).get("farm_name", ""),
            "region": (a.get("data") or {}).get("region", ""),
            "score": (a.get("score") or {}).get("score"),
        })

    return {
        "growers": {
            "total": growers_total,
            "active": by_status.get("active", 0),
            "approved": by_status.get("approved", 0),
            "in_pipeline": by_status.get("submitted", 0) + by_status.get("under_review", 0) + by_status.get("more_info_requested", 0),
            "rejected": by_status.get("rejected", 0),
        },
        "applications": {
            "by_status": by_status,
            "total": sum(by_status.values()),
        },
        "subscribers": {
            "waitlist_total": waitlist_total,
            "waitlist_new": waitlist_new,
            "invited": waitlist_invited,
        },
        "recent_applications": recent_app_rows,
        "recent_waitlist": recent_waitlist,
        "recent_growers": [user_public(g) for g in recent_growers],
    }


class WaitlistStatusIn(BaseModel):
    status: Literal["new", "invited", "subscribed", "declined"]


class InviteGrowerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    farm_name: Optional[str] = ""
    region: Optional[str] = ""


def _generate_temp_password() -> str:
    import secrets
    import string
    # Memorable but secure: 3 syllables + 2 digits + symbol
    alpha = string.ascii_letters
    body = "".join(secrets.choice(alpha) for _ in range(8))
    return f"Bloom-{body}{secrets.randbelow(90) + 10}"


@api.post("/admin/growers")
async def admin_invite_grower(payload: InviteGrowerIn, admin: dict = Depends(require_admin)):
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    temp_password = _generate_temp_password()
    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(temp_password),
        "role": "grower",
        "farm_name": (payload.farm_name or "").strip(),
        "region": (payload.region or "").strip(),
        "created_at": utcnow_iso(),
        "invited_by": admin["id"],
        "invited_at": utcnow_iso(),
        "must_change_password": True,
    }
    await db.users.insert_one(user_doc)
    await db.progress.insert_one({
        "user_id": user_doc["id"],
        "chapters": {},
        "documents": {},
        "knowledge_check": None,
        "acknowledgement": None,
        "stage3_unlocked": False,
        "updated_at": utcnow_iso(),
    })
    return {
        "user": user_public(user_doc) | {"farm_name": user_doc["farm_name"], "region": user_doc["region"]},
        "temp_password": temp_password,
    }


# ---- Manual grower entry (Phase E - M1) ----------------------------------
class ManualGrowerApplicationIn(BaseModel):
    """Admin submits an application on a grower's behalf. Grower receives a
    sign-in link to review/complete the documents pack."""
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: Optional[str] = ""
    farm_name: Optional[str] = ""
    region: Optional[str] = ""
    town_city: Optional[str] = ""
    address_line: Optional[str] = ""
    postcode: Optional[str] = ""
    ownership: Optional[str] = ""
    years_growing: Optional[int] = 0
    dahlia_years: Optional[int] = 0
    growing_area_sqm: Optional[int] = 0
    target_subscribers: Optional[int] = 0
    weekly_capacity_boxes: Optional[int] = 0
    why_join: Optional[str] = ""
    vision_statement: Optional[str] = ""
    admin_notes: Optional[str] = ""


class ManualGrowerDirectIn(BaseModel):
    """Admin adds a grower directly into the Bloom Club, bypassing the
    application/documents flow. Used for known growers being onboarded by hand."""
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: Optional[str] = ""
    farm_name: str = Field(min_length=1, max_length=180)
    region: str = Field(min_length=1, max_length=80)
    town_city: Optional[str] = ""
    address_line: Optional[str] = ""
    postcode: Optional[str] = ""
    founding_grower: bool = False
    weekly_capacity_boxes: Optional[int] = 0
    payment_split_pct: Optional[int] = None
    start_date: Optional[str] = ""
    admin_notes: Optional[str] = ""


class ManualGrowerPreApprovedIn(BaseModel):
    """Admin adds a PRE-APPROVED grower. They skip the application wizard and
    review process, but still must read the documents and sign the Founding
    Grower agreement on first sign-in. Status sits at 'approved' until they
    finish signing, then auto-promotes to 'active'."""
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: Optional[str] = ""
    farm_name: str = Field(min_length=1, max_length=180)
    region: str = Field(min_length=1, max_length=80)
    town_city: Optional[str] = ""
    address_line: Optional[str] = ""
    postcode: Optional[str] = ""
    founding_grower: bool = False
    weekly_capacity_boxes: Optional[int] = 0
    payment_split_pct: Optional[int] = None
    start_date: Optional[str] = ""
    admin_notes: Optional[str] = ""


@api.post("/admin/growers/manual-application")
async def admin_manual_grower_application(payload: ManualGrowerApplicationIn, admin: dict = Depends(require_admin)):
    """Create a grower account + pre-filled application on the grower's behalf.
    Status: draft + created_by_admin flag. Grower can sign in, finish the doc
    pack, and submit. Pipeline status surfaces as
    'Application Created by Admin > Awaiting Grower Review > Documents Pending > Approved > Active Grower'.
    """
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    temp_password = _generate_temp_password()
    now = utcnow_iso()
    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(temp_password),
        "role": "grower",
        "phone": (payload.phone or "").strip(),
        "farm_name": (payload.farm_name or "").strip(),
        "region": (payload.region or "").strip(),
        "created_at": now,
        "invited_by": admin["id"],
        "invited_at": now,
        "must_change_password": True,
        "created_by_admin": True,
    }
    await db.users.insert_one(user_doc)

    # Prefill ApplicationData with the admin-supplied fields. Anything not
    # provided stays at the ApplicationData() defaults so the wizard renders.
    prefill = ApplicationData(
        full_legal_name=payload.name.strip(),
        phone=(payload.phone or "").strip(),
        farm_name=(payload.farm_name or "").strip(),
        address_line=(payload.address_line or "").strip(),
        town_city=(payload.town_city or "").strip(),
        region=(payload.region or "").strip(),
        postcode=(payload.postcode or "").strip(),
        ownership=payload.ownership or None,
        years_growing=payload.years_growing or 0,
        dahlia_years=payload.dahlia_years or 0,
        growing_area_sqm=payload.growing_area_sqm or 0,
        target_subscribers=payload.target_subscribers or 0,
        weekly_capacity_boxes=payload.weekly_capacity_boxes or 0,
        why_join=payload.why_join or "",
        vision_statement=payload.vision_statement or "",
    ).model_dump()

    app_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_doc["id"],
        "status": "draft",
        "data": prefill,
        "score": None,
        "review_notes": payload.admin_notes or "",
        "decision_at": None,
        "decided_by": None,
        "created_at": now,
        "updated_at": now,
        "submitted_at": None,
        "created_by_admin": True,
        "admin_creator_id": admin["id"],
    }
    await db.applications.insert_one(dict(app_doc))

    # Stage 3 is unlocked so the grower can immediately see + finish their app
    # when they sign in (admin has effectively walked them through Stages 1-2).
    await db.progress.insert_one({
        "user_id": user_doc["id"],
        "chapters": {},
        "documents": {},
        "knowledge_check": None,
        "acknowledgement": None,
        "stage3_unlocked": True,
        "unlocked_by_admin": admin["id"],
        "unlocked_at": now,
        "updated_at": now,
    })

    return {
        "user": user_public(user_doc) | {"farm_name": user_doc["farm_name"], "region": user_doc["region"]},
        "temp_password": temp_password,
        "application_id": app_doc["id"],
        "status": "created_by_admin",
    }


@api.post("/admin/growers/manual-direct")
async def admin_manual_grower_direct(payload: ManualGrowerDirectIn, admin: dict = Depends(require_admin)):
    """Bypass the application flow entirely. Creates the user, an
    activated application, a grower_profile shell, and unlocks portal access.
    """
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    temp_password = _generate_temp_password()
    now = utcnow_iso()
    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(temp_password),
        "role": "grower",
        "phone": (payload.phone or "").strip(),
        "farm_name": payload.farm_name.strip(),
        "region": payload.region.strip(),
        "founding_grower": bool(payload.founding_grower),
        "created_at": now,
        "invited_by": admin["id"],
        "invited_at": now,
        "must_change_password": True,
        "created_by_admin": True,
        "onboarding_path": "direct",
    }
    await db.users.insert_one(user_doc)

    prefill = ApplicationData(
        full_legal_name=payload.name.strip(),
        phone=(payload.phone or "").strip(),
        farm_name=payload.farm_name.strip(),
        address_line=(payload.address_line or "").strip(),
        town_city=(payload.town_city or "").strip(),
        region=payload.region.strip(),
        postcode=(payload.postcode or "").strip(),
        weekly_capacity_boxes=payload.weekly_capacity_boxes or 0,
    ).model_dump()

    # Application is immediately active. We still create it so the rest of the
    # admin tools (signatures, scoring, profile editor) keep working.
    app_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_doc["id"],
        "status": "active",
        "data": prefill,
        "score": None,
        "review_notes": payload.admin_notes or "",
        "decision_at": now,
        "decided_by": admin["id"],
        "created_at": now,
        "updated_at": now,
        "submitted_at": now,
        "activated_at": now,
        "created_by_admin": True,
        "admin_creator_id": admin["id"],
        "onboarding_path": "direct",
        "payment_split_pct": payload.payment_split_pct,
        "start_date": payload.start_date or "",
    }
    await db.applications.insert_one(dict(app_doc))

    # Seed a grower_profile shell so the public listing + profile editor work.
    profile_doc = {
        "id": str(uuid.uuid4()),
        "grower_id": user_doc["id"],
        "farm_name": payload.farm_name.strip(),
        "display_name": payload.name.strip(),
        "tagline": "",
        "story": "",
        "region": payload.region.strip(),
        "town_city": (payload.town_city or "").strip(),
        "hero_photo_url": "",
        "gallery_urls": [],
        "varieties": [],
        "instagram_handle": "",
        "website_url": "",
        "show_on_public_site": False,
        "founding_grower": bool(payload.founding_grower),
        "created_at": now,
        "updated_at": now,
    }
    await db.grower_profiles.insert_one(dict(profile_doc))

    await db.progress.insert_one({
        "user_id": user_doc["id"],
        "chapters": {},
        "documents": {},
        "knowledge_check": None,
        "acknowledgement": None,
        "stage3_unlocked": True,
        "unlocked_by_admin": admin["id"],
        "unlocked_at": now,
        "updated_at": now,
    })

    return {
        "user": user_public(user_doc) | {"farm_name": user_doc["farm_name"], "region": user_doc["region"]},
        "temp_password": temp_password,
        "application_id": app_doc["id"],
        "profile_id": profile_doc["id"],
        "status": "active_grower",
    }


@api.post("/admin/growers/manual-pre-approved")
async def admin_manual_grower_pre_approved(payload: ManualGrowerPreApprovedIn, admin: dict = Depends(require_admin)):
    """Create a pre-approved grower. They skip the application wizard but must
    read the documents and sign before becoming active. On first sign-in they
    land on Stage 3 (Sign & Activate). Signing the last required document flips
    their status from 'approved' to 'active' via the existing signature handler.
    """
    email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    temp_password = _generate_temp_password()
    now = utcnow_iso()
    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": email,
        "password_hash": hash_password(temp_password),
        "role": "grower",
        "phone": (payload.phone or "").strip(),
        "farm_name": payload.farm_name.strip(),
        "region": payload.region.strip(),
        "founding_grower": bool(payload.founding_grower),
        "created_at": now,
        "invited_by": admin["id"],
        "invited_at": now,
        "must_change_password": True,
        "created_by_admin": True,
        "onboarding_path": "pre_approved",
    }
    await db.users.insert_one(user_doc)

    prefill = ApplicationData(
        full_legal_name=payload.name.strip(),
        phone=(payload.phone or "").strip(),
        farm_name=payload.farm_name.strip(),
        address_line=(payload.address_line or "").strip(),
        town_city=(payload.town_city or "").strip(),
        region=payload.region.strip(),
        postcode=(payload.postcode or "").strip(),
        weekly_capacity_boxes=payload.weekly_capacity_boxes or 0,
    ).model_dump()

    # Status='approved' is the magic state: existing /me/applications/sign endpoint
    # promotes to 'active' once all required signatures are collected.
    app_doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_doc["id"],
        "status": "approved",
        "data": prefill,
        "score": None,
        "review_notes": payload.admin_notes or "",
        "decision_at": now,
        "decided_by": admin["id"],
        "created_at": now,
        "updated_at": now,
        "submitted_at": now,
        "signatures": [],
        "created_by_admin": True,
        "admin_creator_id": admin["id"],
        "onboarding_path": "pre_approved",
        "payment_split_pct": payload.payment_split_pct,
        "start_date": payload.start_date or "",
    }
    await db.applications.insert_one(dict(app_doc))

    # Stage 3 unlocked so they can sign immediately. No public profile auto-created
    # - that happens via the existing profile editor flow.
    await db.progress.insert_one({
        "user_id": user_doc["id"],
        "chapters": {},
        "documents": {},
        "knowledge_check": None,
        "acknowledgement": None,
        "stage3_unlocked": True,
        "unlocked_by_admin": admin["id"],
        "unlocked_at": now,
        "updated_at": now,
    })

    return {
        "user": user_public(user_doc) | {"farm_name": user_doc["farm_name"], "region": user_doc["region"]},
        "temp_password": temp_password,
        "application_id": app_doc["id"],
        "status": "pre_approved",
    }


@api.post("/admin/growers/{user_id}/reset-password")
async def admin_reset_grower_password(user_id: str, admin: dict = Depends(require_admin)):
    g = await db.users.find_one({"id": user_id, "role": "grower"})
    if not g:
        raise HTTPException(status_code=404, detail="Grower not found")
    temp_password = _generate_temp_password()
    await db.users.update_one(
        {"id": user_id},
        {"$set": {
            "password_hash": hash_password(temp_password),
            "must_change_password": True,
            "password_reset_by": admin["id"],
            "password_reset_at": utcnow_iso(),
        }},
    )
    return {"temp_password": temp_password}


@api.post("/admin/growers/{user_id}/unlock-stage3")
async def admin_unlock_stage3(user_id: str, admin: dict = Depends(require_admin)):
    """Admin shortcut: skip the prospectus / knowledge-check / acknowledgement
    and unlock Stage 3 (the application wizard) for a grower. Useful for testing."""
    g = await db.users.find_one({"id": user_id, "role": "grower"})
    if not g:
        raise HTTPException(status_code=404, detail="Grower not found")
    await db.progress.update_one(
        {"user_id": user_id},
        {"$set": {
            "stage3_unlocked": True,
            "unlocked_by_admin": admin["id"],
            "unlocked_at": utcnow_iso(),
            "updated_at": utcnow_iso(),
        }},
        upsert=True,
    )
    return {"ok": True, "stage3_unlocked": True}


@api.delete("/admin/growers/{user_id}")
async def admin_delete_grower(user_id: str, admin: dict = Depends(require_admin)):
    """Hard delete: removes the grower, their progress, and any application/signatures.
    Cannot delete admin accounts."""
    g = await db.users.find_one({"id": user_id})
    if not g:
        raise HTTPException(status_code=404, detail="Grower not found")
    if g.get("role") == "admin":
        raise HTTPException(status_code=400, detail="Cannot delete an admin account from here.")
    await db.applications.delete_many({"user_id": user_id})
    await db.progress.delete_many({"user_id": user_id})
    await db.users.delete_one({"id": user_id})
    return {"ok": True, "deleted_user_id": user_id}


@api.delete("/admin/applications/{app_id}")
async def admin_delete_application(app_id: str, admin: dict = Depends(require_admin)):
    """Delete just the application (grower account is preserved so they can re-apply)."""
    a = await db.applications.find_one({"id": app_id})
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")
    await db.applications.delete_one({"id": app_id})
    return {"ok": True, "deleted_application_id": app_id}


# ---------------------------------------------------------------------------
# Media Library, Phase 1 (single-file upload, PNG transparency preserved)
# ---------------------------------------------------------------------------
MEDIA_CATEGORIES = [
    "status_lifecycle",
    "payments_billing",
    "capacity_availability",
    "communications",
    "portal_badges",
    "portal_navigation",
    "grower_operations",
    "console_system",
    "subscriber_rewards",
    "community_events",
    "utility_core",
    "website_graphics",
    "banners_hero",
    "territory_maps",
    "certificates",
    "promotional",
    "training",
    "seasonal_campaign",
    "other",
]


class MediaAssetIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str
    subcategory: Optional[str] = ""
    status_key: Optional[str] = "" # e.g. "grower.active", "delivery.packed"
    tags: List[str] = []
    description: Optional[str] = ""
    data_url: str # data:image/png;base64,..., frontend handles base64 encode
    file_name: Optional[str] = ""


class MediaAssetUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    status_key: Optional[str] = None
    tags: Optional[List[str]] = None
    description: Optional[str] = None
    archived: Optional[bool] = None


def _public_media(a: dict) -> dict:
    return {
        "id": a["id"],
        "name": a.get("name", ""),
        "category": a.get("category", "other"),
        "subcategory": a.get("subcategory", ""),
        "status_key": a.get("status_key", ""),
        "tags": a.get("tags", []),
        "description": a.get("description", ""),
        "data_url": a.get("data_url", ""),
        "file_name": a.get("file_name", ""),
        "mime": a.get("mime", "image/png"),
        "size": a.get("size", 0),
        "archived": a.get("archived", False),
        "version": a.get("version", 1),
        "created_at": a.get("created_at"),
        "updated_at": a.get("updated_at"),
    }


def _parse_data_url(data_url: str) -> tuple[str, int]:
    """Extract mime + approximate byte size from a data: URL."""
    mime = "image/png"
    size = 0
    if data_url.startswith("data:"):
        try:
            header, b64 = data_url.split(",", 1)
            if ";" in header:
                mime = header.split(":", 1)[1].split(";", 1)[0]
            # base64 length to bytes is ~ len*3/4
            size = int(len(b64) * 3 / 4)
        except Exception:
            pass
    return mime, size


@api.get("/admin/media")
async def admin_list_media(
    admin: dict = Depends(require_admin),
    q: Optional[str] = None,
    category: Optional[str] = None,
    archived: Optional[bool] = False,
):
    query: dict = {}
    if not archived:
        query["archived"] = {"$ne": True}
    else:
        query["archived"] = True
    if category:
        query["category"] = category
    if q:
        ql = q.strip()
        query["$or"] = [
            {"name": {"$regex": ql, "$options": "i"}},
            {"file_name": {"$regex": ql, "$options": "i"}},
            {"subcategory": {"$regex": ql, "$options": "i"}},
            {"status_key": {"$regex": ql, "$options": "i"}},
            {"tags": {"$regex": ql, "$options": "i"}},
            {"description": {"$regex": ql, "$options": "i"}},
        ]
    cur = db.media_assets.find(query, {"_id": 0}).sort("created_at", -1)
    items = await cur.to_list(length=5000)
    return {
        "assets": [_public_media(a) for a in items],
        "count": len(items),
        "categories": MEDIA_CATEGORIES,
    }


@api.get("/admin/media/categories")
async def admin_media_categories(admin: dict = Depends(require_admin)):
    """Return the canonical category list + live counts."""
    pipeline = [{"$group": {"_id": "$category", "count": {"$sum": 1}}}]
    counts_raw = await db.media_assets.aggregate(pipeline).to_list(length=200)
    counts = {c["_id"]: c["count"] for c in counts_raw if c["_id"]}
    return {
        "categories": [{"id": c, "count": counts.get(c, 0)} for c in MEDIA_CATEGORIES],
    }


@api.post("/admin/media")
async def admin_upload_media(payload: MediaAssetIn, admin: dict = Depends(require_admin)):
    if payload.category not in MEDIA_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Unknown category. Must be one of {MEDIA_CATEGORIES}")
    if not payload.data_url.startswith("data:"):
        raise HTTPException(status_code=400, detail="data_url must be a data: URL with base64-encoded image")
    mime, size = _parse_data_url(payload.data_url)
    if size > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Single asset must be 5MB or smaller.")
    now = utcnow_iso()
    asset = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "category": payload.category,
        "subcategory": (payload.subcategory or "").strip(),
        "status_key": (payload.status_key or "").strip(),
        "tags": [t.strip() for t in (payload.tags or []) if t.strip()],
        "description": (payload.description or "").strip(),
        "data_url": payload.data_url,
        "file_name": (payload.file_name or "").strip(),
        "mime": mime,
        "size": size,
        "archived": False,
        "version": 1,
        "uploaded_by": admin["id"],
        "created_at": now,
        "updated_at": now,
    }
    await db.media_assets.insert_one(dict(asset))
    return {"asset": _public_media(asset)}


@api.patch("/admin/media/{asset_id}")
async def admin_update_media(asset_id: str, payload: MediaAssetUpdate, admin: dict = Depends(require_admin)):
    update_fields = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    if "category" in update_fields and update_fields["category"] not in MEDIA_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category")
    if "tags" in update_fields:
        update_fields["tags"] = [t.strip() for t in update_fields["tags"] if t.strip()]
    if not update_fields:
        raise HTTPException(status_code=400, detail="No fields to update")
    update_fields["updated_at"] = utcnow_iso()
    res = await db.media_assets.update_one({"id": asset_id}, {"$set": update_fields})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Asset not found")
    a = await db.media_assets.find_one({"id": asset_id}, {"_id": 0})
    return {"asset": _public_media(a)}


class MediaReplaceIn(BaseModel):
    data_url: str
    file_name: Optional[str] = ""


@api.post("/admin/media/{asset_id}/replace")
async def admin_replace_media(asset_id: str, payload: MediaReplaceIn, admin: dict = Depends(require_admin)):
    a = await db.media_assets.find_one({"id": asset_id})
    if not a:
        raise HTTPException(status_code=404, detail="Asset not found")
    if not payload.data_url.startswith("data:"):
        raise HTTPException(status_code=400, detail="data_url must be a data: URL")
    mime, size = _parse_data_url(payload.data_url)
    if size > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Single asset must be 5MB or smaller.")
    now = utcnow_iso()
    await db.media_assets.update_one(
        {"id": asset_id},
        {"$set": {
            "data_url": payload.data_url,
            "mime": mime,
            "size": size,
            "file_name": payload.file_name or a.get("file_name", ""),
            "version": (a.get("version") or 1) + 1,
            "updated_at": now,
        }},
    )
    new = await db.media_assets.find_one({"id": asset_id}, {"_id": 0})
    return {"asset": _public_media(new)}


@api.delete("/admin/media/{asset_id}")
async def admin_delete_media(asset_id: str, admin: dict = Depends(require_admin)):
    res = await db.media_assets.delete_one({"id": asset_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Asset not found")
    return {"ok": True}


# Public read endpoint: status icon registry by status_key
@api.get("/status-icons")
async def public_status_icons():
    """Return a key -> data_url map for status icons, for use across the platform."""
    cur = db.media_assets.find({"status_key": {"$ne": ""}, "archived": {"$ne": True}}, {"_id": 0, "status_key": 1, "data_url": 1, "name": 1})
    items = await cur.to_list(length=2000)
    return {"icons": {a["status_key"]: {"url": a["data_url"], "name": a.get("name", "")} for a in items if a.get("status_key")}}


@api.get("/media/by-category/{category}")
async def public_media_by_category(category: str):
    """Public read of non-archived media in a category. Used by Sticker Grid components."""
    if category not in MEDIA_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown category")
    cur = db.media_assets.find(
        {"category": category, "archived": {"$ne": True}},
        {"_id": 0, "id": 1, "name": 1, "data_url": 1, "status_key": 1, "subcategory": 1, "tags": 1},
    ).sort("name", 1)
    items = await cur.to_list(length=500)
    return {"category": category, "assets": items}


class ZipImportIn(BaseModel):
    data_url: str # data:application/zip;base64,...
    default_category: str = "other"


@api.post("/admin/media/zip-import")
async def admin_zip_import(payload: ZipImportIn, admin: dict = Depends(require_admin)):
    """Drop a ZIP of PNGs. Each file becomes a media_asset.

    Filename convention (any of):
      category__statuskey__display name.png (e.g. status_lifecycle__grower.active__Active Grower.png)
      category__display name.png (no status_key)
      display name.png (uses default_category)

    Subfolders inside the zip are treated as category overrides.
    """
    import base64
    import io
    import zipfile

    if payload.default_category not in MEDIA_CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown default_category")
    if not payload.data_url.startswith("data:"):
        raise HTTPException(status_code=400, detail="data_url must be a data: URL")
    try:
        b64 = payload.data_url.split(",", 1)[1]
        raw = base64.b64decode(b64)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not decode zip payload")

    if len(raw) > 50 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Zip must be 50MB or smaller.")

    created = []
    skipped = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = info.filename
                lower = name.lower()
                if not (lower.endswith(".png") or lower.endswith(".jpg") or lower.endswith(".jpeg") or lower.endswith(".webp")):
                    skipped.append({"file": name, "reason": "not an image"})
                    continue
                if info.file_size > 5 * 1024 * 1024:
                    skipped.append({"file": name, "reason": "too large (>5MB)"})
                    continue
                # category = subfolder if it matches a known category, else parsed from filename
                parts = name.replace("\\", "/").split("/")
                category = payload.default_category
                if len(parts) > 1 and parts[0] in MEDIA_CATEGORIES:
                    category = parts[0]
                base = parts[-1].rsplit(".", 1)[0]
                # filename convention: category__statuskey__name OR category__name OR name
                segs = base.split("__")
                status_key = ""
                display_name = base.replace("_", " ").replace("-", " ").strip()
                if len(segs) == 3 and segs[0] in MEDIA_CATEGORIES:
                    category = segs[0]
                    status_key = segs[1].strip()
                    display_name = segs[2].replace("_", " ").replace("-", " ").strip()
                elif len(segs) == 2 and segs[0] in MEDIA_CATEGORIES:
                    category = segs[0]
                    display_name = segs[1].replace("_", " ").replace("-", " ").strip()
                elif len(segs) >= 2 and "." in segs[0]:
                    # name starts with a status key like grower.active__Active Grower.png
                    status_key = segs[0].strip()
                    display_name = "__".join(segs[1:]).replace("_", " ").replace("-", " ").strip()

                # mime guess
                ext = lower.rsplit(".", 1)[-1]
                mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(ext, "image/png")
                with z.open(info) as fh:
                    file_bytes = fh.read()
                data_url = f"data:{mime};base64,{base64.b64encode(file_bytes).decode('ascii')}"

                now = utcnow_iso()
                asset = {
                    "id": str(uuid.uuid4()),
                    "name": display_name or base,
                    "category": category,
                    "subcategory": "",
                    "status_key": status_key,
                    "tags": [],
                    "description": "",
                    "data_url": data_url,
                    "file_name": parts[-1],
                    "mime": mime,
                    "size": info.file_size,
                    "archived": False,
                    "version": 1,
                    "uploaded_by": admin["id"],
                    "imported_from_zip": True,
                    "created_at": now,
                    "updated_at": now,
                }
                await db.media_assets.insert_one(dict(asset))
                created.append({"id": asset["id"], "name": asset["name"], "category": category, "status_key": status_key})
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="Could not open the zip file")

    return {"created": created, "created_count": len(created), "skipped": skipped, "skipped_count": len(skipped)}


@api.post("/admin/waitlist/{entry_id}/status")
async def admin_waitlist_status(entry_id: str, payload: WaitlistStatusIn, admin: dict = Depends(require_admin)):
    res = await db.waitlist.update_one(
        {"id": entry_id},
        {"$set": {"status": payload.status, "status_updated_at": utcnow_iso()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Waitlist entry not found")
    entry = await db.waitlist.find_one({"id": entry_id}, {"_id": 0})
    return {"entry": entry}


@api.delete("/admin/waitlist/{entry_id}")
async def admin_waitlist_delete(entry_id: str, admin: dict = Depends(require_admin)):
    res = await db.waitlist.delete_one({"id": entry_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Waitlist entry not found")
    return {"ok": True}


# ---------------------------------------------------------------------------
# Stage 3, Grower Application
# ---------------------------------------------------------------------------
def _default_app(user_id: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "status": "draft",
        "data": ApplicationData().model_dump(),
        "score": None,
        "review_notes": "",
        "decision_at": None,
        "decided_by": None,
        "created_at": utcnow_iso(),
        "updated_at": utcnow_iso(),
        "submitted_at": None,
    }


async def _get_or_create_application(user_id: str) -> dict:
    a = await db.applications.find_one({"user_id": user_id}, {"_id": 0})
    if not a:
        a = _default_app(user_id)
        await db.applications.insert_one(dict(a))
    return a


def _public_application(a: dict) -> dict:
    return {
        "id": a["id"],
        "user_id": a["user_id"],
        "status": a["status"],
        "data": a.get("data") or {},
        "score": a.get("score"),
        "completion": required_field_status(a.get("data") or {}),
        "review_notes": a.get("review_notes", ""),
        "decision_at": a.get("decision_at"),
        "submitted_at": a.get("submitted_at"),
        "created_at": a.get("created_at"),
        "updated_at": a.get("updated_at"),
        "signatures": a.get("signatures", []),
        "activated_at": a.get("activated_at"),
        "created_by_admin": bool(a.get("created_by_admin")),
        "onboarding_path": a.get("onboarding_path") or ("admin_application" if a.get("created_by_admin") else "self_serve"),
    }


# ---- Legal documents that require signing -------------------------------
SIGNATURE_REQUIRED_DOCS = [
    "doc-leg-01", # Founding Grower Agreement (master)
    "doc-leg-02", # Terms & Conditions
    "doc-leg-03", # Privacy Policy
    "doc-leg-05", # Confidentiality Agreement
    "doc-leg-06", # Intellectual Property Agreement
    "doc-leg-07", # Code Of Conduct
    "doc-leg-10", # Health & Safety Acknowledgement
]
SIGNATURE_PRIMARY_DOC = "doc-leg-01"


def _document_by_id(doc_id: str) -> Optional[dict]:
    for d in all_documents():
        if d["id"] == doc_id:
            return d
    return None


def _document_hash(doc: dict) -> str:
    # Stable hash of document blocks so signed content is verifiable later.
    payload = json.dumps({"id": doc["id"], "title": doc["title"], "blocks": doc.get("blocks", [])}, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _client_ip(req: Request) -> str:
    fwd = req.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return req.client.host if req.client else "unknown"


def _signature_status(a: dict) -> dict:
    """Return required-docs progress + remaining list."""
    sigs = {s["document_id"]: s for s in (a.get("signatures") or [])}
    remaining = [doc_id for doc_id in SIGNATURE_REQUIRED_DOCS if doc_id not in sigs]
    return {
        "required": SIGNATURE_REQUIRED_DOCS,
        "primary": SIGNATURE_PRIMARY_DOC,
        "signed_count": sum(1 for d in SIGNATURE_REQUIRED_DOCS if d in sigs),
        "total": len(SIGNATURE_REQUIRED_DOCS),
        "complete": len(remaining) == 0,
        "primary_signed": SIGNATURE_PRIMARY_DOC in sigs,
    }


@api.get("/me/application")
async def get_my_application(user: dict = Depends(get_current_user)):
    p = await _get_progress(user["id"])
    if not p.get("stage3_unlocked"):
        raise HTTPException(status_code=403, detail="Complete Stage 2 (knowledge check + acknowledgement) to unlock the application.")
    a = await _get_or_create_application(user["id"])
    return {
        "application": _public_application(a),
        "signature_status": _signature_status(a),
    }


@api.post("/me/application/sign")
async def sign_document(payload: SignDocumentIn, request: Request, user: dict = Depends(get_current_user)):
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="You must confirm before signing.")
    if payload.document_id not in SIGNATURE_REQUIRED_DOCS:
        raise HTTPException(status_code=400, detail="That document is not part of the signature pack.")
    doc = _document_by_id(payload.document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    a = await db.applications.find_one({"user_id": user["id"]}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="No application on file.")
    if a["status"] not in ("approved", "active"):
        raise HTTPException(status_code=400, detail="Your application must be approved before you can sign documents.")

    sigs = a.get("signatures") or []
    if any(s["document_id"] == payload.document_id for s in sigs):
        raise HTTPException(status_code=400, detail="You have already signed this document.")

    sig = {
        "document_id": payload.document_id,
        "document_title": doc["title"],
        "document_hash": _document_hash(doc),
        "signed_name": payload.signed_name.strip(),
        "signed_at": utcnow_iso(),
        "ip": _client_ip(request),
        "user_agent": request.headers.get("user-agent", "")[:300],
    }
    sigs.append(sig)

    update = {"signatures": sigs, "updated_at": utcnow_iso()}
    # If all required docs are signed, move to active.
    sig_status = {**_signature_status({"signatures": sigs})}
    if sig_status["complete"] and a["status"] != "active":
        update["status"] = "active"
        update["activated_at"] = utcnow_iso()
    await db.applications.update_one({"user_id": user["id"]}, {"$set": update})
    a.update(update)
    return {
        "application": _public_application(a),
        "signature_status": _signature_status(a),
        "signature": sig,
    }


@api.put("/me/application")
async def save_my_application(payload: ApplicationSaveIn, user: dict = Depends(get_current_user)):
    p = await _get_progress(user["id"])
    if not p.get("stage3_unlocked"):
        raise HTTPException(status_code=403, detail="Stage 3 not unlocked.")
    a = await _get_or_create_application(user["id"])
    if a["status"] not in ("draft", "more_info_requested"):
        raise HTTPException(status_code=400, detail="Application is already submitted and cannot be edited.")
    new_data = payload.data.model_dump()
    await db.applications.update_one(
        {"user_id": user["id"]},
        {"$set": {
            "data": new_data,
            "updated_at": utcnow_iso(),
        }},
    )
    a["data"] = new_data
    a["updated_at"] = utcnow_iso()
    return {"application": _public_application(a)}


@api.post("/me/application/submit")
async def submit_my_application(user: dict = Depends(get_current_user)):
    p = await _get_progress(user["id"])
    if not p.get("stage3_unlocked"):
        raise HTTPException(status_code=403, detail="Stage 3 not unlocked.")
    a = await _get_or_create_application(user["id"])
    if a["status"] not in ("draft", "more_info_requested"):
        raise HTTPException(status_code=400, detail="Application already submitted.")
    data = a.get("data") or {}
    completion = required_field_status(data)
    if not completion["complete"]:
        raise HTTPException(status_code=400, detail={"message": "Application is incomplete", "missing": completion["missing"]})
    sc = score_application(data)
    now = utcnow_iso()
    await db.applications.update_one(
        {"user_id": user["id"]},
        {"$set": {
            "status": "submitted",
            "submitted_at": now,
            "score": sc,
            "updated_at": now,
        }},
    )
    a["status"] = "submitted"
    a["submitted_at"] = now
    a["score"] = sc
    a["updated_at"] = now
    return {"application": _public_application(a)}


# ---- Admin application endpoints -----------------------------------------
@api.get("/admin/applications")
async def admin_list_applications(admin: dict = Depends(require_admin), status: Optional[str] = None):
    query = {} if not status else {"status": status}
    apps_cur = db.applications.find(query, {"_id": 0})
    apps = await apps_cur.to_list(length=1000)
    out = []
    for a in apps:
        u = await db.users.find_one({"id": a["user_id"]}, {"_id": 0, "password_hash": 0})
        out.append({
            "application": _public_application(a),
            "user": (user_public(u) | {"farm_name": u.get("farm_name", ""), "region": u.get("region", "")}) if u else None,
        })
    out.sort(key=lambda x: x["application"].get("updated_at") or "", reverse=True)
    return {"applications": out}


@api.get("/admin/applications/{app_id}")
async def admin_application_detail(app_id: str, admin: dict = Depends(require_admin)):
    a = await db.applications.find_one({"id": app_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")
    u = await db.users.find_one({"id": a["user_id"]}, {"_id": 0, "password_hash": 0})
    return {
        "application": _public_application(a),
        "user": (user_public(u) | {"farm_name": u.get("farm_name", ""), "region": u.get("region", "")}) if u else None,
        "raw_score": a.get("score"),
        "signature_status": _signature_status(a),
    }


@api.post("/admin/applications/{app_id}/decision")
async def admin_application_decision(app_id: str, payload: ApplicationDecisionIn, admin: dict = Depends(require_admin)):
    a = await db.applications.find_one({"id": app_id}, {"_id": 0})
    if not a:
        raise HTTPException(status_code=404, detail="Application not found")
    if payload.status not in ("under_review", "more_info_requested", "approved", "rejected"):
        raise HTTPException(status_code=400, detail="Invalid status")
    now = utcnow_iso()
    update = {
        "status": payload.status,
        "review_notes": payload.notes or "",
        "decided_by": admin["id"],
        "updated_at": now,
    }
    if payload.status in ("approved", "rejected"):
        update["decision_at"] = now
    await db.applications.update_one({"id": app_id}, {"$set": update})
    a.update(update)
    return {"application": _public_application(a)}


# ---------------------------------------------------------------------------
# Public Bloom Club site endpoints
# ---------------------------------------------------------------------------
class WaitlistEntryIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    region: Optional[str] = ""
    postcode: Optional[str] = ""
    box_size: Optional[Literal["", "small", "medium", "large", "unsure"]] = ""
    frequency: Optional[Literal["", "weekly", "fortnightly", "monthly", "unsure"]] = ""
    notes: Optional[str] = ""


@api.post("/waitlist")
async def join_waitlist(payload: WaitlistEntryIn, request: Request):
    entry = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": payload.email.lower(),
        "region": (payload.region or "").strip(),
        "postcode": (payload.postcode or "").strip(),
        "box_size": payload.box_size or "",
        "frequency": payload.frequency or "",
        "notes": (payload.notes or "").strip(),
        "ip": _client_ip(request),
        "user_agent": request.headers.get("user-agent", "")[:300],
        "created_at": utcnow_iso(),
    }
    # If they're already on the list, just refresh the entry
    existing = await db.waitlist.find_one({"email": entry["email"]})
    if existing:
        await db.waitlist.update_one({"email": entry["email"]}, {"$set": {k: v for k, v in entry.items() if k not in ("id", "created_at")}})
    else:
        await db.waitlist.insert_one(dict(entry))
    return {"ok": True, "message": "You're on the list. We'll let you know the moment your area opens up."}


@api.get("/admin/waitlist")
async def admin_list_waitlist(admin: dict = Depends(require_admin)):
    cur = db.waitlist.find({}, {"_id": 0}).sort("created_at", -1)
    items = await cur.to_list(length=5000)
    return {"entries": items, "count": len(items)}


@api.get("/admin/waitlist/export.csv")
async def admin_export_waitlist(admin: dict = Depends(require_admin)):
    import csv
    import io
    cur = db.waitlist.find({}, {"_id": 0}).sort("created_at", -1)
    items = await cur.to_list(length=10000)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Name", "Email", "Region", "Postcode", "Box size", "Frequency", "Notes"])
    for it in items:
        writer.writerow([
            it.get("created_at", ""),
            it.get("name", ""),
            it.get("email", ""),
            it.get("region", ""),
            it.get("postcode", ""),
            it.get("box_size", ""),
            it.get("frequency", ""),
            it.get("notes", ""),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=bloom-club-waitlist.csv"},
    )


def _public_grower_card(app_doc: dict, user_doc: Optional[dict]) -> dict:
    d = app_doc.get("data") or {}
    photo = ((d.get("photos") or [])[:1] or [{}])[0].get("data_url", "")
    return {
        "id": app_doc["id"],
        "name": user_doc.get("name") if user_doc else "",
        "farm_name": d.get("farm_name", ""),
        "region": d.get("region", ""),
        "town_city": d.get("town_city", ""),
        "vision": d.get("vision_statement", ""),
        "why_join": d.get("why_join", "")[:280],
        "crops": d.get("crops_grown", [])[:6],
        "photo": photo,
        "activated_at": app_doc.get("activated_at"),
        "is_active": app_doc.get("status") == "active",
    }


@api.get("/public/growers")
async def public_growers():
    """Return ONLY growers whose admin has explicitly published their profile.
    A grower being approved or active is NOT enough — the admin must flip the
    publish toggle in the Grower Profile Editor for them to appear here.

    Note: `grower_profiles.grower_id` historically maps to either application.id
    OR users.id depending on the creation path (legacy admin GET-init vs the
    newer manual-direct/pre-approved flows). We match against both fields so
    every published profile surfaces regardless of which writer created it.
    """
    published_cur = db.grower_profiles.find(
        {"show_on_public_site": True},
        {"_id": 0, "grower_id": 1},
    )
    published_ids = [p["grower_id"] for p in await published_cur.to_list(length=500)]
    if not published_ids:
        return {"growers": [], "count": 0}
    cur = db.applications.find(
        {
            "$or": [
                {"user_id": {"$in": published_ids}},
                {"id": {"$in": published_ids}},
            ],
            "status": {"$in": ["approved", "active"]},
        },
        {"_id": 0},
    )
    items = await cur.to_list(length=500)
    out = []
    for a in items:
        u = await db.users.find_one({"id": a["user_id"]}, {"_id": 0, "password_hash": 0})
        out.append(_public_grower_card(a, u))
    # Active first, then approved; sort by activated/decision date desc
    out.sort(key=lambda g: (not g["is_active"], g.get("activated_at") or ""), reverse=False)
    return {"growers": out, "count": len(out)}


@api.get("/public/territories")
async def public_territories():
    """Aggregate active+approved growers per region for the territory map."""
    cur = db.applications.find({"status": {"$in": ["approved", "active"]}}, {"_id": 0})
    items = await cur.to_list(length=500)
    counts = {}
    for a in items:
        region = (a.get("data") or {}).get("region", "") or "Unassigned"
        if region not in counts:
            counts[region] = {"region": region, "growers": 0, "active": 0}
        counts[region]["growers"] += 1
        if a.get("status") == "active":
            counts[region]["active"] += 1
    # Also fetch waitlist demand per region
    waitlist_cur = db.waitlist.find({}, {"region": 1, "_id": 0})
    waitlist = await waitlist_cur.to_list(length=10000)
    waitlist_counts = {}
    for w in waitlist:
        r = (w.get("region") or "").strip() or "Unspecified"
        waitlist_counts[r] = waitlist_counts.get(r, 0) + 1
    # Merge
    all_regions = set(counts.keys()) | set(waitlist_counts.keys())
    rows = []
    for r in all_regions:
        c = counts.get(r, {"region": r, "growers": 0, "active": 0})
        rows.append({**c, "waitlist": waitlist_counts.get(r, 0)})
    rows.sort(key=lambda x: (-x["active"], -x["growers"], -x["waitlist"], x["region"]))
    return {"regions": rows, "total_growers": sum(c["growers"] for c in counts.values()), "total_waitlist": sum(waitlist_counts.values())}


# ---------------------------------------------------------------------------
# Public health
# ---------------------------------------------------------------------------
@api.get("/")
async def root():
    return {"app": "Bloom Club Prospectus Portal", "status": "ok"}


# Attach Phase B Subscription Engine routes BEFORE including the router
attach_subscriptions(api, db, require_admin, get_current_user, hash_password, create_access_token)

# Attach Phase E / M2 Territory management routes
from territories import attach_territories  # noqa: E402
attach_territories(api, db, require_admin)

# Attach Etchery Partnership scaffold (EP-1) - accepts etchery role or admin
from etchery import attach_etchery  # noqa: E402
attach_etchery(api, db, require_etchery_or_admin)

# Attach Site Content CMS (Phase N)
from site_content import attach_site_content  # noqa: E402
attach_site_content(api, db, require_admin)

# Attach Etchery Watering Blocks (E3) - etchery partner or admin
from watering_blocks import attach_watering_blocks  # noqa: E402
attach_watering_blocks(api, db, require_etchery_or_admin)

# Attach simple Area Map (public-facing map + admin toggles)
from area_map import attach_area_map  # noqa: E402
attach_area_map(api, db, require_admin)

# Attach Etchery Lab (team page with file uploads)
from etchery_lab import attach_etchery_lab  # noqa: E402
attach_etchery_lab(api, db, require_etchery_or_admin)

app.include_router(api)
# Note: must be before app.include_router

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Startup: seed admin & indexes
# ---------------------------------------------------------------------------
@app.on_event("startup")
async def on_startup():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.progress.create_index("user_id", unique=True)
    await db.applications.create_index("user_id", unique=True)
    await db.applications.create_index("id", unique=True)
    await db.applications.create_index("status")
    await db.waitlist.create_index("email", unique=True)
    await db.waitlist.create_index("created_at")
    await db.media_assets.create_index("id", unique=True)
    await db.media_assets.create_index("category")
    await db.media_assets.create_index("status_key")
    await db.media_assets.create_index("created_at")

    # Phase B, Subscription engine collections
    await db.seasons.create_index("id", unique=True)
    await db.subscription_plans.create_index("id", unique=True)
    await db.subscription_plans.create_index([("season_id", 1), ("size", 1), ("frequency", 1)])
    await db.subscriptions.create_index("id", unique=True)
    await db.subscriptions.create_index("subscriber_user_id")
    await db.subscriptions.create_index("plan_id")
    await db.subscriptions.create_index("status")
    await db.payment_transactions.create_index("id", unique=True)
    await db.payment_transactions.create_index("session_id", unique=True)
    await db.payment_transactions.create_index("status")
    await db.email_outbox.create_index("id", unique=True)
    await db.email_outbox.create_index("status")
    await db.email_outbox.create_index("created_at")
    await seed_default_season_and_plans(db)

    # Seed both the legacy and the club admin so the user can sign in
    # with either heritagebloomclub@gmail.com or the original admin email.
    club_admins = [
        (ADMIN_EMAIL.lower(), "Heritage Admin"),
        ("heritagebloomclub@gmail.com", "Bloom Club Admin"),
    ]
    for email, name in club_admins:
        existing = await db.users.find_one({"email": email})
        if not existing:
            admin_doc = {
                "id": str(uuid.uuid4()),
                "name": name,
                "email": email,
                "password_hash": hash_password(ADMIN_PASSWORD),
                "role": "admin",
                "created_at": utcnow_iso(),
            }
            await db.users.insert_one(admin_doc)
            logger.info(f"Seeded admin user: {email}")
        else:
            # keep password in sync with .env, ensure admin role
            if not verify_password(ADMIN_PASSWORD, existing["password_hash"]):
                await db.users.update_one(
                    {"email": email},
                    {"$set": {"password_hash": hash_password(ADMIN_PASSWORD), "role": "admin"}},
                )
                logger.info(f"Updated admin password for: {email}")
            elif existing.get("role") != "admin":
                await db.users.update_one({"email": email}, {"$set": {"role": "admin"}})

    # Seed the Etchery partner account (single shared login for Hannah at The Etchery & Co)
    etchery_email = os.environ.get("ETCHERY_EMAIL", "partner@theetcheryco.nz").lower()
    etchery_password = os.environ.get("ETCHERY_PASSWORD", "EtcheryBloom2026!")
    existing_etchery = await db.users.find_one({"email": etchery_email})
    if not existing_etchery:
        await db.users.insert_one({
            "id": str(uuid.uuid4()),
            "name": "The Etchery & Co",
            "email": etchery_email,
            "password_hash": hash_password(etchery_password),
            "role": "etchery",
            "created_at": utcnow_iso(),
        })
        logger.info(f"Seeded etchery partner user: {etchery_email}")
    else:
        if not verify_password(etchery_password, existing_etchery["password_hash"]):
            await db.users.update_one(
                {"email": etchery_email},
                {"$set": {"password_hash": hash_password(etchery_password), "role": "etchery"}},
            )
            logger.info(f"Updated etchery partner password: {etchery_email}")
        elif existing_etchery.get("role") != "etchery":
            await db.users.update_one({"email": etchery_email}, {"$set": {"role": "etchery"}})


@app.on_event("shutdown")
async def on_shutdown():
    client.close()
