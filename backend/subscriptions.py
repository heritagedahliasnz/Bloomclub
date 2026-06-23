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

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

from emergentintegrations.payments.stripe.checkout import (
    StripeCheckout,
    CheckoutSessionRequest,
)
# Stdlib imports used inside the photo-upload route (kept module-level for cold-start speed)
import io
from PIL import Image

logger = logging.getLogger("bloom-subscriptions")

# Tier defaults (NZD), placed centrally so admin Plan Editor can seed/reset
TIER_DEFAULTS = {
    "small": {"price_nzd": 65.0, "label": "Small"},
    "medium": {"price_nzd": 90.0, "label": "Medium"},
    "large": {"price_nzd": 120.0, "label": "Large"},
}

# Reference: number of deliveries by frequency × duration window
# Whole season = Jan + Feb + Mar (~13 weekly, 6 fortnightly, 3 monthly)
# Single month windows are roughly 4 weekly / 2 fortnightly / 1 monthly deliveries each.
DELIVERY_MATRIX = {
    "single": {"weekly": 1, "fortnightly": 1, "monthly": 1, "label": "Single delivery"},
    "january": {"weekly": 4, "fortnightly": 2, "monthly": 1, "label": "January only"},
    "february": {"weekly": 4, "fortnightly": 2, "monthly": 1, "label": "February only"},
    "march": {"weekly": 5, "fortnightly": 2, "monthly": 1, "label": "March only"},
    "full_season": {"weekly": 13, "fortnightly": 6, "monthly": 3, "label": "Whole season (Jan to Mar)"},
}

DURATION_DATE_RANGES = {
    # Reference start/end dates for the seeded 2027 season; admin can override by editing the season
    "single": ("2027-01-01", "2027-01-01"),
    "january": ("2027-01-01", "2027-01-31"),
    "february": ("2027-02-01", "2027-02-28"),
    "march": ("2027-03-01", "2027-03-31"),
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


async def _queue_email(db, to_email: str, template: str, data: dict):
    """Queue an outbound email for delivery once an email provider is wired up.
    Until then, rows accumulate in the email_outbox collection and admin can review
    them in the Console. The provider hook will pop and send these in batches.
    """
    doc = {
        "id": str(uuid.uuid4()),
        "to_email": to_email.lower(),
        "template": template,
        "data": data,
        "status": "queued",  # queued | sent | failed
        "attempts": 0,
        "created_at": _utcnow_iso(),
        "sent_at": None,
        "error": None,
    }
    try:
        await db.email_outbox.insert_one(doc)
    except Exception as e:
        logger.warning(f"Could not queue email ({template} -> {to_email}): {e}")


# ---------------------------------------------------------------------------
# Subscriber recognition / tenure system
# ---------------------------------------------------------------------------
TENURE_TIERS = [
    # threshold: minimum number of completed/active seasons
    {"min_seasons": 0, "badge": "badge.founding_member", "label": "Founding Member", "tagline": "Welcome to the club."},
    {"min_seasons": 2, "badge": "badge.loyal_subscriber", "label": "Loyal Subscriber", "tagline": "Two seasons strong."},
    {"min_seasons": 4, "badge": "badge.seasonal_supporter", "label": "Seasonal Supporter", "tagline": "Four bloom seasons and counting."},
    {"min_seasons": 6, "badge": "badge.community_pillar", "label": "Community Pillar", "tagline": "Holding the club steady."},
    {"min_seasons": 9, "badge": "badge.heritage_circle", "label": "Heritage Circle", "tagline": "Heritage Bloom Club royalty."},
]


async def _compute_subscriber_tenure(db, user: dict) -> dict:
    """Return current tenure badge based on lifetime subscription count.
    Counts subscriptions that are active, paused, or completed (cancelled don't count).

    Tenure is measured in unique SEASONS subscribed to, so a subscriber with two
    parallel subscriptions in the same season counts as 1 tenure unit. This rewards
    continuity over multiple bloom seasons rather than purchase volume.
    """
    subs_cur = db.subscriptions.find(
        {"subscriber_user_id": user["id"], "status": {"$in": ["active", "paused", "completed"]}},
        {"_id": 0, "season_id": 1},
    )
    subs = await subs_cur.to_list(length=200)
    # Count unique seasons (each subscription is one season's worth)
    season_count = len({s["season_id"] for s in subs if s.get("season_id")})
    current = TENURE_TIERS[0]
    next_tier = None
    for tier in TENURE_TIERS:
        if season_count >= tier["min_seasons"]:
            current = tier
    # Find next tier
    for tier in TENURE_TIERS:
        if tier["min_seasons"] > season_count:
            next_tier = tier
            break
    return {
        "season_count": season_count,
        "subscription_count": len(subs),
        "badge": current["badge"],
        "label": current["label"],
        "tagline": current["tagline"],
        "next_tier": (
            {
                "label": next_tier["label"],
                "badge": next_tier["badge"],
                "seasons_until": next_tier["min_seasons"] - season_count,
            }
            if next_tier else None
        ),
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
    starts_on: str # YYYY-MM-DD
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
    preferred_start_date: Optional[str] = "" # YYYY-MM-DD


class SetPasswordIn(BaseModel):
    session_id: str
    password: str = Field(min_length=6, max_length=200)


class ManualSubscriberIn(BaseModel):
    """Admin manually enrols a subscriber, bypassing Stripe checkout. The
    subscription is created in 'active' state. Payment is recorded as paid,
    pending, or comp (complimentary / gifted by admin)."""
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: Optional[str] = ""
    plan_id: str
    duration_mode: DurationT = "full_season"
    preferred_start_date: Optional[str] = ""
    assigned_grower_id: Optional[str] = ""
    delivery_address: Optional[str] = ""
    delivery_suburb: Optional[str] = ""
    delivery_city: Optional[str] = ""
    delivery_postcode: Optional[str] = ""
    delivery_notes: Optional[str] = ""
    is_gift: Optional[bool] = False
    gift_message: Optional[str] = ""
    payment_status: Literal["paid", "pending", "comp"] = "paid"
    admin_notes: Optional[str] = ""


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


def _public_payment(p: dict) -> dict:
    return {
        "id": p.get("id"),
        "session_id": p.get("session_id"),
        "subscription_id": p.get("subscription_id"),
        "amount": p.get("amount"),
        "currency": p.get("currency", "nzd"),
        "type": p.get("type"),  # full | deposit | balance
        "status": p.get("status"),  # initiated | paid | expired | failed
        "created_at": p.get("created_at"),
        "updated_at": p.get("updated_at"),
        "plan_id": p.get("plan_id"),
        "metadata": {
            k: v for k, v in (p.get("metadata") or {}).items()
            if k in ("plan_name", "duration_mode", "season_name", "payment_mode")
        },
    }


def _public_grower_card_for_subscriber(app_doc: dict, user_doc: Optional[dict]) -> dict:
    d = app_doc.get("data") or {}
    photo = ((d.get("photos") or [])[:1] or [{}])[0].get("data_url", "")
    return {
        "id": app_doc.get("id"),
        "name": (user_doc or {}).get("name", ""),
        "farm_name": d.get("farm_name", ""),
        "region": d.get("region", ""),
        "town_city": d.get("town_city", ""),
        "vision": d.get("vision_statement", ""),
        "photo": photo,
    }


def attach_subscriptions(api: APIRouter, db, require_admin, get_current_user, hash_password, create_access_token=None):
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
        # Single deliveries can only be paid in full (no deposit option for $65 to $120 single charge)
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
            "subscription_id": None, # filled on success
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
            status: CheckoutStatusResponse = await stripe.get_checkout_status(session_id) # noqa: F821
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

        # PAID, activate / create the subscription idempotently
        meta = tx.get("metadata") or {}
        plan = await db.subscription_plans.find_one({"id": tx["plan_id"]}, {"_id": 0})
        season = await db.seasons.find_one({"id": tx["season_id"]}, {"_id": 0})

        # Was a new user auto-created?
        existing_user = await db.users.find_one({"email": tx["recipient_email"]})
        newly_created = existing_user is None
        user = await _ensure_subscriber_user(tx["recipient_email"], tx["recipient_name"])

        # If this is a BALANCE payment for an existing subscription, just mark it paid
        if tx.get("type") == "balance" and tx.get("subscription_id"):
            await db.subscriptions.update_one(
                {"id": tx["subscription_id"]},
                {"$set": {"balance_due": 0, "balance_paid_at": _utcnow_iso()}},
            )
            sub = await db.subscriptions.find_one({"id": tx["subscription_id"]}, {"_id": 0})
            await _queue_email(db, tx["recipient_email"], "balance_paid", {
                "name": tx["recipient_name"],
                "amount": tx["amount"],
                "plan_name": sub.get("plan_name") if sub else "",
            })
            return {
                "payment_status": "paid",
                "transaction": {"session_id": session_id, "status": "paid", "amount": tx["amount"], "type": "balance"},
                "subscription": _public_subscription(sub) if sub else None,
                "account_email": tx["recipient_email"],
                "newly_created": False,
                "needs_password_setup": False,
            }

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
            # Queue welcome email (will fire when email provider is wired up)
            await _queue_email(db, tx["recipient_email"], "subscriber_welcome", {
                "name": tx["recipient_name"],
                "plan_name": plan["name"],
                "duration_label": sub["duration_label"],
                "delivery_count": sub["delivery_count"],
                "total_value": sub["total_value"],
                "season_name": season["name"],
                "needs_password_setup": bool(user.get("setup_token")),
                "session_id": session_id,
            })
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

    @api.post("/admin/subscribers/manual")
    async def admin_create_manual_subscriber(payload: ManualSubscriberIn, admin: dict = Depends(require_admin)):
        """Create a subscriber + active subscription without going through
        Stripe checkout. Used for hand-rolled onboarding, gifted subscriptions,
        and comp accounts."""
        plan = await db.subscription_plans.find_one({"id": payload.plan_id}, {"_id": 0})
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")
        season = await db.seasons.find_one({"id": plan["season_id"]}, {"_id": 0})
        if not season:
            raise HTTPException(status_code=400, detail="Season missing for this plan")

        if payload.assigned_grower_id:
            grower = await db.users.find_one({"id": payload.assigned_grower_id, "role": "grower"})
            if not grower:
                raise HTTPException(status_code=404, detail="Assigned grower not found")

        email = payload.email.lower().strip()
        user = await _ensure_subscriber_user(email, payload.name.strip())
        if (payload.phone or "").strip():
            await db.users.update_one({"id": user["id"]}, {"$set": {"phone": payload.phone.strip()}})

        delivery_count = _delivery_count(plan["frequency"], payload.duration_mode)
        total_value = round(plan["price_nzd"] * delivery_count, 2)
        dr_start, dr_end = DURATION_DATE_RANGES.get(payload.duration_mode, (season["starts_on"], season["ends_on"]))
        now = _utcnow_iso()

        if payload.payment_status == "paid":
            balance_due = 0
            balance_paid_at = now
            payment_mode = "full"
        elif payload.payment_status == "comp":
            balance_due = 0
            balance_paid_at = now
            payment_mode = "comp"
        else:  # pending
            balance_due = total_value
            balance_paid_at = None
            payment_mode = "pending"

        sub_doc = {
            "id": str(uuid.uuid4()),
            "subscriber_user_id": user["id"],
            "plan_id": plan["id"],
            "plan_name": plan["name"],
            "plan_size": plan["size"],
            "plan_frequency": plan["frequency"],
            "season_id": season["id"],
            "season_name": season["name"],
            "duration_mode": payload.duration_mode,
            "duration_label": DELIVERY_MATRIX.get(payload.duration_mode, {}).get("label", payload.duration_mode),
            "start_date": payload.preferred_start_date or dr_start,
            "end_date": dr_end,
            "delivery_count": delivery_count,
            "total_value": total_value,
            "payment_mode": payment_mode,
            "deposit_paid_at": None,
            "balance_paid_at": balance_paid_at,
            "balance_due": balance_due,
            "status": "active",
            "delivery": {
                "address": payload.delivery_address or "",
                "suburb": payload.delivery_suburb or "",
                "city": payload.delivery_city or "",
                "postcode": payload.delivery_postcode or "",
                "notes": payload.delivery_notes or "",
            },
            "is_gift": bool(payload.is_gift),
            "gift_message": payload.gift_message or "",
            "schedule": [],
            "grower_id": payload.assigned_grower_id or None,
            "created_at": now,
            "created_by_admin": True,
            "admin_creator_id": admin["id"],
            "admin_notes": payload.admin_notes or "",
        }
        await db.subscriptions.insert_one(dict(sub_doc))

        await _queue_email(db, email, "subscriber_admin_welcome", {
            "name": payload.name.strip(),
            "plan_name": plan["name"],
            "duration_label": sub_doc["duration_label"],
            "delivery_count": delivery_count,
            "season_name": season["name"],
            "payment_status": payload.payment_status,
            "is_gift": bool(payload.is_gift),
            "needs_password_setup": bool(user.get("setup_token")),
            "setup_token": user.get("setup_token"),
        })

        return {
            "subscription": _public_subscription(sub_doc),
            "user": {"id": user["id"], "name": user.get("name"), "email": user.get("email")},
            "setup_token": user.get("setup_token"),
            "newly_created_user": bool(user.get("setup_token")),
        }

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
        await db.subscriptions.update_one({"id": sub_id}, {"$set": {"status": "cancelled", "cancelled_at": _utcnow_iso(), "refund_review_required": True}})
        # Notify admin via email queue + put a row in the refund review queue
        await _queue_email(db, "heritagebloomclub@gmail.com", "subscription_cancelled_admin", {
            "subscriber_name": user.get("name"),
            "subscriber_email": user.get("email"),
            "plan_name": sub.get("plan_name"),
            "total_value": sub.get("total_value"),
            "balance_due": sub.get("balance_due", 0),
        })
        return {"ok": True}

    # ---- Phase C: Subscriber Portal endpoints ----
    @api.get("/me/dashboard")
    async def my_dashboard(user: dict = Depends(get_current_user)):
        """Aggregate everything a subscriber sees at a glance."""
        # Active or paused subscriptions
        cur = db.subscriptions.find({"subscriber_user_id": user["id"]}, {"_id": 0}).sort([("created_at", -1)])
        subs = await cur.to_list(length=20)
        active_sub = next((s for s in subs if s["status"] in ("active", "paused")), None) or (subs[0] if subs else None)
        balance_due = sum(s.get("balance_due", 0) for s in subs if s["status"] in ("active", "paused"))
        # Recent payments
        pay_cur = db.payment_transactions.find(
            {"recipient_email": user["email"].lower(), "status": "paid"},
            {"_id": 0},
        ).sort([("updated_at", -1)]).limit(5)
        recent_payments = await pay_cur.to_list(length=5)
        # Grower (if allocated)
        grower = None
        if active_sub and active_sub.get("grower_id"):
            grower_app = await db.applications.find_one({"id": active_sub["grower_id"]}, {"_id": 0})
            if grower_app:
                grower_user = await db.users.find_one({"id": grower_app["user_id"]}, {"_id": 0, "password_hash": 0})
                grower = _public_grower_card_for_subscriber(grower_app, grower_user)
        # Counts
        tenure = await _compute_subscriber_tenure(db, user)
        return {
            "user": {"id": user["id"], "name": user.get("name"), "email": user["email"]},
            "active_subscription": _public_subscription(active_sub) if active_sub else None,
            "subscription_count": len(subs),
            "balance_due_total": round(balance_due, 2),
            "recent_payments": [_public_payment(p) for p in recent_payments],
            "grower": grower,
            "tenure": tenure,
            "needs_password_setup": bool(user.get("setup_token")),
        }

    @api.get("/me/payments")
    async def my_payments(user: dict = Depends(get_current_user)):
        cur = db.payment_transactions.find(
            {"recipient_email": user["email"].lower()},
            {"_id": 0},
        ).sort([("created_at", -1)])
        items = await cur.to_list(length=200)
        return {"payments": [_public_payment(p) for p in items]}

    @api.get("/me/tenure")
    async def my_tenure(user: dict = Depends(get_current_user)):
        """Compute the subscriber's recognition badge based on subscription tenure."""
        tenure = await _compute_subscriber_tenure(db, user)
        return tenure

    @api.get("/me/grower/dashboard")
    async def my_grower_dashboard(user: dict = Depends(get_current_user)):
        """Aggregated dashboard for active growers."""
        # Support multi-role users (e.g. someone who is both a grower and subscriber)
        roles = set(user.get("roles") or [])
        roles.add(user.get("role") or "")
        if not (roles & {"grower", "admin"}):
            raise HTTPException(status_code=403, detail="Grower access only")
        app_doc = await db.applications.find_one({"user_id": user["id"]}, {"_id": 0})
        if not app_doc:
            raise HTTPException(status_code=404, detail="No application found, complete your application first")
        is_active = app_doc.get("status") == "active"

        # Count subscribers matched to this grower
        assigned_subs = await db.subscriptions.count_documents({"grower_id": app_doc["id"], "status": {"$in": ["active", "paused"]}})
        # Pending matches (subscriptions in this grower's region but not yet allocated) - Phase E
        data = app_doc.get("data") or {}
        region = data.get("region") or ""

        # Upcoming deliveries assigned to this grower (placeholder until Phase E)
        upcoming_count = 0  # TODO: pull from deliveries collection when allocation engine ships

        # Stem forecast & availability placeholders
        return {
            "user": {"id": user["id"], "name": user.get("name"), "email": user["email"]},
            "application": {
                "id": app_doc["id"],
                "status": app_doc.get("status"),
                "activated_at": app_doc.get("activated_at"),
                "application_number": app_doc.get("application_number"),
                "farm_name": data.get("farm_name", ""),
                "region": region,
                "town_city": data.get("town_city", ""),
                "vision": data.get("vision_statement", ""),
            },
            "is_active": is_active,
            "metrics": {
                "assigned_subscribers": assigned_subs,
                "upcoming_deliveries": upcoming_count,
                "season_name": "Bloom Box Season 2027",
            },
            "phase_e_coming_soon": [
                "stem_forecast", "allocation", "harvest_reports",
                "availability", "delivery_schedule", "earnings",
            ],
        }

    @api.post("/me/subscriptions/{sub_id}/balance-checkout")
    async def my_balance_checkout(sub_id: str, body: dict, request: Request, user: dict = Depends(get_current_user)):
        sub = await db.subscriptions.find_one({"id": sub_id, "subscriber_user_id": user["id"]})
        if not sub:
            raise HTTPException(status_code=404, detail="Subscription not found")
        if sub.get("balance_due", 0) <= 0:
            raise HTTPException(status_code=400, detail="No balance owing on this subscription")
        origin_url = (body.get("origin_url") or "").rstrip("/")
        if not origin_url:
            raise HTTPException(status_code=400, detail="origin_url required")

        success_url = f"{origin_url}/checkout/return?session_id={{CHECKOUT_SESSION_ID}}"
        cancel_url = f"{origin_url}/subscriber?balance_cancelled=1"
        host_url = str(request.base_url).rstrip("/")
        stripe = _stripe(host_url)

        metadata = {
            "kind": "bloom_balance_payment",
            "subscription_id": sub["id"],
            "plan_name": sub["plan_name"],
            "season_id": sub["season_id"],
            "recipient_email": user["email"].lower(),
            "recipient_name": user.get("name", ""),
        }
        req = CheckoutSessionRequest(
            amount=float(sub["balance_due"]),
            currency="nzd",
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=metadata,
        )
        try:
            session = await stripe.create_checkout_session(req)
        except Exception as e:
            logger.exception("Stripe balance checkout failed")
            raise HTTPException(status_code=502, detail=f"Stripe error: {e}")

        tx = {
            "id": str(uuid.uuid4()),
            "session_id": session.session_id,
            "subscription_id": sub["id"],
            "plan_id": sub["plan_id"],
            "season_id": sub["season_id"],
            "duration_mode": sub.get("duration_mode"),
            "delivery_count": sub.get("delivery_count"),
            "recipient_email": user["email"].lower(),
            "recipient_name": user.get("name", ""),
            "amount": float(sub["balance_due"]),
            "currency": "nzd",
            "type": "balance",
            "status": "initiated",
            "metadata": metadata,
            "delivery": sub.get("delivery") or {},
            "is_gift": sub.get("is_gift", False),
            "gift_message": sub.get("gift_message", ""),
            "total_value": sub.get("total_value"),
            "created_at": _utcnow_iso(),
            "updated_at": _utcnow_iso(),
        }
        await db.payment_transactions.insert_one(dict(tx))
        return {"checkout_url": session.url, "session_id": session.session_id}

    @api.patch("/me/profile")
    async def update_my_profile(body: dict, user: dict = Depends(get_current_user)):
        allowed = {"name", "delivery_address", "delivery_suburb", "delivery_city", "delivery_postcode", "phone", "marketing_opt_in"}
        update = {k: v for k, v in body.items() if k in allowed and v is not None}
        if not update:
            raise HTTPException(status_code=400, detail="No valid fields to update")
        await db.users.update_one({"id": user["id"]}, {"$set": update})
        u = await db.users.find_one({"id": user["id"]}, {"_id": 0, "password_hash": 0, "setup_token": 0})
        return {"user": u}

    @api.post("/me/password")
    async def change_my_password(body: dict, user: dict = Depends(get_current_user)):
        current_password = body.get("current_password") or ""
        new_password = body.get("new_password") or ""
        if len(new_password) < 6:
            raise HTTPException(status_code=400, detail="New password must be at least 6 characters")
        # Verify current password (unless user is in setup-token state which means no real password)
        if user.get("password_hash") and not user.get("setup_token"):
            import bcrypt as _bcrypt
            if not _bcrypt.checkpw(current_password.encode(), user["password_hash"].encode()):
                raise HTTPException(status_code=400, detail="Current password is incorrect")
        await db.users.update_one(
            {"id": user["id"]},
            {"$set": {"password_hash": hash_password(new_password)}, "$unset": {"setup_token": "", "setup_token_expires_at": ""}},
        )
        return {"ok": True}

    # Admin email outbox visibility
    @api.get("/admin/email-outbox")
    async def admin_email_outbox(admin: dict = Depends(require_admin), status: Optional[str] = None):
        q = {}
        if status:
            q["status"] = status
        cur = db.email_outbox.find(q, {"_id": 0}).sort([("created_at", -1)]).limit(500)
        items = await cur.to_list(length=500)
        # quick counts
        counts = {}
        async for doc in db.email_outbox.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}]):
            counts[doc["_id"]] = doc["n"]
        return {"emails": items, "counts": counts}

    # ---- Admin: Grower Profile Editor (Phase H) ----
    @api.get("/admin/growers/{grower_id}/profile")
    async def admin_get_grower_profile(grower_id: str, admin: dict = Depends(require_admin)):
        """Return the editable profile for a grower (creates an empty one if missing)."""
        app_doc = await db.applications.find_one({"id": grower_id}, {"_id": 0})
        if not app_doc:
            raise HTTPException(status_code=404, detail="Grower application not found")
        user_doc = await db.users.find_one({"id": app_doc["user_id"]}, {"_id": 0, "password_hash": 0, "setup_token": 0})
        profile = await db.grower_profiles.find_one({"grower_id": grower_id}, {"_id": 0})
        if not profile:
            data = app_doc.get("data") or {}
            profile = {
                "id": str(uuid.uuid4()),
                "grower_id": grower_id,
                "user_id": app_doc["user_id"],
                "display_name": (user_doc or {}).get("name", "") or "",
                "farm_name": data.get("farm_name", ""),
                "tagline": "",
                "story": data.get("vision_statement", ""),
                "region": data.get("region", ""),
                "town_city": data.get("town_city", ""),
                "varieties": [],
                "hero_photo_url": "",
                "gallery_urls": [],
                "instagram_handle": "",
                "website_url": "",
                "show_on_public_site": False,
                "show_in_territory_map": False,
                "show_in_subscriber_match": True,
                "published_at": None,
                "created_at": _utcnow_iso(),
                "updated_at": _utcnow_iso(),
            }
            await db.grower_profiles.insert_one(dict(profile))
        return {"profile": profile, "application": {k: v for k, v in app_doc.items() if k != "_id"}, "user": user_doc}

    @api.patch("/admin/growers/{grower_id}/profile")
    async def admin_update_grower_profile(grower_id: str, body: dict, admin: dict = Depends(require_admin)):
        allowed = {
            "display_name", "farm_name", "tagline", "story", "region", "town_city",
            "varieties", "hero_photo_url", "gallery_urls", "instagram_handle", "website_url",
            "show_on_public_site", "show_in_territory_map", "show_in_subscriber_match",
        }
        update = {k: v for k, v in body.items() if k in allowed}
        update["updated_at"] = _utcnow_iso()
        existing = await db.grower_profiles.find_one({"grower_id": grower_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Profile not found. GET first to initialise.")
        await db.grower_profiles.update_one({"grower_id": grower_id}, {"$set": update})
        profile = await db.grower_profiles.find_one({"grower_id": grower_id}, {"_id": 0})
        return {"profile": profile}

    @api.post("/admin/growers/{grower_id}/publish")
    async def admin_publish_grower(grower_id: str, admin: dict = Depends(require_admin)):
        existing = await db.grower_profiles.find_one({"grower_id": grower_id})
        if not existing:
            raise HTTPException(status_code=404, detail="Profile not found. Open the editor first.")
        await db.grower_profiles.update_one(
            {"grower_id": grower_id},
            {"$set": {"show_on_public_site": True, "show_in_territory_map": True, "published_at": _utcnow_iso()}},
        )
        return {"ok": True, "published": True}

    @api.post("/admin/growers/{grower_id}/unpublish")
    async def admin_unpublish_grower(grower_id: str, admin: dict = Depends(require_admin)):
        await db.grower_profiles.update_one(
            {"grower_id": grower_id},
            {"$set": {"show_on_public_site": False, "show_in_territory_map": False, "published_at": None}},
        )
        return {"ok": True, "published": False}

    @api.get("/public/growers/published")
    async def public_published_growers():
        """Return grower profiles flagged as published, for /growers and the territory map.

        Projects only public-safe fields - internal flags and admin-only metadata
        are stripped before exposing.
        """
        cur = db.grower_profiles.find({"show_on_public_site": True}, {"_id": 0})
        items = await cur.to_list(length=500)
        public_fields = {
            "id", "grower_id", "display_name", "farm_name", "tagline", "story", "region",
            "town_city", "varieties", "hero_photo_url", "gallery_urls",
            "instagram_handle", "website_url", "published_at",
        }
        safe = [{k: v for k, v in g.items() if k in public_fields} for g in items]
        return {"growers": safe, "count": len(safe)}

    # ---- Admin: Test mode impersonation ----
    @api.post("/admin/grower-photos/upload")
    async def admin_grower_photo_upload(body: dict, admin: dict = Depends(require_admin)):
        """Compress a grower photo data-URL to WebP and return an optimised data-URL.

        Body: {data_url: 'data:image/...;base64,...'}
        Returns: {url, size_bytes, width, height}
        """
        import base64
        data_url = body.get("data_url") or ""
        if not data_url.startswith("data:image/"):
            raise HTTPException(status_code=400, detail="data_url must be a base64 image")
        try:
            header, b64 = data_url.split(",", 1)
            raw = base64.b64decode(b64)
        except Exception:
            raise HTTPException(status_code=400, detail="Could not decode data_url")
        if len(raw) > 12 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Image too large (12 MB max)")
        try:
            im = Image.open(io.BytesIO(raw)).convert("RGB")
        except Exception:
            raise HTTPException(status_code=400, detail="Not a valid image")
        # Resize to max 1920 on long edge for photos
        w, h = im.size
        side = max(w, h)
        if side > 1920:
            nw = round(w * 1920 / side)
            nh = round(h * 1920 / side)
            im = im.resize((nw, nh), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="WEBP", quality=82, method=6)
        new_raw = buf.getvalue()
        return {
            "url": f"data:image/webp;base64,{base64.b64encode(new_raw).decode()}",
            "size_bytes": len(new_raw),
            "width": im.size[0],
            "height": im.size[1],
        }

    # ---- Public: single grower profile (for the editor preview panel) ----
    @api.get("/public/growers/{slug}")
    async def public_grower_profile(slug: str):
        """Fetch a single grower profile by id or slug. Only returns published ones."""
        prof = await db.grower_profiles.find_one({"$or": [{"id": slug}, {"grower_id": slug}], "show_on_public_site": True}, {"_id": 0})
        if not prof:
            raise HTTPException(status_code=404, detail="Grower not found or not published")
        public_fields = {
            "id", "grower_id", "display_name", "farm_name", "tagline", "story", "region",
            "town_city", "varieties", "hero_photo_url", "gallery_urls",
            "instagram_handle", "website_url", "published_at",
        }
        return {k: v for k, v in prof.items() if k in public_fields}

    @api.post("/admin/test-mode/impersonate")
    async def admin_impersonate(body: dict, response: Response, admin: dict = Depends(require_admin)):
        """Generate a one-time token URL the admin can open to enter a test portal as a fixture user.

        Body: {role: "subscriber" | "grower" | "applicant"}
        """
        role = body.get("role")
        if role not in ("subscriber", "grower", "applicant"):
            raise HTTPException(status_code=400, detail="role must be subscriber, grower, or applicant")

        fixtures = {
            "subscriber": {
                "email": "testsub@example.com",
                "name": "Test Subscriber",
                "role": "subscriber",
                "redirect": "/subscriber",
            },
            "grower": {
                "email": "testgrower@heritagebloomclub.test",
                "name": "Test Grower",
                "role": "grower",
                "redirect": "/grower",
            },
            "applicant": {
                "email": "testapplicant@heritagebloomclub.test",
                "name": "Test Applicant",
                "role": "grower",
                "redirect": "/application",
            },
        }
        fx = fixtures[role]
        user = await db.users.find_one({"email": fx["email"]})
        if not user:
            # Create the fixture user with a known seed password (admin can read it from the response)
            seed_pw = secrets.token_urlsafe(20)
            user = {
                "id": str(uuid.uuid4()),
                "name": fx["name"],
                "email": fx["email"],
                "password_hash": hash_password(seed_pw),
                "role": fx["role"],
                "roles": [fx["role"]],
                "test_fixture": True,
                "created_at": _utcnow_iso(),
            }
            await db.users.insert_one(dict(user))

        # Issue an impersonation token (15 min)
        access = create_access_token(user["id"], user["email"], user.get("role", "grower"))
        return {
            "ok": True,
            "role": role,
            "email": fx["email"],
            "redirect": fx["redirect"],
            "access_token": access,
        }


# create_access_token + hash_password come from server.py, passed via attach_subscriptions
# Add 'create_access_token' to the closure signature


async def seed_default_season_and_plans(db):
    """Seed Jan to Mar Bloom Box season and 9 default plans if collections are empty."""
    if await db.seasons.count_documents({}) > 0:
        return
    season = {
        "id": str(uuid.uuid4()),
        "name": "Bloom Box Season 2027",
        "starts_on": "2027-01-01",
        "ends_on": "2027-03-31",
        "is_current": True,
        "notes": "January through March, the Bloom Box season.",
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
