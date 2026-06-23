"""Phase M1 — Manual Grower & Subscriber entry tests.

Covers:
- POST /api/admin/growers/manual-application (create user + draft app, stage3 unlock, dup email 400)
- POST /api/admin/growers/manual-direct (create user + active app + profile + progress)
- POST /api/admin/subscribers/manual (paid / comp / pending payment_status, gift, assigned grower)
- _public_application surfacing of created_by_admin + onboarding_path
- Auth gating (non-admin gets 401/403)
"""
import time
import pytest
import requests

from _helpers import load_backend_url, club_admin_credentials, subscriber_fixture_credentials

BASE_URL = load_backend_url()


# ---------- fixtures ----------
@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    email, password = club_admin_credentials()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def subscriber_session():
    s = requests.Session()
    email, password = subscriber_fixture_credentials()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    if r.status_code != 200:
        pytest.skip(f"Subscriber login failed: {r.status_code} {r.text}")
    return s


@pytest.fixture(scope="module")
def cleanup_registry():
    """Tracks user_ids/subscription_ids/application_ids to clean up at the end."""
    reg = {"user_emails": [], "subscription_ids": [], "application_ids": []}
    yield reg
    # Best-effort cleanup happens in a final teardown test below (see TestZCleanup)


def _ts_email(prefix: str) -> str:
    return f"TEST_{prefix}_{int(time.time() * 1000)}@example.com"


# ---------- manual-application ----------
class TestManualApplication:
    def test_creates_user_and_draft_app(self, admin_session, cleanup_registry):
        email = _ts_email("mapp")
        payload = {
            "name": "TEST Manual App",
            "email": email,
            "phone": "+64 21 000 1111",
            "farm_name": "TEST Manual Farm",
            "region": "Hawke's Bay",
            "town_city": "Hastings",
            "ownership": "owned",
            "years_growing": 4,
            "dahlia_years": 2,
            "growing_area_sqm": 250,
            "target_subscribers": 12,
            "weekly_capacity_boxes": 10,
            "why_join": "TEST why_join text long enough to make sense for review",
            "vision_statement": "TEST vision",
            "admin_notes": "TEST admin notes",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-application", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "temp_password" in data and len(data["temp_password"]) > 0
        assert "application_id" in data
        assert data["user"]["email"] == email.lower()
        cleanup_registry["user_emails"].append(email.lower())
        cleanup_registry["application_ids"].append(data["application_id"])

        # Fetch the app via admin endpoint - verify created_by_admin + onboarding_path
        app_id = data["application_id"]
        r2 = admin_session.get(f"{BASE_URL}/api/admin/applications/{app_id}")
        assert r2.status_code == 200, r2.text
        appd = r2.json().get("application", r2.json())
        assert appd.get("created_by_admin") is True
        # admin_application is the default when no explicit onboarding_path set
        assert appd.get("onboarding_path") == "admin_application"
        assert appd.get("status") == "draft"

    def test_duplicate_email_returns_400(self, admin_session, cleanup_registry):
        email = _ts_email("dup")
        payload = {"name": "TEST Dup", "email": email, "farm_name": "F", "region": "R"}
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-application", json=payload)
        assert r.status_code == 200, r.text
        cleanup_registry["user_emails"].append(email.lower())

        r2 = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-application", json=payload)
        assert r2.status_code == 400, r2.text

    def test_non_admin_rejected(self, subscriber_session):
        email = _ts_email("noauth")
        payload = {"name": "X", "email": email}
        r = subscriber_session.post(f"{BASE_URL}/api/admin/growers/manual-application", json=payload)
        assert r.status_code in (401, 403), f"expected 401/403, got {r.status_code} {r.text}"


# ---------- manual-direct ----------
class TestManualDirect:
    def test_creates_active_grower(self, admin_session, cleanup_registry):
        email = _ts_email("mdir")
        payload = {
            "name": "TEST Direct Grower",
            "email": email,
            "phone": "+64 21 000 2222",
            "farm_name": "TEST Direct Farm",
            "region": "Wairarapa",
            "town_city": "Carterton",
            "founding_grower": True,
            "weekly_capacity_boxes": 18,
            "payment_split_pct": 70,
            "start_date": "2026-11-01",
            "admin_notes": "founding cohort",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-direct", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        app_id = data["application_id"]
        cleanup_registry["user_emails"].append(email.lower())
        cleanup_registry["application_ids"].append(app_id)
        assert "temp_password" in data
        assert "profile_id" in data

        # Verify application surfaces created_by_admin + onboarding_path=direct + active
        r2 = admin_session.get(f"{BASE_URL}/api/admin/applications/{app_id}")
        assert r2.status_code == 200, r2.text
        appd = r2.json().get("application", r2.json())
        assert appd.get("created_by_admin") is True
        assert appd.get("onboarding_path") == "direct"
        assert appd.get("status") == "active"

    def test_duplicate_email_returns_400(self, admin_session, cleanup_registry):
        email = _ts_email("dirdup")
        payload = {"name": "TEST DirDup", "email": email, "farm_name": "F", "region": "R"}
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-direct", json=payload)
        assert r.status_code == 200, r.text
        cleanup_registry["user_emails"].append(email.lower())

        r2 = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-direct", json=payload)
        assert r2.status_code == 400

    def test_non_admin_rejected(self, subscriber_session):
        payload = {"name": "X", "email": _ts_email("xx"), "farm_name": "F", "region": "R"}
        r = subscriber_session.post(f"{BASE_URL}/api/admin/growers/manual-direct", json=payload)
        assert r.status_code in (401, 403)


# ---------- subscribers/manual ----------
class TestManualSubscriber:
    @pytest.fixture(scope="class")
    def active_plan_id(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/subscription-plans")
        assert r.status_code == 200, r.text
        plans = r.json().get("plans") or r.json()
        # find an active plan
        active = [p for p in plans if p.get("active") in (True, None) and p.get("id")]
        if not active:
            pytest.skip("No active plans available")
        return active[0]["id"]

    @pytest.fixture(scope="class")
    def grower_id_for_assignment(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers")
        if r.status_code != 200:
            return None
        growers = r.json().get("growers") or []
        for g in growers:
            uid = (g.get("user") or {}).get("id") or g.get("id")
            if uid:
                return uid
        return None

    def test_paid_subscription(self, admin_session, active_plan_id, grower_id_for_assignment, cleanup_registry):
        email = _ts_email("subpaid")
        payload = {
            "name": "TEST Sub Paid",
            "email": email,
            "plan_id": active_plan_id,
            "duration_mode": "full_season",
            "assigned_grower_id": grower_id_for_assignment or "",
            "payment_status": "paid",
            "delivery_address": "1 Test St",
            "delivery_city": "Wellington",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/subscribers/manual", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        sub = data["subscription"]
        assert sub["status"] == "active"
        assert sub["balance_due"] == 0
        assert sub["balance_paid_at"] is not None
        assert sub["plan_id"] == active_plan_id
        if grower_id_for_assignment:
            assert sub["grower_id"] == grower_id_for_assignment
        cleanup_registry["user_emails"].append(email.lower())
        cleanup_registry["subscription_ids"].append(sub["id"])

    def test_comp_subscription_with_gift(self, admin_session, active_plan_id, cleanup_registry):
        email = _ts_email("subcomp")
        payload = {
            "name": "TEST Sub Comp",
            "email": email,
            "plan_id": active_plan_id,
            "duration_mode": "january",
            "payment_status": "comp",
            "is_gift": True,
            "gift_message": "TEST happy birthday",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/subscribers/manual", json=payload)
        assert r.status_code == 200, r.text
        sub = r.json()["subscription"]
        assert sub["balance_due"] == 0
        assert sub["balance_paid_at"] is not None
        assert sub["payment_mode"] == "comp"
        assert sub["is_gift"] is True
        assert sub["gift_message"] == "TEST happy birthday"
        cleanup_registry["user_emails"].append(email.lower())
        cleanup_registry["subscription_ids"].append(sub["id"])

    def test_pending_payment(self, admin_session, active_plan_id, cleanup_registry):
        email = _ts_email("subpend")
        payload = {
            "name": "TEST Sub Pending",
            "email": email,
            "plan_id": active_plan_id,
            "duration_mode": "full_season",
            "payment_status": "pending",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/subscribers/manual", json=payload)
        assert r.status_code == 200, r.text
        sub = r.json()["subscription"]
        assert sub["balance_due"] == sub["total_value"]
        assert sub["balance_due"] > 0
        assert sub["balance_paid_at"] is None
        assert sub["payment_mode"] == "pending"
        cleanup_registry["user_emails"].append(email.lower())
        cleanup_registry["subscription_ids"].append(sub["id"])

    def test_invalid_plan_returns_404(self, admin_session):
        email = _ts_email("subbad")
        payload = {"name": "TEST X", "email": email, "plan_id": "does-not-exist", "payment_status": "paid"}
        r = admin_session.post(f"{BASE_URL}/api/admin/subscribers/manual", json=payload)
        assert r.status_code == 404, r.text

    def test_invalid_grower_returns_404(self, admin_session, active_plan_id):
        email = _ts_email("subbadg")
        payload = {
            "name": "TEST X",
            "email": email,
            "plan_id": active_plan_id,
            "assigned_grower_id": "nope-does-not-exist",
            "payment_status": "paid",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/subscribers/manual", json=payload)
        assert r.status_code == 404, r.text

    def test_non_admin_rejected(self, subscriber_session, active_plan_id):
        payload = {"name": "X", "email": _ts_email("z"), "plan_id": active_plan_id}
        r = subscriber_session.post(f"{BASE_URL}/api/admin/subscribers/manual", json=payload)
        assert r.status_code in (401, 403)


# ---------- regression: invite still works ----------
class TestRegressionInvite:
    def test_invite_grower_still_works(self, admin_session, cleanup_registry):
        email = _ts_email("inv")
        payload = {"name": "TEST Inv", "email": email, "farm_name": "TEST Inv Farm", "region": "Otago"}
        r = admin_session.post(f"{BASE_URL}/api/admin/growers", json=payload)
        # Either 200 or 201 acceptable
        assert r.status_code in (200, 201), r.text
        cleanup_registry["user_emails"].append(email.lower())


# ---------- final cleanup ----------
class TestZCleanup:
    def test_zzz_cleanup(self, admin_session, cleanup_registry):
        """Best-effort cleanup. Failures here don't fail the suite."""
        # delete subscriptions
        for sid in cleanup_registry.get("subscription_ids", []):
            try:
                admin_session.delete(f"{BASE_URL}/api/admin/subscriptions/{sid}")
            except Exception:
                pass
        # delete applications
        for aid in cleanup_registry.get("application_ids", []):
            try:
                admin_session.delete(f"{BASE_URL}/api/admin/applications/{aid}")
            except Exception:
                pass
        # delete users by email (if endpoint exists)
        for email in cleanup_registry.get("user_emails", []):
            try:
                admin_session.delete(f"{BASE_URL}/api/admin/users/by-email/{email}")
            except Exception:
                pass
        # Always pass
        assert True
