"""Phase D: Grower Portal + Subscriber Tenure tests.

Covers:
- /auth/login + /auth/me enriches grower with application_status
- GET /api/me/grower/dashboard contract
- GET /api/me/tenure for fresh subscriber + tier escalation via direct DB insert
- /me/dashboard includes 'tenure' object
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import pytest
import requests
from pymongo import MongoClient

from _helpers import load_backend_url, grower_fixture_credentials, subscriber_fixture_credentials

BASE_URL = load_backend_url()

GROWER_EMAIL, GROWER_PASSWORD = grower_fixture_credentials()
SUB_EMAIL, SUB_PASSWORD = subscriber_fixture_credentials()


def _login(email: str, password: str) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def grower_session():
    return _login(GROWER_EMAIL, GROWER_PASSWORD)


@pytest.fixture(scope="module")
def subscriber_session():
    return _login(SUB_EMAIL, SUB_PASSWORD)


@pytest.fixture(scope="module")
def mongo_db():
    mongo_url = os.environ.get("MONGO_URL")
    db_name = os.environ.get("DB_NAME")
    if not mongo_url or not db_name:
        # try backend/.env
        env_path = "/app/backend/.env"
        if os.path.exists(env_path):
            for line in open(env_path).read().splitlines():
                if line.startswith("MONGO_URL="):
                    mongo_url = line.split("=", 1)[1].strip().strip('"')
                if line.startswith("DB_NAME="):
                    db_name = line.split("=", 1)[1].strip().strip('"')
    assert mongo_url and db_name, "MONGO_URL/DB_NAME required"
    client = MongoClient(mongo_url)
    yield client[db_name]
    client.close()


# ---- Grower login enrichment ----
class TestGrowerAuth:
    def test_login_returns_application_status_active(self):
        r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": GROWER_EMAIL, "password": GROWER_PASSWORD})
        assert r.status_code == 200, r.text
        data = r.json()
        # payload likely contains user
        user = data.get("user") or data
        assert user.get("application_status") == "active", f"expected active, got {user}"

    def test_me_returns_application_status_active(self, grower_session):
        r = grower_session.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 200, r.text
        data = r.json()
        user = data.get("user") or data
        assert user.get("application_status") == "active", user
        assert user.get("role") == "grower"


# ---- Grower dashboard endpoint ----
class TestGrowerDashboard:
    def test_returns_full_payload(self, grower_session):
        r = grower_session.get(f"{BASE_URL}/api/me/grower/dashboard")
        assert r.status_code == 200, r.text
        d = r.json()
        for k in ("user", "application", "is_active", "metrics", "phase_e_coming_soon"):
            assert k in d, f"missing {k}"
        assert d["is_active"] is True
        app = d["application"]
        for k in ("farm_name", "region", "town_city", "vision", "status", "activated_at"):
            assert k in app, f"missing application.{k}"
        m = d["metrics"]
        for k in ("assigned_subscribers", "upcoming_deliveries", "season_name"):
            assert k in m
        assert isinstance(d["phase_e_coming_soon"], list)
        assert len(d["phase_e_coming_soon"]) == 6

    def test_subscriber_user_404(self, subscriber_session):
        r = subscriber_session.get(f"{BASE_URL}/api/me/grower/dashboard")
        # subscriber role -> 403, but admin/grower w/no app -> 404
        assert r.status_code in (403, 404), r.text


# ---- Subscriber tenure ----
class TestSubscriberTenure:
    def test_fresh_subscriber_founding_member(self, subscriber_session, mongo_db):
        # ensure clean test rows
        mongo_db.subscriptions.delete_many({"_test_grower_portal": True})
        r = subscriber_session.get(f"{BASE_URL}/api/me/tenure")
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["badge"] == "badge.founding_member"
        assert t["label"] == "Founding Member"
        assert t["season_count"] == 0
        assert t["subscription_count"] == 0
        assert t["next_tier"]["label"] == "Loyal Subscriber"
        assert t["next_tier"]["seasons_until"] == 2

    def test_dashboard_includes_tenure(self, subscriber_session):
        r = subscriber_session.get(f"{BASE_URL}/api/me/dashboard")
        assert r.status_code == 200, r.text
        d = r.json()
        assert "tenure" in d
        assert d["tenure"]["badge"] == "badge.founding_member"
        # other expected keys
        for k in ("user", "active_subscription", "balance_due_total", "recent_payments"):
            assert k in d

    def test_tier_escalation_seasonal_supporter(self, subscriber_session, mongo_db):
        # Resolve subscriber user_id
        u = mongo_db.users.find_one({"email": SUB_EMAIL}, {"id": 1})
        assert u, "subscriber missing"
        user_id = u["id"]
        # Insert 4 fake completed subscriptions across 4 distinct seasons
        try:
            fake = []
            for i in range(4):
                fake.append({
                    "id": str(uuid.uuid4()),
                    "subscriber_user_id": user_id,
                    "season_id": f"TEST_SEASON_{i}",
                    "status": "completed",
                    "_test_grower_portal": True,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                })
            mongo_db.subscriptions.insert_many(fake)
            r = subscriber_session.get(f"{BASE_URL}/api/me/tenure")
            assert r.status_code == 200, r.text
            t = r.json()
            assert t["season_count"] >= 4
            assert t["label"] == "Seasonal Supporter", f"got {t}"
            assert t["badge"] == "badge.seasonal_supporter"
        finally:
            mongo_db.subscriptions.delete_many({"_test_grower_portal": True})
        # Verify cleanup restored Founding Member
        r2 = subscriber_session.get(f"{BASE_URL}/api/me/tenure")
        assert r2.json()["label"] == "Founding Member"


# ---- Em-dash sweep ----
class TestEmDashSweep:
    def test_no_em_or_en_dashes_in_target_files(self):
        for f in [
            "/app/frontend/src/pages/GrowerPortalPage.jsx",
            "/app/backend/subscriptions.py",
        ]:
            txt = open(f, encoding="utf-8").read()
            assert "\u2014" not in txt, f"em-dash present in {f}"
            assert "\u2013" not in txt, f"en-dash present in {f}"
