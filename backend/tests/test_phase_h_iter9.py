"""Phase H iteration 9 enhancements:
- POST /api/admin/grower-photos/upload (WebP compression, resize, validation, auth)
- GET /api/public/growers/{id} (single published profile, lookup by id or grower_id)
"""
from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

import pytest
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import load_backend_url, club_admin_credentials  # noqa: E402

BASE_URL = load_backend_url()
ADMIN_EMAIL, ADMIN_PASSWORD = club_admin_credentials()
ACTIVE_GROWER_APPLICATION_ID = "2872984a-188d-4dc8-afe7-10cd048c0bdc"


# --------------------- helpers ---------------------
def _png_data_url(w: int = 1, h: int = 1, color=(255, 0, 0)) -> str:
    im = Image.new("RGB", (w, h), color)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _jpeg_data_url(w: int, h: int) -> str:
    im = Image.new("RGB", (w, h), (200, 150, 50))
    # introduce some pattern so JPEG is non-trivial
    for x in range(0, w, 8):
        for y in range(0, h, 8):
            im.putpixel((x % w, y % h), ((x * 3) % 255, (y * 5) % 255, 128))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# --------------------- fixtures ---------------------
@pytest.fixture(scope="module")
def admin_session() -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.text}"
    return s


@pytest.fixture(scope="module")
def subscriber_token() -> str:
    """Get a non-admin token via admin impersonation."""
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    r2 = s.post(f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "subscriber"})
    if r2.status_code != 200:
        pytest.skip(f"Cannot impersonate subscriber: {r2.text}")
    return r2.json()["access_token"]


# --------------------- Upload endpoint ---------------------
class TestPhotoUpload:
    URL = "/api/admin/grower-photos/upload"

    def test_1x1_png_returns_webp(self, admin_session):
        data_url = _png_data_url(1, 1)
        r = admin_session.post(f"{BASE_URL}{self.URL}", json={"data_url": data_url})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["url"].startswith("data:image/webp;base64,")
        assert body["width"] == 1 and body["height"] == 1
        assert isinstance(body["size_bytes"], int) and body["size_bytes"] > 0

    def test_rejects_non_image_data_url(self, admin_session):
        # text data URL, not image
        bad = "data:text/plain;base64," + base64.b64encode(b"hello world").decode()
        r = admin_session.post(f"{BASE_URL}{self.URL}", json={"data_url": bad})
        assert r.status_code == 400
        detail = (r.json().get("detail") or "").lower()
        assert "base64 image" in detail or "not a valid image" in detail

    def test_rejects_garbage_image_bytes(self, admin_session):
        # claims to be image but body is not decodable as an image
        bad = "data:image/jpeg;base64," + base64.b64encode(b"not really a jpeg").decode()
        r = admin_session.post(f"{BASE_URL}{self.URL}", json={"data_url": bad})
        assert r.status_code == 400
        detail = (r.json().get("detail") or "").lower()
        assert "valid image" in detail or "base64 image" in detail

    def test_rejects_oversize_payload(self, admin_session):
        # Build a >12MB raw payload. base64 expands ~1.33x so 13MB raw -> ~17MB b64
        big_raw = b"\x00" * (13 * 1024 * 1024)
        bad = "data:image/jpeg;base64," + base64.b64encode(big_raw).decode()
        r = admin_session.post(f"{BASE_URL}{self.URL}", json={"data_url": bad})
        assert r.status_code == 413, f"Expected 413, got {r.status_code} {r.text[:200]}"

    def test_requires_auth_anonymous(self):
        r = requests.post(f"{BASE_URL}{self.URL}", json={"data_url": _png_data_url()})
        assert r.status_code in (401, 403), r.text

    def test_requires_admin_role(self, subscriber_token):
        r = requests.post(
            f"{BASE_URL}{self.URL}",
            json={"data_url": _png_data_url()},
            headers={"Authorization": f"Bearer {subscriber_token}"},
        )
        assert r.status_code == 403, f"Expected 403 for non-admin, got {r.status_code} {r.text}"

    def test_large_image_resized_to_1920(self, admin_session):
        data_url = _jpeg_data_url(4096, 4096)
        r = admin_session.post(f"{BASE_URL}{self.URL}", json={"data_url": data_url})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["url"].startswith("data:image/webp;base64,")
        assert body["width"] == 1920 and body["height"] == 1920, body

    def test_non_square_resize_maintains_aspect(self, admin_session):
        data_url = _jpeg_data_url(4000, 2000)
        r = admin_session.post(f"{BASE_URL}{self.URL}", json={"data_url": data_url})
        assert r.status_code == 200, r.text
        body = r.json()
        # Long edge 4000 -> 1920; short edge 2000 -> 960
        assert body["width"] == 1920
        assert body["height"] == 960


# --------------------- Public single grower endpoint ---------------------
class TestPublicGrower:
    @pytest.fixture(scope="class")
    def published_grower(self, admin_session):
        """Ensure the active grower has a published profile; return (profile_id, grower_id)."""
        gid = ACTIVE_GROWER_APPLICATION_ID
        # init profile
        r = admin_session.get(f"{BASE_URL}/api/admin/growers/{gid}/profile")
        assert r.status_code == 200, r.text
        prof = r.json()["profile"]
        # publish
        pr = admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/publish")
        assert pr.status_code == 200, pr.text
        yield prof["id"], gid
        # cleanup: unpublish to leave state clean
        admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/unpublish")

    def test_lookup_by_profile_id(self, published_grower):
        profile_id, _ = published_grower
        r = requests.get(f"{BASE_URL}/api/public/growers/{profile_id}")
        assert r.status_code == 200, r.text
        body = r.json()
        # public-safe fields only
        forbidden = {"show_on_public_site", "show_in_territory_map", "show_in_subscriber_match", "created_at", "updated_at", "user_id"}
        present_forbidden = forbidden & set(body.keys())
        assert not present_forbidden, f"Forbidden fields exposed: {present_forbidden}"
        # required fields
        for k in ("id", "grower_id", "display_name", "farm_name", "region", "varieties", "hero_photo_url", "gallery_urls"):
            assert k in body, f"Missing {k}"

    def test_lookup_by_grower_id(self, published_grower):
        _, grower_id = published_grower
        r = requests.get(f"{BASE_URL}/api/public/growers/{grower_id}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["grower_id"] == grower_id

    def test_404_for_unknown(self):
        r = requests.get(f"{BASE_URL}/api/public/growers/nonexistent-id-xyz-12345")
        assert r.status_code == 404

    def test_404_for_unpublished(self, admin_session, published_grower):
        _, gid = published_grower
        # unpublish then assert 404
        admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/unpublish")
        r = requests.get(f"{BASE_URL}/api/public/growers/{gid}")
        assert r.status_code == 404
        # re-publish so other tests in class still pass if reordered
        admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/publish")


# --------------------- Regression: Phase H base endpoints still work ---------------------
class TestPhaseHRegression:
    def test_admin_get_profile(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers/{ACTIVE_GROWER_APPLICATION_ID}/profile")
        assert r.status_code == 200

    def test_admin_patch_profile(self, admin_session):
        r = admin_session.patch(
            f"{BASE_URL}/api/admin/growers/{ACTIVE_GROWER_APPLICATION_ID}/profile",
            json={"tagline": "TEST_iter9 tagline"},
        )
        assert r.status_code == 200
        assert r.json()["profile"]["tagline"] == "TEST_iter9 tagline"

    def test_publish_unpublish_cycle(self, admin_session):
        gid = ACTIVE_GROWER_APPLICATION_ID
        r = admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/publish")
        assert r.status_code == 200 and r.json()["published"] is True
        r2 = admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/unpublish")
        assert r2.status_code == 200 and r2.json()["published"] is False

    def test_public_published_list(self):
        r = requests.get(f"{BASE_URL}/api/public/growers/published")
        assert r.status_code == 200
        body = r.json()
        assert "growers" in body and "count" in body

    def test_impersonate(self, admin_session):
        r = admin_session.post(f"{BASE_URL}/api/admin/test-mode/impersonate", json={"role": "grower"})
        assert r.status_code == 200
        assert "access_token" in r.json()
