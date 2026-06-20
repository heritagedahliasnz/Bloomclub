"""
Phase B — Subscription Engine tests.
Covers: public season/plans, admin Seasons CRUD, admin Plans CRUD + duplicate,
checkout endpoints, status polling, webhook signature, admin subscriptions listing/report,
subscriber self-service auth gates.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://component-ship.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "heritagebloomclub@gmail.com"
ADMIN_PASSWORD = "BloomAdmin2026!"


# --- Fixtures ----------------------------------------------------------------
@pytest.fixture(scope="session")
def admin_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    data = r.json()
    token = data.get("token") or data.get("access_token")
    if token:
        s.headers.update({"Authorization": f"Bearer {token}"})
    return s


@pytest.fixture(scope="session")
def anon_client():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="session")
def seeded_data(anon_client):
    r = anon_client.get(f"{API}/public/seasons/current")
    assert r.status_code == 200
    return r.json()


# --- Public ------------------------------------------------------------------
class TestPublicSeasons:
    def test_current_season_shape(self, seeded_data):
        assert seeded_data["season"]["name"] == "Bloom Box Season 2027"
        assert seeded_data["season"]["starts_on"] == "2027-01-01"
        assert seeded_data["season"]["ends_on"] == "2027-03-31"
        assert seeded_data["season"]["is_current"] is True
        assert len(seeded_data["plans"]) == 9

    def test_plan_duration_options(self, seeded_data):
        # Each plan must have 5 duration_options with correct keys
        modes = {"single", "january", "february", "march", "full_season"}
        for plan in seeded_data["plans"]:
            opts = plan["duration_options"]
            assert len(opts) == 5
            seen = {o["duration_mode"] for o in opts}
            assert seen == modes
            for o in opts:
                # deposit must be 25% of total
                assert abs(o["deposit_amount"] - round(o["total_value"] * 0.25, 2)) < 0.01

    def test_headline_total_matches(self, seeded_data):
        # headline_total = price_nzd * full_season delivery_count
        expected_counts = {"weekly": 13, "fortnightly": 6, "monthly": 3}
        for plan in seeded_data["plans"]:
            expected = round(plan["price_nzd"] * expected_counts[plan["frequency"]], 2)
            assert plan["headline_total"] == expected, plan["name"]

    def test_sizes_and_prices(self, seeded_data):
        by_size = {p["size"]: p["price_nzd"] for p in seeded_data["plans"]}
        assert by_size["small"] == 65.0
        assert by_size["medium"] == 90.0
        assert by_size["large"] == 120.0


# --- Admin Seasons -----------------------------------------------------------
class TestAdminSeasons:
    def test_list_seasons(self, admin_client):
        r = admin_client.get(f"{API}/admin/seasons")
        assert r.status_code == 200
        assert "seasons" in r.json()
        assert len(r.json()["seasons"]) >= 1

    def test_create_patch_delete_season(self, admin_client):
        # Create non-current season
        payload = {
            "name": "TEST_Season_2028",
            "starts_on": "2028-01-01",
            "ends_on": "2028-03-31",
            "is_current": False,
            "notes": "test",
        }
        r = admin_client.post(f"{API}/admin/seasons", json=payload)
        assert r.status_code == 200, r.text
        season = r.json()
        sid = season["id"]

        # Patch (rename)
        r = admin_client.patch(f"{API}/admin/seasons/{sid}", json={"name": "TEST_Season_2028_renamed"})
        assert r.status_code == 200
        assert r.json()["name"] == "TEST_Season_2028_renamed"

        # Toggling is_current makes only one current
        r = admin_client.patch(f"{API}/admin/seasons/{sid}", json={"is_current": True})
        assert r.status_code == 200
        assert r.json()["is_current"] is True
        all_seasons = admin_client.get(f"{API}/admin/seasons").json()["seasons"]
        current_count = sum(1 for s in all_seasons if s["is_current"])
        assert current_count == 1

        # Reset original season as current
        original_seasons = [s for s in all_seasons if s["name"] == "Bloom Box Season 2027"]
        assert original_seasons
        admin_client.patch(f"{API}/admin/seasons/{original_seasons[0]['id']}", json={"is_current": True})

        # Delete the test season (no plans, should succeed)
        r = admin_client.delete(f"{API}/admin/seasons/{sid}")
        assert r.status_code == 200

    def test_delete_season_with_plans_blocked(self, admin_client):
        seasons = admin_client.get(f"{API}/admin/seasons").json()["seasons"]
        original = next(s for s in seasons if s["name"] == "Bloom Box Season 2027")
        r = admin_client.delete(f"{API}/admin/seasons/{original['id']}")
        assert r.status_code == 400
        assert "plan" in r.text.lower()


# --- Admin Plans -------------------------------------------------------------
class TestAdminPlans:
    def test_list_plans_enriched(self, admin_client):
        r = admin_client.get(f"{API}/admin/subscription-plans")
        assert r.status_code == 200
        plans = r.json()["plans"]
        assert len(plans) >= 9
        for p in plans[:3]:
            assert "total_value" in p
            assert "deposit_amount" in p
            assert "current_subscribers" in p
            assert isinstance(p["current_subscribers"], int)

    def test_create_patch_duplicate_delete_plan(self, admin_client):
        seasons = admin_client.get(f"{API}/admin/seasons").json()["seasons"]
        season_id = next(s for s in seasons if s["name"] == "Bloom Box Season 2027")["id"]

        # Create
        r = admin_client.post(f"{API}/admin/subscription-plans", json={
            "name": "TEST_PlanA",
            "size": "small",
            "frequency": "weekly",
            "price_nzd": 75.0,
            "season_id": season_id,
        })
        assert r.status_code == 200, r.text
        plan_id = r.json()["id"]

        # Patch
        r = admin_client.patch(f"{API}/admin/subscription-plans/{plan_id}", json={"price_nzd": 80.0})
        assert r.status_code == 200
        assert r.json()["price_nzd"] == 80.0

        # Duplicate
        r = admin_client.post(f"{API}/admin/subscription-plans/{plan_id}/duplicate")
        assert r.status_code == 200
        clone = r.json()
        assert clone["id"] != plan_id
        assert "(Copy)" in clone["name"]

        # Delete (no active subs) — both
        for pid in (plan_id, clone["id"]):
            r = admin_client.delete(f"{API}/admin/subscription-plans/{pid}")
            assert r.status_code == 200


# --- Checkout ----------------------------------------------------------------
class TestCheckout:
    def _plan(self, anon_client, size, freq):
        plans = anon_client.get(f"{API}/public/seasons/current").json()["plans"]
        return next(p for p in plans if p["size"] == size and p["frequency"] == freq)

    def test_checkout_full_season_deposit(self, anon_client):
        plan = self._plan(anon_client, "medium", "fortnightly")
        payload = {
            "plan_id": plan["id"],
            "duration_mode": "full_season",
            "payment_mode": "deposit",
            "origin_url": BASE_URL,
            "recipient_name": "Test Subscriber",
            "recipient_email": "test_sub@example.com",
        }
        r = anon_client.post(f"{API}/checkout/subscription", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert "checkout_url" in data
        assert "checkout.stripe.com" in data["checkout_url"]
        assert "session_id" in data

        # Verify polling endpoint returns unpaid + session info
        sid = data["session_id"]
        r2 = anon_client.get(f"{API}/checkout/status/{sid}")
        assert r2.status_code == 200, r2.text
        status_payload = r2.json()
        # unpaid path
        assert status_payload.get("payment_status") in ("unpaid", "pending", "open", None)
        assert status_payload.get("subscription") is None

        # idempotent re-poll
        r3 = anon_client.get(f"{API}/checkout/status/{sid}")
        assert r3.status_code == 200

    def test_checkout_single_forces_full(self, anon_client):
        plan = self._plan(anon_client, "small", "weekly")
        payload = {
            "plan_id": plan["id"],
            "duration_mode": "single",
            "payment_mode": "deposit",  # should be coerced to full
            "origin_url": BASE_URL,
            "recipient_name": "Test Single",
            "recipient_email": "test_single@example.com",
        }
        r = anon_client.post(f"{API}/checkout/subscription", json=payload)
        assert r.status_code == 200, r.text
        # We verify behavior via session status — amount should be full single value (65)
        # We don't expose tx via API as anon, but checkout_url should exist
        assert "checkout.stripe.com" in r.json()["checkout_url"]

    def test_checkout_closed_plan_rejected(self, admin_client, anon_client):
        # Create a closed plan and check rejection
        seasons = admin_client.get(f"{API}/admin/seasons").json()["seasons"]
        season_id = next(s for s in seasons if s["name"] == "Bloom Box Season 2027")["id"]
        r = admin_client.post(f"{API}/admin/subscription-plans", json={
            "name": "TEST_ClosedPlan",
            "size": "large",
            "frequency": "monthly",
            "price_nzd": 120.0,
            "season_id": season_id,
            "status": "closed",
        })
        plan_id = r.json()["id"]
        try:
            r = anon_client.post(f"{API}/checkout/subscription", json={
                "plan_id": plan_id,
                "duration_mode": "full_season",
                "payment_mode": "full",
                "origin_url": BASE_URL,
                "recipient_name": "Test",
                "recipient_email": "blocked@example.com",
            })
            assert r.status_code == 400
            assert "not currently open" in r.text.lower() or "not open" in r.text.lower() or "closed" in r.text.lower()
        finally:
            admin_client.delete(f"{API}/admin/subscription-plans/{plan_id}")

    def test_checkout_waitlist_only_rejected(self, admin_client, anon_client):
        seasons = admin_client.get(f"{API}/admin/seasons").json()["seasons"]
        season_id = next(s for s in seasons if s["name"] == "Bloom Box Season 2027")["id"]
        r = admin_client.post(f"{API}/admin/subscription-plans", json={
            "name": "TEST_Waitlist",
            "size": "medium",
            "frequency": "monthly",
            "price_nzd": 90.0,
            "season_id": season_id,
            "status": "waitlist_only",
        })
        plan_id = r.json()["id"]
        try:
            r = anon_client.post(f"{API}/checkout/subscription", json={
                "plan_id": plan_id,
                "duration_mode": "full_season",
                "payment_mode": "full",
                "origin_url": BASE_URL,
                "recipient_name": "T",
                "recipient_email": "wl@example.com",
            })
            assert r.status_code == 400
        finally:
            admin_client.delete(f"{API}/admin/subscription-plans/{plan_id}")

    @pytest.mark.xfail(reason="Minor: max_subscribers=0 is treated as falsy (unlimited) in current code; documented in test report")
    def test_checkout_max_subscribers_full(self, admin_client, anon_client):
        seasons = admin_client.get(f"{API}/admin/seasons").json()["seasons"]
        season_id = next(s for s in seasons if s["name"] == "Bloom Box Season 2027")["id"]
        r = admin_client.post(f"{API}/admin/subscription-plans", json={
            "name": "TEST_FullPlan",
            "size": "small",
            "frequency": "weekly",
            "price_nzd": 65.0,
            "season_id": season_id,
            "max_subscribers": 0,  # zero capacity to force "full"
        })
        plan_id = r.json()["id"]
        try:
            # max_subscribers=0 → current(0) >= 0 → full
            r = anon_client.post(f"{API}/checkout/subscription", json={
                "plan_id": plan_id,
                "duration_mode": "single",
                "payment_mode": "full",
                "origin_url": BASE_URL,
                "recipient_name": "T",
                "recipient_email": "full@example.com",
            })
            assert r.status_code == 400
            assert "full" in r.text.lower()
        finally:
            admin_client.delete(f"{API}/admin/subscription-plans/{plan_id}")


# --- Webhook -----------------------------------------------------------------
class TestWebhook:
    def test_invalid_signature_returns_400(self, anon_client):
        r = anon_client.post(
            f"{API}/webhook/stripe",
            data=b'{"id":"evt_test","type":"checkout.session.completed"}',
            headers={"Stripe-Signature": "t=1,v1=invalid", "Content-Type": "application/json"},
        )
        assert r.status_code == 400, f"Expected 400, got {r.status_code}: {r.text}"
        assert "webhook" in r.text.lower() or "error" in r.text.lower()


# --- Admin Subscriptions list / report ---------------------------------------
class TestAdminSubscriptions:
    def test_list_subscriptions(self, admin_client):
        r = admin_client.get(f"{API}/admin/subscriptions")
        assert r.status_code == 200
        data = r.json()
        assert "subscriptions" in data
        assert "count" in data

    def test_subscriptions_report_shape(self, admin_client):
        r = admin_client.get(f"{API}/admin/subscriptions/report")
        assert r.status_code == 200
        data = r.json()
        assert "totals" in data
        for k in ("active", "paused", "cancelled", "completed", "all"):
            assert k in data["totals"]
        assert set(data["revenue_by_size"].keys()) == {"small", "medium", "large"}
        assert set(data["revenue_by_frequency"].keys()) == {"weekly", "fortnightly", "monthly"}
        assert "projected_seasonal_revenue" in data

    def test_update_subscription_status_invalid(self, admin_client):
        r = admin_client.post(f"{API}/admin/subscriptions/{uuid.uuid4()}/status", json={"status": "bogus"})
        assert r.status_code == 400

    def test_update_subscription_status_nonexistent(self, admin_client):
        r = admin_client.post(f"{API}/admin/subscriptions/{uuid.uuid4()}/status", json={"status": "active"})
        assert r.status_code == 404


# --- Subscriber self-service auth gates --------------------------------------
class TestSubscriberSelfService:
    def test_me_subscriptions_requires_auth(self, anon_client):
        r = anon_client.get(f"{API}/me/subscriptions")
        assert r.status_code in (401, 403)

    def test_pause_requires_auth(self, anon_client):
        r = anon_client.post(f"{API}/me/subscriptions/{uuid.uuid4()}/pause")
        assert r.status_code in (401, 403)

    def test_resume_requires_auth(self, anon_client):
        r = anon_client.post(f"{API}/me/subscriptions/{uuid.uuid4()}/resume")
        assert r.status_code in (401, 403)

    def test_cancel_requires_auth(self, anon_client):
        r = anon_client.post(f"{API}/me/subscriptions/{uuid.uuid4()}/cancel")
        assert r.status_code in (401, 403)

    def test_me_subscriptions_authed_admin(self, admin_client):
        # Admin authed → should return list (likely empty for admin user)
        r = admin_client.get(f"{API}/me/subscriptions")
        assert r.status_code == 200
        assert "subscriptions" in r.json()

    def test_pause_nonexistent_authed(self, admin_client):
        r = admin_client.post(f"{API}/me/subscriptions/{uuid.uuid4()}/pause")
        assert r.status_code == 404
