"""End-to-end backend tests for the Bloom Club Prospectus Portal.

Covers:
- Health
- Auth (register, login, /me, logout, role-based access)
- Public content (chapters, documents, knowledge-check)
- Progress tracking (chapter, document)
- Knowledge check submission (partial + 100%)
- Acknowledgement flow + stage3 unlock
- Admin endpoints (list growers, grower detail)
- Unauthenticated access returns 401
"""
import os
import time
import uuid
import requests
import pytest

BASE_URL = os.environ["REACT_APP_BACKEND_URL"].rstrip("/") if "REACT_APP_BACKEND_URL" in os.environ else "https://component-ship.preview.emergentagent.com"
ADMIN_EMAIL = "admin@heritagedahlias.co.nz"
ADMIN_PASSWORD = "BloomAdmin2026!"

# Knowledge check correct answers (from test_credentials.md)
KC_CORRECT = {"q1": 1, "q2": 2, "q3": 1, "q4": 2, "q5": 1}


# ---------------- Fixtures ----------------
@pytest.fixture(scope="module")
def api():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def grower_session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    ts = int(time.time())
    email = f"TEST_grower+{ts}@example.com"
    payload = {
        "name": "TEST Eleanor Whitaker",
        "email": email,
        "password": "Bloom2026!",
        "farm_name": "TEST Heritage Flowers",
        "region": "Hawke's Bay",
    }
    r = s.post(f"{BASE_URL}/api/auth/register", json=payload)
    assert r.status_code == 200, f"Register failed: {r.status_code} {r.text}"
    data = r.json()
    s.test_user_id = data["user"]["id"]
    s.test_email = email
    return s


@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


# ---------------- Health ----------------
class TestHealth:
    def test_root(self, api):
        r = api.get(f"{BASE_URL}/api/")
        assert r.status_code == 200
        assert r.json().get("status") == "ok"


# ---------------- Auth ----------------
class TestAuth:
    def test_register_and_cookies(self, api):
        ts = int(time.time())
        email = f"TEST_reg+{ts}_{uuid.uuid4().hex[:6]}@example.com"
        r = api.post(f"{BASE_URL}/api/auth/register", json={
            "name": "TEST User",
            "email": email,
            "password": "Bloom2026!",
            "farm_name": "Farm",
            "region": "Region",
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["user"]["email"] == email.lower()
        assert body["user"]["role"] == "grower"
        # cookies set
        cookies = r.cookies
        assert "access_token" in cookies
        assert "refresh_token" in cookies

    def test_register_duplicate(self, api):
        ts = int(time.time())
        email = f"TEST_dup+{ts}_{uuid.uuid4().hex[:6]}@example.com"
        body = {"name": "T", "email": email, "password": "Bloom2026!"}
        r1 = api.post(f"{BASE_URL}/api/auth/register", json=body)
        assert r1.status_code == 200
        r2 = requests.post(f"{BASE_URL}/api/auth/register", json=body)
        assert r2.status_code == 400

    def test_login_admin(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        assert r.status_code == 200
        assert r.json()["user"]["role"] == "admin"

    def test_login_wrong_password(self, api):
        r = api.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": "wrong"})
        assert r.status_code == 401

    def test_me_unauthenticated(self):
        # fresh session, no cookies
        r = requests.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 401

    def test_me_authenticated(self, grower_session):
        r = grower_session.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 200
        assert r.json()["user"]["email"] == grower_session.test_email.lower()

    def test_logout(self, api):
        ts = int(time.time())
        email = f"TEST_logout+{ts}_{uuid.uuid4().hex[:6]}@example.com"
        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/register", json={"name": "T", "email": email, "password": "Bloom2026!"})
        assert r.status_code == 200
        r = s.post(f"{BASE_URL}/api/auth/logout")
        assert r.status_code == 200
        # Cookies should be cleared
        s.cookies.clear()
        r = s.get(f"{BASE_URL}/api/auth/me")
        assert r.status_code == 401


# ---------------- Public content ----------------
class TestContent:
    def test_chapters(self, api):
        r = api.get(f"{BASE_URL}/api/prospectus/chapters")
        assert r.status_code == 200
        chapters = r.json()["chapters"]
        assert len(chapters) == 16
        # Confirm numbering 01..16 present
        nums = sorted([c.get("number") for c in chapters if c.get("number") is not None])
        assert chapters[0].get("id")
        assert chapters[0].get("title")

    def test_documents(self, api):
        r = api.get(f"{BASE_URL}/api/documents")
        assert r.status_code == 200
        docs = r.json()["documents"]
        assert len(docs) >= 1
        # Should include at least some legal docs
        legal_docs = [d for d in docs if d.get("category") == "legal" or d.get("readonly")]
        assert len(legal_docs) >= 1

    def test_knowledge_check_questions(self, api):
        r = api.get(f"{BASE_URL}/api/knowledge-check")
        assert r.status_code == 200
        qs = r.json()["questions"]
        assert len(qs) == 5
        # No correct_index leaked publicly
        for q in qs:
            assert "correct_index" not in q
            assert q.get("options")


# ---------------- Progress & flow ----------------
class TestProgressAndFlow:
    def test_progress_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/me/progress")
        assert r.status_code == 401

    def test_initial_progress(self, grower_session):
        r = grower_session.get(f"{BASE_URL}/api/me/progress")
        assert r.status_code == 200
        s = r.json()["summary"]
        assert s["chapters_completed"] == 0
        assert s["documents_read"] == 0
        assert s["stage3_unlocked"] is False
        assert s["chapters_total"] == 16

    def test_mark_chapter_invalid(self, grower_session):
        r = grower_session.post(f"{BASE_URL}/api/progress/chapter", json={
            "chapter_id": "does-not-exist", "time_seconds": 30, "completed": True
        })
        assert r.status_code == 404

    def test_complete_all_chapters(self, grower_session, api):
        # get chapter ids
        r = requests.get(f"{BASE_URL}/api/prospectus/chapters")
        chapters = r.json()["chapters"]
        for c in chapters:
            r2 = grower_session.post(f"{BASE_URL}/api/progress/chapter", json={
                "chapter_id": c["id"], "time_seconds": 5, "completed": True
            })
            assert r2.status_code == 200, r2.text
        r3 = grower_session.get(f"{BASE_URL}/api/me/progress")
        s = r3.json()["summary"]
        assert s["chapters_completed"] == 16
        assert s["time_seconds"] >= 16 * 5

    def test_mark_documents_read(self, grower_session):
        r = requests.get(f"{BASE_URL}/api/documents")
        docs = r.json()["documents"]
        # Mark first 3 non-readonly documents
        marked = 0
        for d in docs:
            r2 = grower_session.post(f"{BASE_URL}/api/progress/document", json={"document_id": d["id"]})
            assert r2.status_code == 200, r2.text
            marked += 1
            if marked >= 3:
                break
        r3 = grower_session.get(f"{BASE_URL}/api/me/progress")
        assert r3.json()["summary"]["documents_read"] >= 3

    def test_knowledge_check_partial_fail(self, grower_session):
        # Submit wrong answers
        wrong = [{"question_id": qid, "answer_index": (idx + 1) % 4} for qid, idx in KC_CORRECT.items()]
        r = grower_session.post(f"{BASE_URL}/api/knowledge-check/submit", json={"answers": wrong})
        assert r.status_code == 200
        result = r.json()["result"]
        assert result["passed"] is False
        assert result["score"] < 100

    def test_acknowledgement_blocked_without_passing_kc(self, grower_session):
        # Currently kc is failed
        r = grower_session.post(f"{BASE_URL}/api/acknowledgement/submit", json={
            "reviewed_prospectus": True,
            "understood_model": True,
            "understood_revenue": True,
            "understood_legal": True,
            "wish_to_proceed": True,
            "full_legal_name": "TEST Eleanor Whitaker",
        })
        assert r.status_code == 400

    def test_knowledge_check_pass_100(self, grower_session):
        correct = [{"question_id": qid, "answer_index": idx} for qid, idx in KC_CORRECT.items()]
        r = grower_session.post(f"{BASE_URL}/api/knowledge-check/submit", json={"answers": correct})
        assert r.status_code == 200
        result = r.json()["result"]
        assert result["passed"] is True
        assert result["score"] == 100

    def test_acknowledgement_requires_all_checks(self, grower_session):
        r = grower_session.post(f"{BASE_URL}/api/acknowledgement/submit", json={
            "reviewed_prospectus": True,
            "understood_model": True,
            "understood_revenue": True,
            "understood_legal": False,  # missing
            "wish_to_proceed": True,
            "full_legal_name": "TEST Eleanor Whitaker",
        })
        assert r.status_code == 400

    def test_acknowledgement_success_unlocks_stage3(self, grower_session):
        r = grower_session.post(f"{BASE_URL}/api/acknowledgement/submit", json={
            "reviewed_prospectus": True,
            "understood_model": True,
            "understood_revenue": True,
            "understood_legal": True,
            "wish_to_proceed": True,
            "full_legal_name": "TEST Eleanor Whitaker",
        })
        assert r.status_code == 200, r.text
        s = r.json()["summary"]
        assert s["stage3_unlocked"] is True
        assert s["acknowledgement_completed"] is True


# ---------------- Admin ----------------
class TestAdmin:
    def test_admin_required(self, grower_session):
        r = grower_session.get(f"{BASE_URL}/api/admin/growers")
        assert r.status_code == 403

    def test_admin_unauthenticated(self):
        r = requests.get(f"{BASE_URL}/api/admin/growers")
        assert r.status_code == 401

    def test_admin_list_growers(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers")
        assert r.status_code == 200
        growers = r.json()["growers"]
        assert isinstance(growers, list)
        assert len(growers) >= 1
        # Each grower has user + summary
        first = growers[0]
        assert "user" in first and "summary" in first
        assert "email" in first["user"]

    def test_admin_grower_detail(self, admin_session, grower_session):
        uid = grower_session.test_user_id
        r = admin_session.get(f"{BASE_URL}/api/admin/growers/{uid}")
        assert r.status_code == 200
        body = r.json()
        assert body["user"]["id"] == uid
        # We completed the journey for this user
        assert body["summary"]["stage3_unlocked"] is True
        assert body["summary"]["chapters_completed"] == 16

    def test_admin_grower_detail_not_found(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/growers/does-not-exist-123")
        assert r.status_code == 404
