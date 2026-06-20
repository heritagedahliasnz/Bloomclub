"""
Subscription engine: Seasons, Subscription Plans, Subscriptions, and Stripe checkout.

Mounted onto the main /api router by server.py via `attach_subscriptions(api, db, ...)`.
All Stripe pricing is server-controlled. The frontend only sends `plan_id` + `payment_mode`.
"""
from __future__ import annotations

import os
import uuid
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional, Literal, List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field

from emergentintegrations.payments.stripe.checkout import (
    StripeCheckout,
    CheckoutSessionRequest,
)

logger = logging.getLogger("bloom-subscriptions")

# Tier defaults (NZD) — placed centrally so admin Plan Editor can seed/reset
TIER_DEFAULTS = {
    "small": {"price_nzd": 65.0, "label": "Small"},
    "medium": {"price_nzd": 90.0, "label": "Medium"},
    "large": {"price_nzd": 120.0, "label": "Large"},
}

# Reference: number of deliveries by frequency × duration window
# Whole season = Jan + Feb + Mar (~13 weekly, 6 fortnightly, 3 monthly)
# Single month windows are roughly 4 weekly / 2 fortnightly / 1 monthly deliveries each.
DELIVERY_MATRIX = {
    "single":      {"weekly": 1,  "fortnightly": 1, "monthly": 1, "label": "Single delivery"},
    "january":     {"weekly": 4,  "fortnightly": 2, "monthly": 1, "label": "January only"},
    "february":    {"weekly": 4,  "fortnightly": 2, "monthly": 1, "label": "February only"},
    "march":       {"weekly": 5,  "fortnightly": 2, "monthly": 1, "label": "March only"},
    "full_season": {"weekly": 13, "fortnightly": 6, "monthly": 3, "label": "Whole season (Jan to Mar)"},
}

DURATION_DATE_RANGES = {
    # Reference start/end dates for the seeded 2027 season; admin can override by editing the season
    "single":      ("2027-01-01", "2027-01-01"),
    "january":     ("2027-01-01", "2027-01-31"),
    "february":    ("2027-02-01", "2027-02-28"),
    "march":       ("2027-03-01", "2027-03-31"),
    "full_season": ("2027-01-01", "2027-03-31"),
}

DEPOSIT_PCT = 0.25

DurationT = Literal["single", "january", "february", "march", "full_season"]


def _delivery_count(frequency: str, duration_mode: str) -> int:
    return DELIVERY_MATRIX[duration_mode][frequency]


def _compute_pricing(plan: dict, duration_mode: str) -> dict:
    count = _delivery_count(plan["frequency"], duration_mode)
    total = round(float(plan["price_nzd"]) * count, 2)
    return {
        "delivery_count": count,
        "total_value": total,
        "deposit_amount": round(total * DEPOSIT_PCT, 2),
        "duration_mode": duration_mode,
        "duration_label": DELIVERY_MATRIX[duration_mode]["label"],
    }


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Pydantic models (request/response)
# ---------------------------------------------------------------------------
SizeT = Literal["small", "medium", "large"]
FrequencyT = Literal["weekly", "fortnightly", "monthly"]
StatusT = Literal["active", "paused", "full", "waitlist_only", "closed"]


class SeasonIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    starts_on: str  # YYYY-MM-DD
    ends_on: str
    is_current: bool = False
    notes: Optional[str] = ""


class SeasonPatch(BaseModel):
    name: Optional[str] = None
    starts_on: Optional[str] = None
    ends_on: Optional[str] = None
    is_current: Optional[bool] = None
    notes: Optional[str] = None


class PlanIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: Optional[str] = ""
    size: SizeT
    frequency: FrequencyT
    price_nzd: float = Field(gt=0, lt=10000)
    season_id: str
    status: StatusT = "active"
    max_subscribers: Optional[int] = None
    delivery_radius_km: Optional[float] = None
    delivery_fee: Optional[float] = 0.0
    pickup_option: Optional[bool] = False
    courier_option: Optional[bool] = True
    free_delivery_threshold: Optional[float] = None
    sort_order: Optional[int] = 0
    tags: Optional[List[str]] = []


class PlanPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price_nzd: Optional[float] = None
    status: Optional[StatusT] = None
    max_subscribers: Optional[int] = None
    delivery_radius_km: Optional[float] = None
    delivery_fee: Optional[float] = None
    pickup_option: Optional[bool] = None
    courier_option: Optional[bool] = None
    free_delivery_threshold: Optional[float] = None
    sort_order: Optional[int] = None
    tags: Optional[List[str]] = None
    season_id: Optional[str] = None
    size: Optional[SizeT] = None
    frequency: Optional[FrequencyT] = None


class CheckoutIn(BaseModel):
    plan_id: str
    duration_mode: DurationT
    payment_mode: Literal["full", "deposit"]
    origin_url: str
    recipient_name: str = Field(min_length=1, max_length=120)
    recipient_email: EmailStr
    delivery_address: Optional[str] = ""
    delivery_suburb: Optional[str] = ""
    delivery_city: Optional[str] = ""
    delivery_postcode: Optional[str] = ""
    delivery_notes: Optional[str] = ""
    gift_message: Optional[str] = ""
    is_gift: Optional[bool] = False
    preferred_start_date: Optional[str] = ""  # YYYY-MM-DD


class SetPasswordIn(BaseModel):
    session_id: str
    password: str = Field(min_length=6, max_length=200)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _public_season(s: dict) -> dict:
    return {k: v for k, v in s.items() if k != "_id"}


def _public_plan(p: dict) -> dict:
    out = {k: v for k, v in p.items() if k != "_id"}
    # Provide a pricing breakdown for every available duration so the wizard can render options
    duration_options = []
    for mode in ("single", "january", "february", "march", "full_season"):
        pricing = _compute_pricing(p, mode)
        duration_options.append({
            "duration_mode": mode,
            "label": pricing["duration_label"],
            "delivery_count": pricing["delivery_count"],
            "total_value": pricing["total_value"],
            "deposit_amount": pricing["deposit_amount"],
        })
    out["duration_options"] = duration_options
    # Headline price = full-season total (the original "subscription value")
    out["headline_total"] = round(float(p["price_nzd"]) * DELIVERY_MATRIX["full_season"][p["frequency"]], 2)
    out["per_delivery"] = float(p["price_nzd"])
    return out


def _public_subscription(s: dict) -> dict:
    return {k: v for k, v in s.items() if k != "_id"}


def attach_subscriptions(api: APIRouter, db, require_admin, get_current_user, hash_password):
    """Mount subscription routes onto the main api router."""

    stripe_key = os.environ.get("STRIPE_API_KEY", "")

    def _stripe(host_url: str) -> StripeCheckout:
        # webhook_url is required only when handling webhooks; we pass the api root
        webhook_url = f"{host_url.rstrip('/')}/api/webhook/stripe"
        return StripeCheckout(api_key=stripe_key, webhook_url=webhook_url)

    # ---- Public: seasons + plans ----
    @api.get("/public/seasons/current")
    async def public_current_season():
        season = await db.seasons.find_one({"is_current": True}, {"_id": 0})
        if not season:
            # fall back to most recent season if no current flag set
            season = await db.seasons.find_one({}, {"_id": 0}, sort=[("starts_on", -1)])
        if not season:
            return {"season": None, "plans": []}
        plans_cur = db.subscription_plans.find(
            {"season_id": season["id"], "status": {"$in": ["active", "waitlist_only", "full"]}},
            {"_id": 0},
        ).sort([("sort_order", 1), ("size", 1)])
        plans_raw = await plans_cur.to_list(length=200)
        plans = []
        for p in plans_raw:
            sub_count = await db.subscriptions.count_documents(
                {"plan_id": p["id"], "status": {"$in": ["pending", "active", "paused"]}}
            )
            p["current_subscribers"] = sub_count
            if p.get("max_subscribers") and sub_count >= p["max_subscribers"] and p.get("status") == "active":
                p["status"] = "full"
            plans.append(_public_plan(p))
        return {"season": _public_season(season), "plans": plans}

    # ---- Checkout (public, creates user on success) ----
    @api.post("/checkout/subscription")
    async def create_subscription_checkout(payload: CheckoutIn, request: Request):
        plan = await db.subscription_plans.find_one({"id": payload.plan_id}, {"_id": 0})
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")
        if plan.get("status") in ("closed", "waitlist_only"):
            raise HTTPException(status_code=400, detail="This plan is not currently open for new subscribers")
        season = await db.seasons.find_one({"id": plan["season_id"]}, {"_id": 0})
        if not season:
            raise HTTPException(status_code=400, detail="Season missing for this plan")
        # capacity check
        if plan.get("max_subscribers") is not None:
            current = await db.subscriptions.count_documents(
                {"plan_id": plan["id"], "status": {"$in": ["pending", "active", "paused"]}}
            )
            if current >= plan["max_subscribers"]:
                raise HTTPException(status_code=400, detail="This plan is full. Please choose another tier or join the waitlist.")

        total_value = round(plan["price_nzd"] * _delivery_count(plan["frequency"], payload.duration_mode), 2)
        delivery_count = _delivery_count(plan["frequency"], payload.duration_mode)
        # Single deliveries can only be paid in full (no deposit option for $65–$120 single charge)
        effective_payment_mode = payload.payment_mode
        if payload.duration_mode == "single" and effective_payment_mode == "deposit":
            effective_payment_mode = "full"
        if effective_payment_mode == "full":
            charge_amount = total_value
            charge_type = "full"
        else:
            charge_amount = round(total_value * DEPOSIT_PCT, 2)
            charge_type = "deposit"

        # Compose URLs
        origin = payload.origin_url.rstrip("/")
        success_url = f"{origin}/checkout/return?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin}/subscribe?cancelled=1"

        # Build host_url for stripe webhook reference
        host_url = str(request.base_url).rstrip("/")
        stripe = _stripe(host_url)

        metadata = {
            "kind": "bloom_subscription",
            "plan_id": plan["id"],
            "plan_name": plan["name"],
            "season_id": season["id"],
            "season_name": season["name"],
            "payment_mode": effective_payment_mode,
            "duration_mode": payload.duration_mode,
            "delivery_count": str(delivery_count),
            "recipient_email": payload.recipient_email.lower(),
            "recipient_name": payload.recipient_name,
            "total_value": str(total_value),
            "charge_type": charge_type,
        }

        req = CheckoutSessionRequest(
            amount=charge_amount,
            currency="nzd",
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=metadata,
        )
        try:
            session = await stripe.create_checkout_session(req)
        except Exception as e:
            logger.exception("Stripe create_checkout_session failed")
            raise HTTPException(status_code=502, detail=f"Stripe error: {e}")

        # Persist payment transaction (initiated)
        tx = {
            "id": str(uuid.uuid4()),
            "session_id": session.session_id,
            "subscription_id": None,  # filled on success
            "plan_id": plan["id"],
            "season_id": season["id"],
            "duration_mode": payload.duration_mode,
            "delivery_count": delivery_count,
            "preferred_start_date": payload.preferred_start_date or "",
            "recipient_email": payload.recipient_email.lower(),
            "recipient_name": payload.recipient_name,
            "amount": charge_amount,
            "currency": "nzd",
            "type": charge_type,
            "status": "initiated",
            "metadata": metadata,
            "delivery": {
                "address": payload.delivery_address or "",
                "suburb": payload.delivery_suburb or "",
                "city": payload.delivery_city or "",
                "postcode": payload.delivery_postcode or "",
                "notes": payload.delivery_notes or "",
            },
            "is_gift": bool(payload.is_gift),
            "gift_message": payload.gift_message or "",
            "total_value": total_value,
            "created_at": _utcnow_iso(),
            "updated_at": _utcnow_iso(),
        }
        await db.payment_transactions.insert_one(dict(tx))
        return {"checkout_url": session.url, "session_id": session.session_id}

    async def _ensure_subscriber_user(email: str, name: str) -> dict:
        """Create or return a subscriber user. Returns the user doc."""
        existing = await db.users.find_one({"email": email})
        if existing:
            # Ensure role contains subscriber (preserve admin/grower if already set)
            if existing.get("role") not in ("admin",):
                # If they were a grower, keep grower role but tag subscriber via roles list
                roles = set(existing.get("roles") or [existing.get("role", "user")])
                roles.add("subscriber")
                await db.users.update_one(
                    {"id": existing["id"]},
                    {"$set": {"roles": sorted(roles), "role": existing.get("role") or "subscriber"}},
                )
            return existing
        # Brand new subscriber. Generate a setup token so they can set their own password.
        setup_token = secrets.token_urlsafe(32)
        temp_pw = secrets.token_urlsafe(16)
        user = {
            "id": str(uuid.uuid4()),
            "name": name or email.split("@")[0],
            "email": email,
            "password_hash": hash_password(temp_pw),
            "role": "subscriber",
            "roles": ["subscriber"],
            "setup_token": setup_token,
            "setup_token_expires_at": (datetime.now(timezone.utc).timestamp() + 60 * 60 * 24 * 14),
            "created_at": _utcnow_iso(),
        }
        await db.users.insert_one(dict(user))
        logger.info(f"Auto-created subscriber account: {email}")
        return user

    async def _activate_from_session(session_id: str, host_url: str) -> dict:
        """Idempotently activate subscription on first successful payment for this session."""
        tx = await db.payment_transactions.find_one({"session_id": session_id}, {"_id": 0})
        if not tx:
            raise HTTPException(status_code=404, detail="Session not found")

        # If already paid, just return current state
        if tx["status"] == "paid":
            sub = await db.subscriptions.find_one({"id": tx.get("subscription_id")}, {"_id": 0}) if tx.get("subscription_id") else None
            return {
                "payment_status": "paid",
                "transaction": _public_subscription(tx),
                "subscription": _public_subscription(sub) if sub else None,
                "account_email": tx.get("recipient_email"),
                "newly_created": False,
            }

        # Poll Stripe
        stripe = _stripe(host_url)
        try:
            status: CheckoutStatusResponse = await stripe.get_checkout_status(session_id)  # noqa: F821
        except Exception as e:
            logger.exception("Stripe get_checkout_status failed")
            raise HTTPException(status_code=502, detail=f"Stripe error: {e}")

        payment_status = getattr(status, "payment_status", None)
        session_status = getattr(status, "status", None)
        new_tx_status = tx["status"]
        if payment_status == "paid":
            new_tx_status = "paid"
        elif session_status == "expired":
            new_tx_status = "expired"
        elif session_status in ("complete", "open") and payment_status == "unpaid":
            new_tx_status = "initiated"

        await db.payment_transactions.update_one(
            {"session_id": session_id},
            {"$set": {"status": new_tx_status, "updated_at": _utcnow_iso(), "stripe_payment_status": payment_status, "stripe_session_status": session_status}},
        )

        if new_tx_status != "paid":
            return {
                "payment_status": payment_status or "pending",
                "session_status": session_status,
                "transaction": {"session_id": session_id, "status": new_tx_status},
                "subscription": None,
                "account_email": tx.get("recipient_email"),
                "newly_created": False,
            }

        # PAID — activate / create the subscription idempotently
        meta = tx.get("metadata") or {}
        plan = await db.subscription_plans.find_one({"id": tx["plan_id"]}, {"_id": 0})
        season = await db.seasons.find_one({"id": tx["season_id"]}, {"_id": 0})

        # Was a new user auto-created?
        existing_user = await db.users.find_one({"email": tx["recipient_email"]})
        newly_created = existing_user is None
        user = await _ensure_subscriber_user(tx["recipient_email"], tx["recipient_name"])

        # Create subscription if not already created for this session
        sub_id = tx.get("subscription_id")
        if not sub_id:
            duration_mode = tx.get("duration_mode") or meta.get("duration_mode", "full_season")
            dr_start, dr_end = DURATION_DATE_RANGES.get(duration_mode, (season["starts_on"], season["ends_on"]))
            sub = {
                "id": str(uuid.uuid4()),
                "subscriber_user_id": user["id"],
                "plan_id": plan["id"],
                "plan_name": plan["name"],
                "plan_size": plan["size"],
                "plan_frequency": plan["frequency"],
                "season_id": season["id"],
                "season_name": season["name"],
                "duration_mode": duration_mode,
                "duration_label": DELIVERY_MATRIX.get(duration_mode, {}).get("label", duration_mode),
                "start_date": tx.get("preferred_start_date") or dr_start,
                "end_date": dr_end,
                "delivery_count": tx.get("delivery_count") or _delivery_count(plan["frequency"], duration_mode),
                "total_value": tx["total_value"],
                "payment_mode": meta.get("payment_mode", "full"),
                "deposit_paid_at": _utcnow_iso() if tx["type"] == "deposit" else None,
                "balance_paid_at": _utcnow_iso() if tx["type"] == "full" else None,
                "balance_due": 0 if tx["type"] == "full" else round(tx["total_value"] - tx["amount"], 2),
                "status": "completed" if duration_mode == "single" else "active",
                "delivery": tx.get("delivery") or {},
                "is_gift": tx.get("is_gift", False),
                "gift_message": tx.get("gift_message", ""),
                "schedule": [],
                "grower_id": None,
                "created_at": _utcnow_iso(),
            }
            await db.subscriptions.insert_one(dict(sub))
            await db.payment_transactions.update_one(
                {"session_id": session_id},
                {"$set": {"subscription_id": sub["id"], "updated_at": _utcnow_iso()}},
            )
        else:
            sub = await db.subscriptions.find_one({"id": sub_id}, {"_id": 0})

        return {
            "payment_status": "paid",
            "transaction": {"session_id": session_id, "status": "paid", "amount": tx["amount"], "type": tx["type"]},
            "subscription": _public_subscription(sub),
            "account_email": tx["recipient_email"],
            "newly_created": newly_created,
            "needs_password_setup": bool(user.get("setup_token")),
        }

    @api.get("/checkout/status/{session_id}")
    async def checkout_status(session_id: str, request: Request):
        host_url = str(request.base_url).rstrip("/")
        # Re-import to avoid forward-ref issue on CheckoutStatusResponse type hint
        return await _activate_from_session(session_id, host_url)

    @api.post("/webhook/stripe")
    async def stripe_webhook(request: Request):
        body = await request.body()
        signature = request.headers.get("Stripe-Signature", "")
        host_url = str(request.base_url).rstrip("/")
        stripe = _stripe(host_url)
        try:
            webhook = await stripe.handle_webhook(body, signature)
        except Exception as e:
            logger.exception("Stripe webhook handling failed")
            raise HTTPException(status_code=400, detail=f"Webhook error: {e}")
        session_id = getattr(webhook, "session_id", None)
        if session_id:
            try:
                await _activate_from_session(session_id, host_url)
            except HTTPException:
                pass
        return {"received": True}

    # ---- Set password (for newly auto-created subscriber) ----
    @api.post("/checkout/set-password")
    async def set_subscriber_password(payload: SetPasswordIn):
        tx = await db.payment_transactions.find_one({"session_id": payload.session_id}, {"_id": 0})
        if not tx:
            raise HTTPException(status_code=404, detail="Session not found")
        if tx["status"] != "paid":
            raise HTTPException(status_code=400, detail="Payment not completed")
        user = await db.users.find_one({"email": tx["recipient_email"]}, {"_id": 0})
        if not user:
            raise HTTPException(status_code=404, detail="Account not found")
        if not user.get("setup_token"):
            raise HTTPException(status_code=400, detail="Password is already set for this account")
        await db.users.update_one(
            {"id": user["id"]},
            {"$set": {"password_hash": hash_password(payload.password)}, "$unset": {"setup_token": "", "setup_token_expires_at": ""}},
        )
        return {"ok": True, "email": tx["recipient_email"]}

    # ---- Admin: Seasons ----
    @api.get("/admin/seasons")
    async def list_seasons(admin: dict = Depends(require_admin)):
        cur = db.seasons.find({}, {"_id": 0}).sort([("starts_on", -1)])
        items = await cur.to_list(length=200)
        return {"seasons": items}

    @api.post("/admin/seasons")
    async def create_season(payload: SeasonIn, admin: dict = Depends(require_admin)):
        season = {
            "id": str(uuid.uuid4()),
            "name": payload.name,
            "starts_on": payload.starts_on,
            "ends_on": payload.ends_on,
            "is_current": bool(payload.is_current),
            "notes": payload.notes or "",
            "created_at": _utcnow_iso(),
        }
        if season["is_current"]:
            await db.seasons.update_many({}, {"$set": {"is_current": False}})
        await db.seasons.insert_one(dict(season))
        return _public_season(season)

    @api.patch("/admin/seasons/{season_id}")
    async def patch_season(season_id: str, payload: SeasonPatch, admin: dict = Depends(require_admin)):
        existing = await db.seasons.find_one({"id": season_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Season not found")
        update = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
        if update.get("is_current"):
            await db.seasons.update_many({"id": {"$ne": season_id}}, {"$set": {"is_current": False}})
        await db.seasons.update_one({"id": season_id}, {"$set": update})
        s = await db.seasons.find_one({"id": season_id}, {"_id": 0})
        return _public_season(s)

    @api.delete("/admin/seasons/{season_id}")
    async def delete_season(season_id: str, admin: dict = Depends(require_admin)):
        plan_count = await db.subscription_plans.count_documents({"season_id": season_id})
        if plan_count > 0:
            raise HTTPException(status_code=400, detail=f"Season has {plan_count} plan(s). Archive or delete those first.")
        await db.seasons.delete_one({"id": season_id})
        return {"ok": True}

    # ---- Admin: Subscription Plans ----
    @api.get("/admin/subscription-plans")
    async def list_plans(admin: dict = Depends(require_admin), season_id: Optional[str] = None):
        q = {}
        if season_id:
            q["season_id"] = season_id
        cur = db.subscription_plans.find(q, {"_id": 0}).sort([("sort_order", 1), ("size", 1), ("frequency", 1)])
        plans = await cur.to_list(length=500)
        for p in plans:
            p["current_subscribers"] = await db.subscriptions.count_documents(
                {"plan_id": p["id"], "status": {"$in": ["pending", "active", "paused"]}}
            )
            full = _compute_pricing(p, "full_season")
            p["total_value"] = full["total_value"]
            p["deposit_amount"] = full["deposit_amount"]
            p["delivery_count"] = full["delivery_count"]
            p["per_delivery"] = float(p["price_nzd"])
        return {"plans": plans}

    @api.post("/admin/subscription-plans")
    async def create_plan(payload: PlanIn, admin: dict = Depends(require_admin)):
        season = await db.seasons.find_one({"id": payload.season_id})
        if not season:
            raise HTTPException(status_code=400, detail="Season not found")
        plan = {
            "id": str(uuid.uuid4()),
            "name": payload.name,
            "description": payload.description or "",
            "size": payload.size,
            "frequency": payload.frequency,
            "price_nzd": float(payload.price_nzd),
            "season_id": payload.season_id,
            "status": payload.status,
            "max_subscribers": payload.max_subscribers,
            "delivery_radius_km": payload.delivery_radius_km,
            "delivery_fee": payload.delivery_fee or 0.0,
            "pickup_option": bool(payload.pickup_option),
            "courier_option": bool(payload.courier_option),
            "free_delivery_threshold": payload.free_delivery_threshold,
            "sort_order": payload.sort_order or 0,
            "tags": payload.tags or [],
            "created_at": _utcnow_iso(),
        }
        await db.subscription_plans.insert_one(dict(plan))
        return plan

    @api.patch("/admin/subscription-plans/{plan_id}")
    async def patch_plan(plan_id: str, payload: PlanPatch, admin: dict = Depends(require_admin)):
        existing = await db.subscription_plans.find_one({"id": plan_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Plan not found")
        update = {k: v for k, v in payload.model_dump(exclude_none=True).items()}
        await db.subscription_plans.update_one({"id": plan_id}, {"$set": update})
        p = await db.subscription_plans.find_one({"id": plan_id}, {"_id": 0})
        return p

    @api.delete("/admin/subscription-plans/{plan_id}")
    async def delete_plan(plan_id: str, admin: dict = Depends(require_admin)):
        active = await db.subscriptions.count_documents({"plan_id": plan_id, "status": {"$in": ["active", "paused", "pending"]}})
        if active > 0:
            raise HTTPException(status_code=400, detail=f"{active} active subscription(s) on this plan. Set status to 'closed' instead of deleting.")
        await db.subscription_plans.delete_one({"id": plan_id})
        return {"ok": True}

    @api.post("/admin/subscription-plans/{plan_id}/duplicate")
    async def duplicate_plan(plan_id: str, admin: dict = Depends(require_admin)):
        existing = await db.subscription_plans.find_one({"id": plan_id}, {"_id": 0})
        if not existing:
            raise HTTPException(status_code=404, detail="Plan not found")
        clone = dict(existing)
        clone["id"] = str(uuid.uuid4())
        clone["name"] = f"{existing['name']} (Copy)"
        clone["created_at"] = _utcnow_iso()
        await db.subscription_plans.insert_one(dict(clone))
        return clone

    # ---- Admin: Subscriptions list / reporting ----
    @api.get("/admin/subscriptions")
    async def list_subscriptions(admin: dict = Depends(require_admin), status: Optional[str] = None, season_id: Optional[str] = None):
        q = {}
        if status:
            q["status"] = status
        if season_id:
            q["season_id"] = season_id
        cur = db.subscriptions.find(q, {"_id": 0}).sort([("created_at", -1)])
        subs = await cur.to_list(length=2000)
        for s in subs:
            u = await db.users.find_one({"id": s.get("subscriber_user_id")}, {"_id": 0, "password_hash": 0, "setup_token": 0})
            s["subscriber_email"] = u.get("email") if u else None
            s["subscriber_name"] = u.get("name") if u else None
        return {"subscriptions": subs, "count": len(subs)}

    @api.get("/admin/subscriptions/report")
    async def subscriptions_report(admin: dict = Depends(require_admin), season_id: Optional[str] = None):
        q = {}
        if season_id:
            q["season_id"] = season_id
        cur = db.subscriptions.find(q, {"_id": 0})
        subs = await cur.to_list(length=10000)
        active = sum(1 for s in subs if s["status"] == "active")
        paused = sum(1 for s in subs if s["status"] == "paused")
        cancelled = sum(1 for s in subs if s["status"] == "cancelled")
        completed = sum(1 for s in subs if s["status"] == "completed")
        revenue_by_size = {"small": 0.0, "medium": 0.0, "large": 0.0}
        revenue_by_freq = {"weekly": 0.0, "fortnightly": 0.0, "monthly": 0.0}
        projected_revenue = 0.0
        for s in subs:
            if s["status"] in ("active", "paused", "completed"):
                projected_revenue += s.get("total_value", 0)
                if s.get("plan_size") in revenue_by_size:
                    revenue_by_size[s["plan_size"]] += s.get("total_value", 0)
                if s.get("plan_frequency") in revenue_by_freq:
                    revenue_by_freq[s["plan_frequency"]] += s.get("total_value", 0)
        return {
            "totals": {"active": active, "paused": paused, "cancelled": cancelled, "completed": completed, "all": len(subs)},
            "revenue_by_size": revenue_by_size,
            "revenue_by_frequency": revenue_by_freq,
            "projected_seasonal_revenue": round(projected_revenue, 2),
        }

    @api.post("/admin/subscriptions/{sub_id}/status")
    async def admin_subscription_status(sub_id: str, body: dict, admin: dict = Depends(require_admin)):
        new_status = body.get("status")
        if new_status not in ("active", "paused", "cancelled", "completed"):
            raise HTTPException(status_code=400, detail="Invalid status")
        existing = await db.subscriptions.find_one({"id": sub_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Subscription not found")
        await db.subscriptions.update_one({"id": sub_id}, {"$set": {"status": new_status}})
        return {"ok": True, "status": new_status}

    # ---- Subscriber: self-service ----
    @api.get("/me/subscriptions")
    async def my_subscriptions(user: dict = Depends(get_current_user)):
        cur = db.subscriptions.find({"subscriber_user_id": user["id"]}, {"_id": 0}).sort([("created_at", -1)])
        subs = await cur.to_list(length=100)
        return {"subscriptions": subs}

    @api.post("/me/subscriptions/{sub_id}/pause")
    async def pause_my_subscription(sub_id: str, user: dict = Depends(get_current_user)):
        sub = await db.subscriptions.find_one({"id": sub_id, "subscriber_user_id": user["id"]})
        if not sub:
            raise HTTPException(status_code=404, detail="Subscription not found")
        if sub["status"] != "active":
            raise HTTPException(status_code=400, detail="Only active subscriptions can be paused")
        await db.subscriptions.update_one({"id": sub_id}, {"$set": {"status": "paused"}})
        return {"ok": True}

    @api.post("/me/subscriptions/{sub_id}/resume")
    async def resume_my_subscription(sub_id: str, user: dict = Depends(get_current_user)):
        sub = await db.subscriptions.find_one({"id": sub_id, "subscriber_user_id": user["id"]})
        if not sub:
            raise HTTPException(status_code=404, detail="Subscription not found")
        if sub["status"] != "paused":
            raise HTTPException(status_code=400, detail="Only paused subscriptions can be resumed")
        await db.subscriptions.update_one({"id": sub_id}, {"$set": {"status": "active"}})
        return {"ok": True}

    @api.post("/me/subscriptions/{sub_id}/cancel")
    async def cancel_my_subscription(sub_id: str, user: dict = Depends(get_current_user)):
        sub = await db.subscriptions.find_one({"id": sub_id, "subscriber_user_id": user["id"]})
        if not sub:
            raise HTTPException(status_code=404, detail="Subscription not found")
        if sub["status"] in ("cancelled", "completed"):
            raise HTTPException(status_code=400, detail="Subscription is already finalised")
        await db.subscriptions.update_one({"id": sub_id}, {"$set": {"status": "cancelled"}})
        return {"ok": True}


async def seed_default_season_and_plans(db):
    """Seed Jan–Mar Bloom Box season and 9 default plans if collections are empty."""
    if await db.seasons.count_documents({}) > 0:
        return
    season = {
        "id": str(uuid.uuid4()),
        "name": "Bloom Box Season 2027",
        "starts_on": "2027-01-01",
        "ends_on": "2027-03-31",
        "is_current": True,
        "notes": "January through March - the Bloom Box season.",
        "created_at": _utcnow_iso(),
    }
    await db.seasons.insert_one(dict(season))
    plans = []
    sort_idx = 0
    for size_key, size_info in TIER_DEFAULTS.items():
        for freq in ("weekly", "fortnightly", "monthly"):
            sort_idx += 1
            plans.append({
                "id": str(uuid.uuid4()),
                "name": f"{size_info['label']} {freq.capitalize()}",
                "description": f"{size_info['label']} bouquet delivered {freq} through the Bloom Box season.",
                "size": size_key,
                "frequency": freq,
                "price_nzd": size_info["price_nzd"],
                "season_id": season["id"],
                "status": "active",
                "max_subscribers": None,
                "delivery_radius_km": None,
                "delivery_fee": 0.0,
                "pickup_option": True,
                "courier_option": True,
                "free_delivery_threshold": None,
                "sort_order": sort_idx,
                "tags": [],
                "created_at": _utcnow_iso(),
            })
    await db.subscription_plans.insert_many(plans)
    logger.info(f"Seeded default season + {len(plans)} subscription plans")
