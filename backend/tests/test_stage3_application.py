"""End-to-end backend tests for Stage 3 — Grower Application System.

Covers:
- Stage 3 locked when user hasn't completed Stage 2 (acknowledgement)
- Stage 3 unlocked after KC + acknowledgement
- GET /api/me/application creates a draft on first call
- PUT /api/me/application persists draft data
- POST /api/me/application/submit returns 400 with detail.missing when incomplete
- Submit with full data → 200 with score breakdown, status="submitted"
- Editing after submit is rejected (400)
- Admin: list, filter by status, detail, decisions (under_review, more_info, approve, reject)
- After more_info_requested, applicant can edit draft again
- Unauthenticated access returns 401
"""
import os
import time
import requests
import pytest

def _load_backend_url():
    url = os.environ.get("REACT_APP_BACKEND_URL")
    if not url:
        env_path = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", ".env")
        env_path = os.path.abspath(env_path)
        if os.path.exists(env_path):
            with open(env_path) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("REACT_APP_BACKEND_URL="):
                        url = line.split("=", 1)[1].strip()
                        break
    if not url:
        raise RuntimeError("REACT_APP_BACKEND_URL not configured")
    return url.rstrip("/")


BASE_URL = _load_backend_url()
ADMIN_EMAIL = "admin@heritagedahlias.co.nz"
ADMIN_PASSWORD = "BloomAdmin2026!"

KC_CORRECT = {"q1": 1, "q2": 2, "q3": 1, "q4": 2, "q5": 1}
TINY_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGNgAAIAAAUAAeImBZsAAAAASUVORK5CYII="
)


def _full_app_data():
    return {
        "full_legal_name": "TEST Eleanor Whitaker",
        "phone": "+64 27 555 0101",
        "farm_name": "TEST Heritage Flowers",
        "address_line": "12 Heritage Lane",
        "town_city": "Havelock North",
        "region": "Hawke's Bay",
        "postcode": "4130",
        "ownership": "owned",
        "growing_area_sqm": 350,
        "years_growing": 8,
        "dahlia_years": 5,
        "crops_grown": ["dahlias", "cosmos", "zinnias"],
        "current_outlets": ["farmers market", "weddings"],
        "scale_description": "Small heritage flower farm focused on cut flowers and weddings.",
        "has_refrigeration": True,
        "has_packing_space": True,
        "has_reliable_vehicle": True,
        "can_deliver_locally": True,
        "delivery_radius_km": 40,
        "target_subscribers": 25,
        "season_start_month": "December",
        "season_end_month": "April",
        "weekly_capacity_boxes": 30,
        "references": [
            {
                "name": "Margaret Lee",
                "email": "margaret@example.com",
                "phone": "+64 27 555 0202",
                "role": "Florist",
                "relationship": "Wholesale customer for 4 years",
            },
            {
                "name": "Tom Wallace",
                "email": "tom@example.com",
                "phone": "+64 27 555 0303",
                "role": "Mentor",
                "relationship": "Industry peer",
            },
        ],
        "why_join": (
            "I have spent the last eight years building a sustainable heritage flower farm in Hawke's Bay "
            "and I am ready to commit to the Bloom Club model and its values."
        ),
        "vision_statement": (
            "Build a thriving local subscription community of 30 households receiving heritage flowers fortnightly."
        ),
        "unique_strengths": "Deep dahlia experience, on-site refrigeration, and reliable delivery network.",
        "photos": [
            {"data_url": TINY_PNG, "caption": "Field 1"},
            {"data_url": TINY_PNG, "caption": "Packing shed"},
        ],
    }


# ---------------- Fixtures ----------------
@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


def _register_grower(prefix: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    ts = int(time.time() * 1000)
    email = f"TEST_{prefix}+{ts}@example.com"
    r = s.post(
        f"{BASE_URL}/api/auth/register",
        json={
            "name": f"TEST {prefix}",
            "email": email,
            "password": "Bloom2026!",
            "farm_name": "TEST Farm",
            "region": "Hawke's Bay",
        },
    )
    assert r.status_code == 200, f"Register failed: {r.text}"
    s.test_email = email
    s.test_user_id = r.json()["user"]["id"]
    return s


def _complete_stage2(s: requests.Session):
    """Pass knowledge check + acknowledgement so stage3_unlocked=True."""
    answers = [{"question_id": qid, "answer_index": idx} for qid, idx in KC_CORRECT.items()]
    r = s.post(f"{BASE_URL}/api/knowledge-check/submit", json={"answers": answers})
    assert r.status_code == 200 and r.json()["result"]["passed"] is True
    r = s.post(
        f"{BASE_URL}/api/acknowledgement/submit",
        json={
            "reviewed_prospectus": True,
            "understood_model": True,
            "understood_revenue": True,
            "understood_legal": True,
            "wish_to_proceed": True,
            "full_legal_name": "TEST Eleanor Whitaker",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["stage3_unlocked"] is True


@pytest.fixture(scope="module")
def locked_grower():
    """A grower who has NOT completed Stage 2 — used for locked-state tests."""
    return _register_grower("locked")


@pytest.fixture(scope="module")
def unlocked_grower():
    s = _register_grower("unlocked")
    _complete_stage2(s)
    return s


# ---------------- Locked state ----------------
class TestStage3Locked:
    def test_get_application_locked(self, locked_grower):
        r = locked_grower.get(f"{BASE_URL}/api/me/application")
        assert r.status_code == 403
        assert "Stage 2" in r.json().get("detail", "") or "unlock" in r.json().get("detail", "").lower()

    def test_put_application_locked(self, locked_grower):
        r = locked_grower.put(
            f"{BASE_URL}/api/me/application",
            json={"data": {"full_legal_name": "X"}},
        )
        assert r.status_code == 403

    def test_submit_application_locked(self, locked_grower):
        r = locked_grower.post(f"{BASE_URL}/api/me/application/submit")
        assert r.status_code == 403


# ---------------- Draft flow ----------------
class TestApplicationDraft:
    def test_get_creates_draft(self, unlocked_grower):
        r = unlocked_grower.get(f"{BASE_URL}/api/me/application")
        assert r.status_code == 200, r.text
        body = r.json()
        app = body["application"]
        assert app["status"] == "draft"
        assert app["score"] is None
        assert "completion" in app and app["completion"]["complete"] is False
        assert isinstance(app["completion"]["missing"], list) and len(app["completion"]["missing"]) > 0

    def test_put_persists_data(self, unlocked_grower):
        # Save partial draft
        partial = {"full_legal_name": "TEST Eleanor Whitaker", "phone": "+64 27 555 0101"}
        r = unlocked_grower.put(f"{BASE_URL}/api/me/application", json={"data": partial})
        assert r.status_code == 200, r.text
        app = r.json()["application"]
        assert app["data"]["full_legal_name"] == "TEST Eleanor Whitaker"
        assert app["data"]["phone"] == "+64 27 555 0101"
        # GET should return persisted value
        r2 = unlocked_grower.get(f"{BASE_URL}/api/me/application")
        assert r2.json()["application"]["data"]["full_legal_name"] == "TEST Eleanor Whitaker"

    def test_submit_incomplete_returns_400_with_missing(self, unlocked_grower):
        r = unlocked_grower.post(f"{BASE_URL}/api/me/application/submit")
        assert r.status_code == 400, r.text
        detail = r.json()["detail"]
        # detail may be dict {message, missing} or stringified — backend returns dict
        assert isinstance(detail, dict)
        assert "missing" in detail and isinstance(detail["missing"], list)
        assert len(detail["missing"]) > 0

    def test_submit_full_application(self, unlocked_grower):
        r = unlocked_grower.put(f"{BASE_URL}/api/me/application", json={"data": _full_app_data()})
        assert r.status_code == 200, r.text
        assert r.json()["application"]["completion"]["complete"] is True

        r2 = unlocked_grower.post(f"{BASE_URL}/api/me/application/submit")
        assert r2.status_code == 200, r2.text
        app = r2.json()["application"]
        assert app["status"] == "submitted"
        assert app["submitted_at"] is not None
        assert app["score"] is not None
        assert "breakdown" in app["score"]
        assert app["score"]["score"] >= 70  # should be a strong-ish score
        assert app["score"]["tier"] in ("strong", "promising", "needs_review")

    def test_cannot_edit_after_submit(self, unlocked_grower):
        r = unlocked_grower.put(
            f"{BASE_URL}/api/me/application",
            json={"data": _full_app_data()},
        )
        assert r.status_code == 400


# ---------------- Admin flows ----------------
class TestAdminApplications:
    def test_unauthorized_admin_endpoint(self):
        s = requests.Session()
        r = s.get(f"{BASE_URL}/api/admin/applications")
        assert r.status_code == 401

    def test_grower_cannot_access_admin(self, locked_grower):
        r = locked_grower.get(f"{BASE_URL}/api/admin/applications")
        assert r.status_code in (401, 403)

    def test_admin_list_includes_submission(self, admin_session, unlocked_grower):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications")
        assert r.status_code == 200
        apps = r.json()["applications"]
        ids = {a["user"]["id"] for a in apps if a.get("user")}
        assert unlocked_grower.test_user_id in ids

    def test_admin_filter_by_status(self, admin_session, unlocked_grower):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications", params={"status": "submitted"})
        assert r.status_code == 200
        apps = r.json()["applications"]
        assert all(a["application"]["status"] == "submitted" for a in apps)
        assert unlocked_grower.test_user_id in {a["user"]["id"] for a in apps if a.get("user")}

    def test_admin_filter_returns_empty_for_unused_status(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications", params={"status": "nonexistent_status"})
        assert r.status_code == 200
        assert r.json()["applications"] == []

    def test_admin_detail(self, admin_session, unlocked_grower):
        # find application id
        r = admin_session.get(f"{BASE_URL}/api/admin/applications", params={"status": "submitted"})
        target = next(a for a in r.json()["applications"] if a["user"]["id"] == unlocked_grower.test_user_id)
        app_id = target["application"]["id"]
        r2 = admin_session.get(f"{BASE_URL}/api/admin/applications/{app_id}")
        assert r2.status_code == 200
        body = r2.json()
        assert body["application"]["id"] == app_id
        assert body["application"]["data"]["farm_name"] == "TEST Heritage Flowers"

    def test_admin_invalid_decision(self, admin_session, unlocked_grower):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications", params={"status": "submitted"})
        app_id = next(a["application"]["id"] for a in r.json()["applications"] if a["user"]["id"] == unlocked_grower.test_user_id)
        r2 = admin_session.post(
            f"{BASE_URL}/api/admin/applications/{app_id}/decision",
            json={"status": "garbage", "notes": "x"},
        )
        # 400 for bad status OR 422 if Literal validation rejects it at pydantic level
        assert r2.status_code in (400, 422)

    def test_admin_under_review_then_more_info_reopens_wizard(self, admin_session, unlocked_grower):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications", params={"status": "submitted"})
        app_id = next(a["application"]["id"] for a in r.json()["applications"] if a["user"]["id"] == unlocked_grower.test_user_id)
        # Under review
        r2 = admin_session.post(
            f"{BASE_URL}/api/admin/applications/{app_id}/decision",
            json={"status": "under_review", "notes": "Reviewing"},
        )
        assert r2.status_code == 200 and r2.json()["application"]["status"] == "under_review"

        # Request more info
        r3 = admin_session.post(
            f"{BASE_URL}/api/admin/applications/{app_id}/decision",
            json={"status": "more_info_requested", "notes": "Please add photos of cooler."},
        )
        assert r3.status_code == 200
        assert r3.json()["application"]["status"] == "more_info_requested"
        assert r3.json()["application"]["review_notes"] == "Please add photos of cooler."

        # Applicant should now be able to PUT again
        r4 = unlocked_grower.put(
            f"{BASE_URL}/api/me/application",
            json={"data": _full_app_data()},
        )
        assert r4.status_code == 200, r4.text

        # And re-submit
        r5 = unlocked_grower.post(f"{BASE_URL}/api/me/application/submit")
        assert r5.status_code == 200
        assert r5.json()["application"]["status"] == "submitted"

    def test_admin_approve(self, admin_session, unlocked_grower):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications", params={"status": "submitted"})
        app_id = next(a["application"]["id"] for a in r.json()["applications"] if a["user"]["id"] == unlocked_grower.test_user_id)
        r2 = admin_session.post(
            f"{BASE_URL}/api/admin/applications/{app_id}/decision",
            json={"status": "approved", "notes": "Welcome aboard."},
        )
        assert r2.status_code == 200
        app = r2.json()["application"]
        assert app["status"] == "approved"
        assert app["decision_at"] is not None
        assert app["review_notes"] == "Welcome aboard."

        # Applicant sees approved status
        r3 = unlocked_grower.get(f"{BASE_URL}/api/me/application")
        assert r3.status_code == 200
        assert r3.json()["application"]["status"] == "approved"


# ---------------- Reject flow on a separate grower ----------------
class TestRejectFlow:
    def test_reject_decision(self, admin_session):
        s = _register_grower("reject")
        _complete_stage2(s)
        r = s.put(f"{BASE_URL}/api/me/application", json={"data": _full_app_data()})
        assert r.status_code == 200
        r = s.post(f"{BASE_URL}/api/me/application/submit")
        assert r.status_code == 200
        app_id = r.json()["application"]["id"]

        r2 = admin_session.post(
            f"{BASE_URL}/api/admin/applications/{app_id}/decision",
            json={"status": "rejected", "notes": "Not a fit at this time."},
        )
        assert r2.status_code == 200
        assert r2.json()["application"]["status"] == "rejected"
        assert r2.json()["application"]["review_notes"] == "Not a fit at this time."

    def test_admin_detail_404(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications/does-not-exist")
        assert r.status_code == 404
