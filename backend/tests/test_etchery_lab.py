"""Phase E3 - Etchery Partnership: Etchery Lab + role isolation.

Covers:
- Etchery partner login returns role=etchery
- Etchery role is BLOCKED from /api/admin/* endpoints that require admin
  (e.g. /api/admin/growers -> 403)
- Etchery role is ALLOWED on /api/admin/etchery/* sub-tree (notes, tag products,
  tag orders, watering blocks, lab posts) -> NOT 403
- Lab CRUD: list (with rollup), create, get, patch, status, delete
- Attachment add + delete (single tiny PNG data URL); rejection of non-data-URL,
  non-allowed mime, and >14MB payloads
- Comment add + delete
- Cross-role collaboration: admin can also act on lab posts created by etchery

Self-cleans created posts at the end of the module.
"""
from __future__ import annotations

import base64
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import club_admin_credentials, load_backend_url  # noqa: E402

BASE_URL = load_backend_url()
ADMIN_EMAIL, ADMIN_PWD = club_admin_credentials()
ETCHERY_EMAIL = "partner@theetcheryco.nz"
ETCHERY_PWD = "EtcheryBloom2026!"

# Tiny 1x1 transparent PNG (base64) used as a real allowed attachment
TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
TINY_PNG_DATA_URL = f"data:image/png;base64,{TINY_PNG_B64}"


# ---------------------- fixtures ----------------------
def _login(email: str, password: str) -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, f"login failed for {email}: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def etchery_session():
    return _login(ETCHERY_EMAIL, ETCHERY_PWD)


@pytest.fixture(scope="module")
def admin_session():
    return _login(ADMIN_EMAIL, ADMIN_PWD)


@pytest.fixture(scope="module")
def created_post_ids() -> list:
    return []


@pytest.fixture(scope="module", autouse=True)
def cleanup(admin_session, created_post_ids):
    yield
    for pid in created_post_ids:
        try:
            admin_session.delete(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        except Exception:
            pass


# ---------------------- A. Auth + role isolation ----------------------
class TestEtcheryAuth:
    def test_etchery_login_role(self):
        r = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": ETCHERY_EMAIL, "password": ETCHERY_PWD},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        user = body.get("user") or {}
        assert user.get("role") == "etchery", f"expected role=etchery, got {user}"

    def test_etchery_blocked_from_admin_growers(self, etchery_session):
        r = etchery_session.get(f"{BASE_URL}/api/admin/growers")
        assert r.status_code == 403, f"expected 403, got {r.status_code} {r.text[:200]}"

    def test_etchery_blocked_from_admin_applications(self, etchery_session):
        r = etchery_session.get(f"{BASE_URL}/api/admin/applications")
        # 403 expected; 404 would be a routing miss
        assert r.status_code == 403, f"expected 403, got {r.status_code}"

    def test_etchery_allowed_on_etchery_subtree(self, etchery_session):
        # Hit each major /admin/etchery endpoint and confirm we are NOT 403
        endpoints = [
            "/api/admin/etchery/notes",
            "/api/admin/etchery/tag-products",
            "/api/admin/etchery/tag-orders",
            "/api/admin/etchery/watering-blocks",
            "/api/admin/etchery/lab/posts",
        ]
        for ep in endpoints:
            r = etchery_session.get(f"{BASE_URL}{ep}")
            assert r.status_code != 403, f"etchery role wrongly forbidden on {ep}: {r.status_code} {r.text[:200]}"
            assert r.status_code < 500, f"server error on {ep}: {r.status_code} {r.text[:200]}"


# ---------------------- B. Lab CRUD as etchery ----------------------
class TestLabCRUD:
    def test_list_with_rollup_shape(self, etchery_session):
        r = etchery_session.get(f"{BASE_URL}/api/admin/etchery/lab/posts")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "posts" in data and isinstance(data["posts"], list)
        rollup = data.get("rollup") or {}
        for k in ("total", "open", "in_progress", "done", "attachments", "comments"):
            assert k in rollup, f"rollup missing key {k}: {rollup}"
            assert isinstance(rollup[k], int)

    def test_create_post_author_filled(self, etchery_session, created_post_ids):
        payload = {
            "kind": "idea",
            "title": f"TEST_lab_post_{uuid.uuid4().hex[:8]}",
            "body": "An idea posted by the regression test.",
            "tags": ["TEST_", "regression"],
            "attachments": [],
        }
        r = etchery_session.post(f"{BASE_URL}/api/admin/etchery/lab/posts", json=payload)
        assert r.status_code == 200, r.text
        post = r.json().get("post") or {}
        assert post.get("title") == payload["title"]
        assert post.get("kind") == "idea"
        assert post.get("status") == "open"
        author = post.get("author") or {}
        # author must be filled from logged-in user (etchery role)
        assert author.get("role") == "etchery", f"author role should be etchery, got {author}"
        assert author.get("name") or author.get("id"), f"author missing identity: {author}"
        assert "id" in post
        created_post_ids.append(post["id"])

    def test_get_single_post(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        r = etchery_session.get(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        assert r.status_code == 200, r.text
        assert r.json().get("post", {}).get("id") == pid

    def test_status_transition(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        for s in ("shortlisted", "in_progress", "done", "parked", "open"):
            r = etchery_session.post(
                f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/status",
                json={"status": s},
            )
            assert r.status_code == 200, f"{s}: {r.text}"
            assert r.json()["post"]["status"] == s


# ---------------------- C. Attachments ----------------------
class TestLabAttachments:
    def test_add_valid_png_attachment(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        payload = [{"name": "TEST_pixel.png", "mime": "image/png", "data_url": TINY_PNG_DATA_URL}]
        r = etchery_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/attachments",
            json=payload,
        )
        assert r.status_code == 200, r.text
        atts = r.json()["post"]["attachments"]
        assert len(atts) >= 1
        assert atts[-1]["mime"] == "image/png"
        assert atts[-1]["name"] == "TEST_pixel.png"
        assert "id" in atts[-1]

    def test_delete_attachment(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        # fetch current
        r = etchery_session.get(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        atts = r.json()["post"]["attachments"]
        assert atts, "no attachment to delete"
        aid = atts[-1]["id"]
        r = etchery_session.delete(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/attachments/{aid}"
        )
        assert r.status_code == 200, r.text
        remaining_ids = [a["id"] for a in r.json()["post"]["attachments"]]
        assert aid not in remaining_ids

    def test_reject_non_data_url(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        payload = [{"name": "evil.png", "mime": "image/png", "data_url": "https://example.com/foo.png"}]
        r = etchery_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/attachments", json=payload
        )
        assert r.status_code == 400, f"expected 400, got {r.status_code} {r.text}"

    def test_reject_bad_mime(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        bad = "data:application/x-msdownload;base64," + base64.b64encode(b"MZ\x00\x00").decode()
        payload = [{"name": "evil.exe", "mime": "application/x-msdownload", "data_url": bad}]
        r = etchery_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/attachments", json=payload
        )
        assert r.status_code == 400, f"expected 400, got {r.status_code} {r.text}"

    def test_reject_over_size_cap(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        # 15MB of zero bytes -> over 14MB cap
        big = b"\x00" * (15 * 1024 * 1024)
        b64 = base64.b64encode(big).decode()
        payload = [{
            "name": "TEST_big.bin",
            "mime": "application/octet-stream",
            "data_url": f"data:application/octet-stream;base64,{b64}",
        }]
        r = etchery_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/attachments", json=payload
        )
        assert r.status_code == 400, f"expected 400, got {r.status_code} {r.text[:200]}"


# ---------------------- D. Comments ----------------------
class TestLabComments:
    def test_add_comment(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        r = etchery_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/comments",
            json={"body": "Looks great. TEST_comment", "attachments": []},
        )
        assert r.status_code == 200, r.text
        comments = r.json()["post"]["comments"]
        assert comments
        c = comments[-1]
        assert c["body"].startswith("Looks great")
        assert (c.get("author") or {}).get("role") == "etchery"
        assert "id" in c

    def test_delete_comment(self, etchery_session, created_post_ids):
        pid = created_post_ids[-1]
        r = etchery_session.get(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        comments = r.json()["post"]["comments"]
        assert comments
        cid = comments[-1]["id"]
        r = etchery_session.delete(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/comments/{cid}"
        )
        assert r.status_code == 200, r.text
        remaining_ids = [c["id"] for c in r.json()["post"]["comments"]]
        assert cid not in remaining_ids


# ---------------------- E. Cross-role collaboration ----------------------
class TestCrossRole:
    def test_admin_can_list_and_comment_on_etchery_post(self, admin_session, created_post_ids):
        pid = created_post_ids[-1]
        # Admin can GET
        r = admin_session.get(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        assert r.status_code == 200, r.text
        # Admin can comment
        r = admin_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}/comments",
            json={"body": "TEST_admin_reply ack from admin", "attachments": []},
        )
        assert r.status_code == 200, r.text
        last = r.json()["post"]["comments"][-1]
        assert last.get("author", {}).get("role") == "admin"

    def test_admin_can_create_post(self, admin_session, created_post_ids):
        payload = {
            "kind": "decision",
            "title": f"TEST_admin_decision_{uuid.uuid4().hex[:6]}",
            "body": "Admin-authored decision",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/lab/posts", json=payload)
        assert r.status_code == 200, r.text
        post = r.json()["post"]
        assert post["author"]["role"] == "admin"
        created_post_ids.append(post["id"])


# ---------------------- F. Delete post ----------------------
class TestLabDelete:
    def test_delete_then_404(self, etchery_session, created_post_ids):
        # Create a fresh throwaway and delete it
        r = etchery_session.post(
            f"{BASE_URL}/api/admin/etchery/lab/posts",
            json={"kind": "question", "title": "TEST_tmp_for_delete", "body": ""},
        )
        assert r.status_code == 200
        pid = r.json()["post"]["id"]
        r = etchery_session.delete(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        assert r.status_code == 200
        r = etchery_session.get(f"{BASE_URL}/api/admin/etchery/lab/posts/{pid}")
        assert r.status_code == 404
