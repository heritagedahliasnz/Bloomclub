from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

import os
import uuid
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
        "created_at": u.get("created_at"),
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
    return {"user": user_public(user), "access_token": access}


@api.post("/auth/logout")
async def logout(response: Response):
    clear_auth_cookies(response)
    return {"ok": True}


@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return {"user": user_public(user)}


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
async def admin_list_growers(admin: dict = Depends(require_admin)):
    growers_cur = db.users.find({"role": "grower"}, {"_id": 0, "password_hash": 0})
    growers = await growers_cur.to_list(length=1000)
    result = []
    for g in growers:
        p = await db.progress.find_one({"user_id": g["id"]}, {"_id": 0}) or {}
        summary = _build_summary(p)
        result.append({
            "user": user_public(g) | {"farm_name": g.get("farm_name", ""), "region": g.get("region", "")},
            "summary": summary,
            "updated_at": p.get("updated_at"),
        })
    # most recently updated first
    result.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    return {"growers": result}


@api.get("/admin/growers/{user_id}")
async def admin_grower_detail(user_id: str, admin: dict = Depends(require_admin)):
    g = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    if not g:
        raise HTTPException(status_code=404, detail="Grower not found")
    p = await db.progress.find_one({"user_id": user_id}, {"_id": 0}) or {}
    return {
        "user": user_public(g) | {"farm_name": g.get("farm_name", ""), "region": g.get("region", "")},
        "progress": p,
        "summary": _build_summary(p),
    }


# ---------------------------------------------------------------------------
# Public health
# ---------------------------------------------------------------------------
@api.get("/")
async def root():
    return {"app": "Bloom Club Prospectus Portal", "status": "ok"}


app.include_router(api)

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

    existing = await db.users.find_one({"email": ADMIN_EMAIL.lower()})
    if not existing:
        admin_doc = {
            "id": str(uuid.uuid4()),
            "name": "Heritage Admin",
            "email": ADMIN_EMAIL.lower(),
            "password_hash": hash_password(ADMIN_PASSWORD),
            "role": "admin",
            "created_at": utcnow_iso(),
        }
        await db.users.insert_one(admin_doc)
        logger.info(f"Seeded admin user: {ADMIN_EMAIL}")
    else:
        # keep password in sync with .env
        if not verify_password(ADMIN_PASSWORD, existing["password_hash"]):
            await db.users.update_one(
                {"email": ADMIN_EMAIL.lower()},
                {"$set": {"password_hash": hash_password(ADMIN_PASSWORD), "role": "admin"}},
            )
            logger.info(f"Updated admin password for: {ADMIN_EMAIL}")


@app.on_event("shutdown")
async def on_shutdown():
    client.close()
