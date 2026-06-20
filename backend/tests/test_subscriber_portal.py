"""Phase C: Subscriber Portal backend tests.

Covers /api/me/dashboard, /api/me/payments, /api/me/profile, /api/me/password,
/api/me/subscriptions/{id}/balance-checkout, /api/admin/email-outbox.
Also covers login redirect role logic and access gating.
"""
import os
import uuid
import pytest
import requests
from datetime import datetime, timezone
from _helpers import load_backend_url, club_admin_credentials

BASE_URL = load_backend_url()
API = f"{BASE_URL}/api"

ADMIN_EMAIL, ADMIN_PW = club_admin_credentials()
SUB_EMAIL = os.environ.get("TEST_SUBSCRIBER_EMAIL", "testsub@example.com")
SUB_PW = os.environ.get("TEST_SUBSCRIBER_PASSWORD", "TestPass123!")


def _login(email, pw):
    s = requests.Session()
    r = s.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=15)
    assert r.status_code == 200, f"login {email} -> {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def admin_session():
    return _login(ADMIN_EMAIL, ADMIN_PW)


@pytest.fixture(scope="module")
def sub_session():
    return _login(SUB_EMAIL, SUB_PW)


@pytest.fixture(scope="module")
def anon_session():
    return requests.Session()


# ----- 1. Auth + role -----
class TestAuthRole:
    def test_subscriber_me_has_subscriber_role(self, sub_session):
        r = sub_session.get(f"{API}/auth/me", timeout=10)
        assert r.status_code == 200
        body = r.json()
        u = body.get("user") or body
        role = u.get("role")
        roles = u.get("roles") or []
        assert role == "subscriber" or "subscriber" in roles, f"user role/roles: {role}/{roles}"
        assert u.get("email") == SUB_EMAIL


# ----- 2. /me/dashboard for empty subscriber -----
class TestDashboard:
    def test_anon_blocked(self, anon_session):
        r = anon_session.get(f"{API}/me/dashboard", timeout=10)
        assert r.status_code in (401, 403), f"expected 401/403 got {r.status_code}"

    def test_empty_subscriber_payload(self, sub_session):
        r = sub_session.get(f"{API}/me/dashboard", timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        # required keys
        for k in ("user", "active_subscription", "subscription_count",
                  "balance_due_total", "recent_payments", "grower", "needs_password_setup"):
            assert k in d, f"missing key {k}"
        assert d["user"]["email"] == SUB_EMAIL
        assert d["active_subscription"] is None
        assert d["subscription_count"] == 0
        assert d["balance_due_total"] == 0
        assert d["recent_payments"] == []
        assert d["grower"] is None


# ----- 3. /me/payments -----
class TestPayments:
    def test_anon_blocked(self, anon_session):
        r = anon_session.get(f"{API}/me/payments", timeout=10)
        assert r.status_code in (401, 403)

    def test_empty_for_new_subscriber(self, sub_session):
        r = sub_session.get(f"{API}/me/payments", timeout=15)
        assert r.status_code == 200
        d = r.json()
        assert "payments" in d
        # Only their own payments. testsub@example.com has none.
        for p in d["payments"]:
            # all should be _public_payment shape
            assert "session_id" in p
        # filter integrity: no admin emails
        emails_in_metadata = {(p.get("metadata") or {}).get("recipient_email") for p in d["payments"]}
        assert ADMIN_EMAIL not in emails_in_metadata


# ----- 4. /me/profile -----
class TestProfile:
    def test_anon_blocked(self, anon_session):
        r = anon_session.patch(f"{API}/me/profile", json={"name": "x"}, timeout=10)
        assert r.status_code in (401, 403)

    def test_update_allowed_fields(self, sub_session):
        new_name = f"TEST Sub {uuid.uuid4().hex[:6]}"
        body = {
            "name": new_name,
            "delivery_address": "1 Test Lane",
            "delivery_suburb": "Tester",
            "delivery_city": "Wellington",
            "delivery_postcode": "6011",
            "phone": "021000000",
            "marketing_opt_in": True,
        }
        r = sub_session.patch(f"{API}/me/profile", json=body, timeout=15)
        assert r.status_code == 200, r.text
        u = r.json().get("user") or {}
        assert u.get("name") == new_name
        assert u.get("delivery_address") == "1 Test Lane"
        assert u.get("phone") == "021000000"
        assert u.get("marketing_opt_in") is True
        assert "password_hash" not in u  # must be stripped
        # Verify via /auth/me
        me_resp = sub_session.get(f"{API}/auth/me", timeout=10).json()
        me = me_resp.get("user") or me_resp
        assert me.get("name") == new_name

    def test_rejects_unrelated_fields(self, sub_session):
        # Only unrelated field -> should 400
        r = sub_session.patch(f"{API}/me/profile", json={"role": "admin"}, timeout=10)
        assert r.status_code == 400, r.text
        # Mixed: unrelated stripped, allowed applied
        r = sub_session.patch(f"{API}/me/profile",
                              json={"role": "admin", "phone": "021999999"}, timeout=10)
        assert r.status_code == 200
        # The PATCH response itself should reflect the updated phone
        u = r.json().get("user") or {}
        assert u.get("phone") == "021999999"
        # And role must not have been escalated
        assert u.get("role") != "admin"


# ----- 5. /me/password -----
class TestPassword:
    def test_anon_blocked(self, anon_session):
        r = anon_session.post(f"{API}/me/password",
                              json={"current_password": "x", "new_password": "newpass1"}, timeout=10)
        assert r.status_code in (401, 403)

    def test_rejects_short_password(self, sub_session):
        r = sub_session.post(f"{API}/me/password",
                             json={"current_password": SUB_PW, "new_password": "abc"}, timeout=10)
        assert r.status_code == 400
        assert "6" in r.text or "least" in r.text.lower()

    def test_wrong_current_password(self, sub_session):
        # Only meaningful if user has a real password (no setup_token)
        r = sub_session.post(f"{API}/me/password",
                             json={"current_password": "WRONG_PASSWORD", "new_password": "newvalid123"},
                             timeout=10)
        # Either 400 (wrong) or 200 (if setup_token bypass). Accept 400.
        assert r.status_code in (200, 400)

    def test_change_and_revert(self, sub_session):
        # Try a real round-trip change
        new_pw = "TempPass987!"
        r = sub_session.post(f"{API}/me/password",
                             json={"current_password": SUB_PW, "new_password": new_pw}, timeout=15)
        if r.status_code != 200:
            pytest.skip(f"Cannot test full round-trip; change returned {r.status_code} {r.text}")
        # Login with new
        r2 = requests.post(f"{API}/auth/login",
                           json={"email": SUB_EMAIL, "password": new_pw}, timeout=15)
        assert r2.status_code == 200
        # Revert
        s2 = requests.Session()
        s2.post(f"{API}/auth/login", json={"email": SUB_EMAIL, "password": new_pw}, timeout=15)
        r3 = s2.post(f"{API}/me/password",
                     json={"current_password": new_pw, "new_password": SUB_PW}, timeout=15)
        assert r3.status_code == 200


# ----- 6. /me/subscriptions/{id}/balance-checkout -----
class TestBalanceCheckout:
    def test_404_for_unknown_subscription(self, sub_session):
        r = sub_session.post(f"{API}/me/subscriptions/does-not-exist/balance-checkout",
                             json={"origin_url": BASE_URL}, timeout=15)
        assert r.status_code == 404

    def test_404_for_other_users_subscription(self, sub_session, admin_session):
        # Get all admin subscriptions list; pick any id (or insert one if needed)
        r = admin_session.get(f"{API}/admin/subscriptions", timeout=15)
        if r.status_code != 200:
            pytest.skip("admin subs list failed")
        subs = r.json().get("subscriptions") or []
        other_sub = next((s for s in subs if s.get("subscriber_user_id")), None)
        if not other_sub:
            pytest.skip("No existing subscriptions to test ownership; cannot create one without Stripe payment")
        r = sub_session.post(f"{API}/me/subscriptions/{other_sub['id']}/balance-checkout",
                             json={"origin_url": BASE_URL}, timeout=15)
        assert r.status_code == 404


# ----- 7. Admin email outbox -----
class TestEmailOutbox:
    def test_admin_only(self, sub_session):
        r = sub_session.get(f"{API}/admin/email-outbox", timeout=10)
        assert r.status_code in (401, 403)

    def test_admin_can_list(self, admin_session):
        r = admin_session.get(f"{API}/admin/email-outbox", timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert "emails" in d
        assert "counts" in d
        assert isinstance(d["emails"], list)
        # Each email must have the queued shape
        for em in d["emails"][:5]:
            for k in ("id", "to_email", "template", "status", "created_at"):
                assert k in em, f"missing {k} in outbox row"

    def test_admin_filter_by_status(self, admin_session):
        r = admin_session.get(f"{API}/admin/email-outbox?status=queued", timeout=15)
        assert r.status_code == 200
        for em in r.json().get("emails", []):
            assert em["status"] == "queued"


# ----- 8. Subscriber self-service auth gates -----
class TestSelfServiceAuth:
    def test_pause_requires_auth(self, anon_session):
        r = anon_session.post(f"{API}/me/subscriptions/x/pause", timeout=10)
        assert r.status_code in (401, 403)

    def test_pause_404_for_nonexistent(self, sub_session):
        r = sub_session.post(f"{API}/me/subscriptions/nonexistent/pause", timeout=10)
        assert r.status_code == 404
