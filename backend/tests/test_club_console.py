"""Tests for The Club Console — admin overview, growers, waitlist endpoints."""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://component-ship.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "admin@heritagedahlias.co.nz"
ADMIN_PASSWORD = "BloomAdmin2026!"


# ---- fixtures -------------------------------------------------------------
@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=20)
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def unauth_session():
    return requests.Session()


# ---- auth ------------------------------------------------------------------
class TestAdminAuth:
    def test_overview_requires_auth(self, unauth_session):
        r = unauth_session.get(f"{BASE_URL}/api/admin/overview", timeout=15)
        assert r.status_code in (401, 403), f"expected 401/403 got {r.status_code}"

    def test_growers_requires_auth(self, unauth_session):
        r = unauth_session.get(f"{BASE_URL}/api/admin/growers", timeout=15)
        assert r.status_code in (401, 403)


# ---- /admin/overview -------------------------------------------------------
class TestOverview:
    def test_overview_shape(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/overview", timeout=20)
        assert r.status_code == 200
        data = r.json()
        for key in ("growers", "applications", "subscribers", "recent_applications", "recent_waitlist", "recent_growers"):
            assert key in data, f"missing key {key}"

        g = data["growers"]
        for k in ("total", "active", "approved", "in_pipeline", "rejected"):
            assert k in g and isinstance(g[k], int), f"growers.{k} invalid"

        a = data["applications"]
        assert "by_status" in a and isinstance(a["by_status"], dict)
        assert "total" in a and isinstance(a["total"], int)

        s = data["subscribers"]
        for k in ("waitlist_total", "waitlist_new", "invited"):
            assert k in s and isinstance(s[k], int)

        assert isinstance(data["recent_applications"], list)
        assert isinstance(data["recent_waitlist"], list)
        assert isinstance(data["recent_growers"], list)


# ---- /admin/growers --------------------------------------------------------
class TestGrowers:
    def test_list_growers_basic(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers", timeout=20)
        assert r.status_code == 200
        data = r.json()
        assert "growers" in data and "count" in data
        assert isinstance(data["growers"], list)
        if data["growers"]:
            row = data["growers"][0]
            for k in ("user", "summary", "stage", "application_status", "score", "submitted_at", "activated_at", "signatures_count"):
                assert k in row, f"row missing {k}"
            assert row["stage"] in ("registered", "reading", "ready_to_apply", "applicant", "approved", "active")

    def test_growers_status_filter(self, admin_session):
        # Test status filter doesn't error out and returns only matching stages
        for st in ("registered", "reading", "ready_to_apply", "applicant", "approved", "active"):
            r = admin_session.get(f"{BASE_URL}/api/admin/growers", params={"status": st}, timeout=20)
            assert r.status_code == 200, f"status={st} got {r.status_code}"
            for row in r.json()["growers"]:
                assert row["stage"] == st

    def test_growers_search_query(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers", params={"q": "zzz_no_match_string_xyz"}, timeout=20)
        assert r.status_code == 200
        assert r.json()["count"] == 0

    def test_grower_detail(self, admin_session):
        # Find any grower; if none, skip
        r = admin_session.get(f"{BASE_URL}/api/admin/growers", timeout=20)
        rows = r.json()["growers"]
        if not rows:
            pytest.skip("No growers in DB to fetch detail for")
        uid = rows[0]["user"]["id"]
        d = admin_session.get(f"{BASE_URL}/api/admin/growers/{uid}", timeout=20)
        assert d.status_code == 200
        body = d.json()
        for k in ("user", "progress", "summary", "application", "signature_status"):
            assert k in body, f"detail missing {k}"

    def test_grower_detail_404(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers/nonexistent-xxx-id", timeout=15)
        assert r.status_code == 404


# ---- /admin/waitlist/{id}/status & delete ---------------------------------
@pytest.fixture(scope="module")
def waitlist_entry_id(admin_session):
    unique = f"TEST_waitlist_{int(time.time())}@example.com"
    payload = {"name": "TEST Subscriber", "email": unique, "region": "Hawke's Bay"}
    r = requests.post(f"{BASE_URL}/api/waitlist", json=payload, timeout=15)
    assert r.status_code in (200, 201), f"waitlist create failed: {r.status_code} {r.text}"

    listing = admin_session.get(f"{BASE_URL}/api/admin/waitlist", timeout=15).json()
    items = listing.get("entries") or listing.get("waitlist") or listing.get("items") or []
    if isinstance(listing, list):
        items = listing
    match = next((e for e in items if (e.get("email") or "").lower() == unique.lower()), None)
    if not match:
        pytest.skip(f"waitlist entry not found in admin list: {str(listing)[:200]}")
    return match["id"]


class TestWaitlist:
    def test_update_status_valid(self, admin_session, waitlist_entry_id):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/waitlist/{waitlist_entry_id}/status",
            json={"status": "invited"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        entry = r.json().get("entry")
        assert entry is not None
        assert entry.get("status") == "invited"

    def test_update_status_invalid(self, admin_session, waitlist_entry_id):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/waitlist/{waitlist_entry_id}/status",
            json={"status": "bogus_value"},
            timeout=15,
        )
        assert r.status_code == 422

    def test_update_status_missing_entry(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/waitlist/does-not-exist-xyz/status",
            json={"status": "invited"},
            timeout=15,
        )
        assert r.status_code == 404

    def test_delete_entry(self, admin_session, waitlist_entry_id):
        r = admin_session.delete(f"{BASE_URL}/api/admin/waitlist/{waitlist_entry_id}", timeout=15)
        assert r.status_code == 200
        # Subsequent delete returns 404
        r2 = admin_session.delete(f"{BASE_URL}/api/admin/waitlist/{waitlist_entry_id}", timeout=15)
        assert r2.status_code == 404

    def test_delete_missing(self, admin_session):
        r = admin_session.delete(f"{BASE_URL}/api/admin/waitlist/does-not-exist-zzz", timeout=15)
        assert r.status_code == 404
