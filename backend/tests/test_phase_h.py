"""Phase H Admin build-out: grower profile editor, publish flow, test mode impersonation."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import load_backend_url, club_admin_credentials  # noqa: E402

BASE_URL = load_backend_url()
ADMIN_EMAIL, ADMIN_PASSWORD = club_admin_credentials()

# Known active grower (per agent context)
ACTIVE_GROWER_APPLICATION_ID = "2872984a-188d-4dc8-afe7-10cd048c0bdc"


# --------------------- Fixtures ---------------------
@pytest.fixture(scope="module")
def admin_session() -> requests.Session:
    s = requests.Session()
    r = s.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def grower_id(admin_session: requests.Session) -> str:
    # Verify the known active grower exists, otherwise fall back to the first active grower
    r = admin_session.get(f"{BASE_URL}/api/admin/applications?status=active")
    if r.status_code == 200:
        apps = r.json().get("applications") or r.json().get("items") or []
        ids = [a.get("id") for a in apps if a.get("id")]
        if ACTIVE_GROWER_APPLICATION_ID in ids:
            return ACTIVE_GROWER_APPLICATION_ID
        if ids:
            return ids[0]
    return ACTIVE_GROWER_APPLICATION_ID


# --------------------- Grower Profile Editor ---------------------
class TestGrowerProfile:
    def test_get_creates_default_profile(self, admin_session, grower_id):
        # Ensure isolated starting state - other suites may leave this grower published.
        admin_session.post(f"{BASE_URL}/api/admin/growers/{grower_id}/unpublish")
        r = admin_session.get(f"{BASE_URL}/api/admin/growers/{grower_id}/profile")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "profile" in data and "application" in data
        prof = data["profile"]
        assert prof["grower_id"] == grower_id
        assert prof["show_on_public_site"] is False
        # Idempotent — second call returns same id
        r2 = admin_session.get(f"{BASE_URL}/api/admin/growers/{grower_id}/profile")
        assert r2.status_code == 200
        assert r2.json()["profile"]["id"] == prof["id"]

    def test_patch_allowed_and_disallowed_fields(self, admin_session, grower_id):
        body = {
            "display_name": "TEST Display",
            "tagline": "TEST tagline",
            "story": "TEST story body",
            "varieties": ["Cafe au Lait", "Labyrinth"],
            "gallery_urls": ["https://example.com/a.jpg"],
            "instagram_handle": "@testfarm",
            "website_url": "https://example.com",
            "show_in_subscriber_match": True,
            # Disallowed fields should be silently ignored
            "id": "BOGUS-SHOULD-IGNORE",
            "grower_id": "BOGUS-GROWER-ID",
        }
        r = admin_session.patch(
            f"{BASE_URL}/api/admin/growers/{grower_id}/profile", json=body
        )
        assert r.status_code == 200, r.text
        prof = r.json()["profile"]
        assert prof["display_name"] == "TEST Display"
        assert prof["tagline"] == "TEST tagline"
        assert prof["varieties"] == ["Cafe au Lait", "Labyrinth"]
        # Disallowed fields must NOT overwrite
        assert prof["grower_id"] == grower_id
        assert prof["id"] != "BOGUS-SHOULD-IGNORE"

    def test_publish_sets_both_flags(self, admin_session, grower_id):
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/{grower_id}/publish")
        assert r.status_code == 200, r.text
        assert r.json().get("published") is True
        # Verify state
        g = admin_session.get(
            f"{BASE_URL}/api/admin/growers/{grower_id}/profile"
        ).json()["profile"]
        assert g["show_on_public_site"] is True
        assert g["show_in_territory_map"] is True
        assert g.get("published_at")

    def test_public_published_list_contains_grower(self, admin_session, grower_id):
        # Public endpoint (no auth)
        r = requests.get(f"{BASE_URL}/api/public/growers/published")
        assert r.status_code == 200
        ids = [g.get("grower_id") for g in r.json().get("growers", [])]
        assert grower_id in ids

    def test_unpublish_reverses_flags(self, admin_session, grower_id):
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/{grower_id}/unpublish")
        assert r.status_code == 200
        g = admin_session.get(
            f"{BASE_URL}/api/admin/growers/{grower_id}/profile"
        ).json()["profile"]
        assert g["show_on_public_site"] is False
        assert g["show_in_territory_map"] is False
        # Public list must no longer include it
        r2 = requests.get(f"{BASE_URL}/api/public/growers/published")
        ids = [g.get("grower_id") for g in r2.json().get("growers", [])]
        assert grower_id not in ids


# --------------------- Admin Test Mode Impersonation ---------------------
class TestImpersonation:
    @pytest.mark.parametrize(
        "role,expected_email,expected_redirect",
        [
            ("subscriber", "testsub@example.com", "/subscriber"),
            ("grower", "testgrower@heritagebloomclub.test", "/grower"),
            ("applicant", "testapplicant@heritagebloomclub.test", "/application"),
        ],
    )
    def test_impersonate_role(
        self, admin_session, role, expected_email, expected_redirect
    ):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": role}
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["ok"] is True
        assert data["role"] == role
        assert data["email"] == expected_email
        assert data["redirect"] == expected_redirect
        assert isinstance(data.get("access_token"), str) and data["access_token"]
        # Token must authenticate /api/auth/me as the fixture user
        me = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": f"Bearer {data['access_token']}"},
        )
        assert me.status_code == 200, me.text
        me_data = me.json()
        me_user = me_data.get("user", me_data)
        assert me_user.get("email") == expected_email

    def test_impersonate_is_idempotent_no_duplicate_users(self, admin_session):
        # Call twice for subscriber; second call must reuse the same user (no duplicates)
        r1 = admin_session.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "subscriber"}
        )
        r2 = admin_session.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "subscriber"}
        )
        assert r1.status_code == 200 and r2.status_code == 200
        # Same email — verify via /api/auth/me with each token returns same user id
        u1 = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": f"Bearer {r1.json()['access_token']}"},
        ).json()
        u2 = requests.get(
            f"{BASE_URL}/api/auth/me",
            headers={"Authorization": f"Bearer {r2.json()['access_token']}"},
        ).json()
        u1 = u1.get("user", u1)
        u2 = u2.get("user", u2)
        assert u1.get("id") == u2.get("id"), "Fixture user duplicated across calls"

    def test_impersonate_rejects_unknown_role(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "wizard"}
        )
        assert r.status_code == 400

    def test_impersonate_requires_admin_unauth(self):
        r = requests.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "subscriber"}
        )
        assert r.status_code in (401, 403), f"Got {r.status_code}: {r.text}"

    def test_impersonate_rejects_non_admin(self):
        # Use the test subscriber fixture token (only subscriber role) — should be 403
        s = requests.Session()
        # First we need to obtain a non-admin session. Use admin to mint a subscriber token,
        # then call the endpoint with ONLY that token (no admin cookies).
        admin = requests.Session()
        login = admin.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
        assert login.status_code == 200
        tok_resp = admin.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "subscriber"}
        )
        token = tok_resp.json()["access_token"]
        # Call without admin cookies — only bearer subscriber token
        r = s.post(
            f"{BASE_URL}/api/admin/test-mode/impersonate",
            json={"role": "grower"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code in (401, 403), f"Got {r.status_code}: {r.text}"
