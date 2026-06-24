"""Iteration 14 — regression tests for:
  1. AUTO-PUBLISH BUG FIX (P0): /api/public/growers must respect grower_profile.show_on_public_site.
  2. PRE-APPROVED GROWER ENDPOINT (P1): /api/admin/growers/manual-pre-approved.
  3. PHASE N SITE CONTENT CMS (P0): /api/public/site-content + /api/admin/site-content CRUD.
All test users use emails ending with .test@example.com so they can be cleaned up.
"""
import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get(
    "REACT_APP_BACKEND_URL", "https://component-ship.preview.emergentagent.com"
).rstrip("/")
ADMIN_EMAIL = "heritagebloomclub@gmail.com"
ADMIN_PWD = "BloomAdmin2026!"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PWD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="session")
def anon_session():
    return requests.Session()


# ---------------------------------------------------------------------------
# 1. AUTO-PUBLISH BUG FIX  /api/public/growers
# ---------------------------------------------------------------------------
class TestPublicGrowersPublishFilter:
    """Public list should ONLY include growers whose grower_profile.show_on_public_site=True."""

    def test_public_growers_filter_matches_published_profiles(self, admin_session, anon_session):
        # Public list (unauthenticated)
        pub = anon_session.get(f"{BASE_URL}/api/public/growers")
        assert pub.status_code == 200, pub.text
        body = pub.json()
        assert "growers" in body and "count" in body
        public_growers = body["growers"]
        assert isinstance(public_growers, list)
        assert body["count"] == len(public_growers)

        # Admin's list of all grower applications
        all_apps_r = admin_session.get(f"{BASE_URL}/api/admin/applications")
        assert all_apps_r.status_code == 200
        apps = all_apps_r.json().get("applications", [])

        # Build mapping user_id -> application + profile.show_on_public_site
        approved_active = []
        for a in apps:
            app = a.get("application", a)
            if app.get("status") in ("approved", "active"):
                profile = a.get("profile") or {}
                approved_active.append({
                    "user_id": app["user_id"],
                    "app_id": app["id"],
                    "status": app["status"],
                    "published": bool(profile.get("show_on_public_site")),
                })

        expected_published_user_ids = {x["user_id"] for x in approved_active if x["published"]}
        expected_unpublished_user_ids = {x["user_id"] for x in approved_active if not x["published"]}

        # Public list user_ids — public response doesn't expose user_id but exposes slug/name only.
        # Length match is the strongest cross-check we have here.
        assert len(public_growers) == len(expected_published_user_ids), (
            f"public/growers returned {len(public_growers)} but {len(expected_published_user_ids)} "
            f"profiles have show_on_public_site=True. Unpublished count={len(expected_unpublished_user_ids)}"
        )

    def test_publish_toggle_flips_public_visibility(self, admin_session, anon_session):
        """Flip publish on→off on one grower and confirm public list count changes accordingly.

        Strategy: find a grower whose profile.show_on_public_site is currently TRUE
        (i.e. one that is currently appearing on /public/growers). Flipping it OFF
        should drop the public count by exactly 1.
        """
        all_apps_r = admin_session.get(f"{BASE_URL}/api/admin/applications")
        assert all_apps_r.status_code == 200
        apps = all_apps_r.json().get("applications", [])
        target = None
        for a in apps:
            app = a.get("application", a)
            profile = a.get("profile") or {}
            if app.get("status") in ("approved", "active") and profile.get("show_on_public_site"):
                target = {"app_id": app["id"], "user_id": app["user_id"]}
                break
        if not target:
            pytest.skip("No currently-published grower available to toggle.")

        app_id = target["app_id"]

        # Baseline public count (should include this grower)
        on_count = anon_session.get(f"{BASE_URL}/api/public/growers").json()["count"]

        # GET first to ensure profile editor key is initialised
        admin_session.get(f"{BASE_URL}/api/admin/growers/{app_id}/profile")

        # UNPUBLISH via dedicated endpoint (works on grower_id == user_id key,
        # but admin endpoints overload grower_id meaning so try both).
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/{app_id}/unpublish")
        if r.status_code != 200:
            # Fallback: try user_id as key
            r = admin_session.post(f"{BASE_URL}/api/admin/growers/{target['user_id']}/unpublish")
        assert r.status_code == 200, f"unpublish failed: {r.status_code} {r.text}"

        off_count = anon_session.get(f"{BASE_URL}/api/public/growers").json()["count"]

        # Re-publish to restore
        rep = admin_session.post(f"{BASE_URL}/api/admin/growers/{app_id}/publish")
        if rep.status_code != 200:
            admin_session.post(f"{BASE_URL}/api/admin/growers/{target['user_id']}/publish")

        # Critical assertion: on→off must reduce count by exactly 1
        assert on_count - off_count == 1, (
            f"Publish toggle did not change public/growers count by 1. "
            f"on={on_count} off={off_count}"
        )


# ---------------------------------------------------------------------------
# 2. PRE-APPROVED GROWER ENDPOINT
# ---------------------------------------------------------------------------
class TestManualPreApprovedGrower:
    """POST /api/admin/growers/manual-pre-approved should create user+app+progress."""

    @pytest.fixture(scope="class")
    def created_user(self, admin_session):
        """Create a pre-approved grower and yield identifiers for cleanup."""
        email = f"preapproved-{uuid.uuid4().hex[:8]}.test@example.com"
        payload = {
            "name": "Pre Approved Test",
            "email": email,
            "phone": "0211234567",
            "farm_name": "Pre-Approved Test Farm",
            "region": "Auckland",
            "town_city": "Auckland",
            "founding_grower": True,
            "weekly_capacity_boxes": 20,
            "payment_split_pct": 70,
            "start_date": "2026-02-01",
            "admin_notes": "Iteration14 test",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/manual-pre-approved", json=payload)
        assert r.status_code == 200, f"create failed: {r.status_code} {r.text}"
        data = r.json()
        # Yield for tests; cleanup via mongo only — no DELETE endpoint exists for users.
        yield {"email": email, "payload": payload, "response": data}

    def test_response_shape(self, created_user):
        data = created_user["response"]
        assert "temp_password" in data and isinstance(data["temp_password"], str) and len(data["temp_password"]) >= 6
        assert "application_id" in data and isinstance(data["application_id"], str)
        assert data.get("status") == "pre_approved"
        assert "user" in data
        u = data["user"]
        assert u.get("email") == created_user["email"]
        assert u.get("role") == "grower"
        # must_change_password is set in DB but user_public() strips it from API response.
        # Verify indirectly: login + auth/me should expose the flag.

    def test_application_status_is_approved(self, admin_session, created_user):
        """The application doc in /api/admin/applications must show status='approved' and onboarding_path='pre_approved'."""
        r = admin_session.get(f"{BASE_URL}/api/admin/applications")
        assert r.status_code == 200
        apps = r.json().get("applications", [])
        target_id = created_user["response"]["application_id"]
        app = next((a.get("application", a) for a in apps if (a.get("application", a)).get("id") == target_id), None)
        assert app is not None, f"Application {target_id} not visible to admin list"
        assert app["status"] == "approved"
        assert app.get("onboarding_path") == "pre_approved"
        assert app.get("created_by_admin") is True
        assert app.get("decision_at"), "decision_at must be set for pre-approved create"
        # NOTE: decided_by is set in DB but stripped from the public application response.

    def test_duplicate_email_returns_400(self, admin_session, created_user):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/growers/manual-pre-approved",
            json=created_user["payload"],
        )
        assert r.status_code == 400, f"expected 400 on dup email, got {r.status_code} {r.text}"

    def test_non_admin_blocked(self, anon_session, created_user):
        # Unauthenticated session must be rejected
        fresh = requests.Session()
        r = fresh.post(
            f"{BASE_URL}/api/admin/growers/manual-pre-approved",
            json={
                "name": "X", "email": f"x-{uuid.uuid4().hex[:6]}.test@example.com",
                "farm_name": "X", "region": "X",
            },
        )
        assert r.status_code in (401, 403), f"unauth call expected 401/403, got {r.status_code}"

    def test_pre_approved_user_can_login(self, created_user):
        """Sanity: temp_password works."""
        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/login", json={
            "email": created_user["email"],
            "password": created_user["response"]["temp_password"],
        })
        assert r.status_code == 200, f"pre-approved login failed: {r.status_code} {r.text}"
        # /api/auth/me returns the current authenticated user
        me = s.get(f"{BASE_URL}/api/auth/me")
        assert me.status_code == 200
        body = me.json()
        user_obj = body.get("user", body)
        # The /auth/me endpoint may expose must_change_password — if so verify, else log skip.
        if "must_change_password" in user_obj:
            assert user_obj["must_change_password"] is True


# ---------------------------------------------------------------------------
# 3. SITE CONTENT CMS
# ---------------------------------------------------------------------------
class TestSiteContentCMS:
    """GET public flat map, GET admin by-page, PATCH update, POST reset."""

    def test_public_site_content_flat_map(self, anon_session):
        r = anon_session.get(f"{BASE_URL}/api/public/site-content")
        assert r.status_code == 200
        body = r.json()
        assert "content" in body
        content = body["content"]
        assert isinstance(content, dict)
        # Spot-check a few seeded keys
        assert "home.hero.headline" in content
        assert "footer.tagline" in content
        assert "grower.cta" in content
        for k, v in content.items():
            assert isinstance(k, str) and isinstance(v, str)

    def test_admin_site_content_by_page(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/site-content")
        assert r.status_code == 200
        body = r.json()
        assert "by_page" in body and "total" in body
        by_page = body["by_page"]
        # At least 6 page groups
        required = {"home", "about", "grower", "growers", "territories", "footer"}
        assert required.issubset(set(by_page.keys())), f"missing page groups: {required - set(by_page.keys())}"
        # ~23 seeded keys
        assert body["total"] >= 23, f"expected >=23 seeded keys, got {body['total']}"
        # Each entry has the editor metadata
        sample = by_page["home"][0]
        for field in ("key", "value", "default", "page", "label", "kind"):
            assert field in sample, f"missing field {field} in admin entry"

    def test_patch_and_reset_round_trip(self, admin_session, anon_session):
        key = "home.hero.cta_primary"
        # Capture original
        r = admin_session.get(f"{BASE_URL}/api/admin/site-content")
        assert r.status_code == 200
        original_value = None
        original_default = None
        for entry in r.json()["by_page"]["home"]:
            if entry["key"] == key:
                original_value = entry["value"]
                original_default = entry["default"]
                break
        assert original_value is not None, f"seed key {key} missing"

        new_value = f"Test CTA {uuid.uuid4().hex[:6]}"
        upd = admin_session.patch(
            f"{BASE_URL}/api/admin/site-content/{key}",
            json={"value": new_value},
        )
        assert upd.status_code == 200, upd.text
        entry = upd.json()["entry"]
        assert entry["value"] == new_value
        assert entry["updated_by"], "updated_by must be set to admin id"
        assert entry["updated_at"], "updated_at must be set"

        # Public endpoint must reflect the new value
        pub = anon_session.get(f"{BASE_URL}/api/public/site-content").json()["content"]
        assert pub[key] == new_value, "public/site-content did not reflect admin update"

        # Reset
        reset = admin_session.post(f"{BASE_URL}/api/admin/site-content/{key}/reset")
        assert reset.status_code == 200
        reset_entry = reset.json()["entry"]
        assert reset_entry["value"] == original_default
        # Restore exact original (in case the admin had previously edited)
        if original_value != original_default:
            admin_session.patch(
                f"{BASE_URL}/api/admin/site-content/{key}",
                json={"value": original_value},
            )

    def test_unknown_key_404(self, admin_session):
        r = admin_session.patch(
            f"{BASE_URL}/api/admin/site-content/this.key.does.not.exist.xyz",
            json={"value": "nope"},
        )
        assert r.status_code == 404
        r2 = admin_session.post(
            f"{BASE_URL}/api/admin/site-content/this.key.does.not.exist.xyz/reset"
        )
        assert r2.status_code == 404

    def test_non_admin_blocked(self, anon_session):
        fresh = requests.Session()
        r = fresh.get(f"{BASE_URL}/api/admin/site-content")
        assert r.status_code in (401, 403)
        r2 = fresh.patch(
            f"{BASE_URL}/api/admin/site-content/home.hero.cta_primary",
            json={"value": "hax"},
        )
        assert r2.status_code in (401, 403)


# ---------------------------------------------------------------------------
# 4. Regression — existing endpoints unchanged
# ---------------------------------------------------------------------------
class TestRegression:
    def test_public_growers_published_unchanged(self, anon_session):
        r = anon_session.get(f"{BASE_URL}/api/public/growers/published")
        assert r.status_code == 200
        body = r.json()
        # Should return a list shape (growers or items key)
        assert isinstance(body, dict)

    def test_slug_detail_endpoint(self, anon_session):
        # If at least one published grower exists, fetch their slug detail
        r = anon_session.get(f"{BASE_URL}/api/public/growers").json()
        growers = r.get("growers", [])
        if not growers:
            pytest.skip("No published growers to slug-test")
        slug = growers[0].get("slug")
        if not slug:
            pytest.skip("Public grower card has no slug field")
        detail = anon_session.get(f"{BASE_URL}/api/public/growers/{slug}")
        assert detail.status_code == 200
