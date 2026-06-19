"""Backend tests for Stage 3 post-approval signing + signature pack.

Covers:
- GET /api/signature-pack: returns exactly 7 required documents with doc-leg-01 primary.
- POST /api/me/application/sign:
    * 401 when unauthenticated
    * 400 when application is still 'submitted' (not approved)
    * 400 when document_id is not in required list (e.g. doc-key-01)
    * 400 when confirm=False
    * Happy path on approved app — returns signature audit details
    * 400 when signing the same document twice
    * After signing all 7 required docs, status auto-transitions to 'active'
      and activated_at is set
- GET /api/me/application after signing exposes signatures + signature_status
"""
import os
import time
import requests
import pytest

REQUIRED_DOCS = [
    "doc-leg-01", "doc-leg-02", "doc-leg-03",
    "doc-leg-05", "doc-leg-06", "doc-leg-07", "doc-leg-10",
]
PRIMARY = "doc-leg-01"
KC_CORRECT = {"q1": 1, "q2": 2, "q3": 1, "q4": 2, "q5": 1}
TINY_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGNgAAIAAAUAAeImBZsAAAAASUVORK5CYII="
)


def _load_backend_url():
    url = os.environ.get("REACT_APP_BACKEND_URL")
    if not url:
        env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend", ".env"))
        if os.path.exists(env_path):
            with open(env_path) as f:
                for line in f:
                    if line.strip().startswith("REACT_APP_BACKEND_URL="):
                        url = line.split("=", 1)[1].strip()
                        break
    if not url:
        raise RuntimeError("REACT_APP_BACKEND_URL not configured")
    return url.rstrip("/")


BASE_URL = _load_backend_url()
ADMIN_EMAIL = "admin@heritagedahlias.co.nz"
ADMIN_PASSWORD = "BloomAdmin2026!"


def _full_app_data():
    return {
        "full_legal_name": "TEST Sign Grower",
        "phone": "+64 27 555 0101",
        "farm_name": "TEST Sign Farm",
        "address_line": "12 Sign Lane",
        "town_city": "Havelock North",
        "region": "Hawke's Bay",
        "postcode": "4130",
        "ownership": "owned",
        "growing_area_sqm": 350,
        "years_growing": 8,
        "dahlia_years": 5,
        "crops_grown": ["dahlias"],
        "current_outlets": ["markets"],
        "scale_description": "Heritage cut flower farm.",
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
            {"name": "Ref One", "email": "r1@example.com", "phone": "+64 27 555 0202",
             "role": "Florist", "relationship": "Customer"},
            {"name": "Ref Two", "email": "r2@example.com", "phone": "+64 27 555 0303",
             "role": "Mentor", "relationship": "Peer"},
        ],
        "why_join": "I have built a heritage flower farm and I am ready to commit to the Bloom Club model and its values fully.",
        "vision_statement": "Build a thriving subscription community delivering heritage flowers fortnightly to households.",
        "unique_strengths": "Deep experience with dahlias, on-site refrigeration, reliable delivery.",
        "photos": [{"data_url": TINY_PNG, "caption": "Field"}],
    }


def _register():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    ts = int(time.time() * 1000)
    email = f"TEST_sign+{ts}@example.com"
    r = s.post(f"{BASE_URL}/api/auth/register", json={
        "name": "TEST Sign", "email": email, "password": "Bloom2026!",
        "farm_name": "TEST Farm", "region": "Hawke's Bay",
    })
    assert r.status_code == 200, r.text
    s.email = email
    s.user_id = r.json()["user"]["id"]
    return s


def _complete_stage2(s):
    answers = [{"question_id": q, "answer_index": i} for q, i in KC_CORRECT.items()]
    r = s.post(f"{BASE_URL}/api/knowledge-check/submit", json={"answers": answers})
    assert r.status_code == 200 and r.json()["result"]["passed"]
    r = s.post(f"{BASE_URL}/api/acknowledgement/submit", json={
        "reviewed_prospectus": True, "understood_model": True,
        "understood_revenue": True, "understood_legal": True,
        "wish_to_proceed": True, "full_legal_name": "TEST Sign Grower",
    })
    assert r.status_code == 200


def _submit_application(s):
    r = s.put(f"{BASE_URL}/api/me/application", json={"data": _full_app_data()})
    assert r.status_code == 200, r.text
    r = s.post(f"{BASE_URL}/api/me/application/submit")
    assert r.status_code == 200, r.text
    return r.json()["application"]["id"]


@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return s


def _approve(admin_session, app_id, notes="Welcome."):
    r = admin_session.post(
        f"{BASE_URL}/api/admin/applications/{app_id}/decision",
        json={"status": "approved", "notes": notes},
    )
    assert r.status_code == 200 and r.json()["application"]["status"] == "approved"


# ---------------- Signature pack endpoint ----------------
class TestSignaturePack:
    def test_signature_pack_lists_seven_docs(self):
        r = requests.get(f"{BASE_URL}/api/signature-pack")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["primary"] == PRIMARY
        ids = [d["id"] for d in body["documents"]]
        assert ids == REQUIRED_DOCS, f"order/contents drift: {ids}"
        # primary flag exactly on doc-leg-01
        primaries = [d for d in body["documents"] if d.get("is_primary")]
        assert len(primaries) == 1 and primaries[0]["id"] == PRIMARY
        # Each doc carries title + pages (>=0)
        for d in body["documents"]:
            assert d["title"]
            assert isinstance(d.get("pages", 0), int)


# ---------------- Signing endpoint validation ----------------
class TestSignValidation:
    def test_unauthenticated_returns_401(self):
        r = requests.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": PRIMARY, "signed_name": "Some Name", "confirm": True},
        )
        assert r.status_code == 401

    def test_sign_requires_approved_status(self):
        s = _register()
        _complete_stage2(s)
        _submit_application(s)  # status=submitted, not approved
        r = s.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": PRIMARY, "signed_name": "TEST Sign Grower", "confirm": True},
        )
        assert r.status_code == 400
        assert "approved" in r.json()["detail"].lower()

    def test_invalid_doc_id_rejected(self, admin_session):
        s = _register()
        _complete_stage2(s)
        app_id = _submit_application(s)
        _approve(admin_session, app_id)
        r = s.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": "doc-key-01", "signed_name": "TEST Sign Grower", "confirm": True},
        )
        assert r.status_code == 400
        assert "signature pack" in r.json()["detail"].lower()

    def test_confirm_false_rejected(self, admin_session):
        s = _register()
        _complete_stage2(s)
        app_id = _submit_application(s)
        _approve(admin_session, app_id)
        r = s.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": PRIMARY, "signed_name": "TEST Sign Grower", "confirm": False},
        )
        assert r.status_code == 400
        assert "confirm" in r.json()["detail"].lower()

    def test_short_name_pydantic_422(self, admin_session):
        s = _register()
        _complete_stage2(s)
        app_id = _submit_application(s)
        _approve(admin_session, app_id)
        r = s.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": PRIMARY, "signed_name": "A", "confirm": True},
        )
        assert r.status_code in (400, 422)


# ---------------- Happy path: full signing flow → active ----------------
class TestFullSigningFlow:
    def test_sign_all_seven_activates_application(self, admin_session):
        s = _register()
        _complete_stage2(s)
        app_id = _submit_application(s)
        _approve(admin_session, app_id, notes="Excellent application.")

        # Initial application state pre-signing
        r = s.get(f"{BASE_URL}/api/me/application")
        assert r.status_code == 200
        body = r.json()
        assert body["application"]["status"] == "approved"
        assert body["signature_status"]["signed_count"] == 0
        assert body["signature_status"]["total"] == 7
        assert body["signature_status"]["complete"] is False
        assert body["application"]["activated_at"] in (None, "")

        # Sign primary first — verify audit fields
        r = s.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": PRIMARY, "signed_name": "TEST Sign Grower", "confirm": True},
        )
        assert r.status_code == 200, r.text
        sig = r.json()["signature"]
        assert sig["document_id"] == PRIMARY
        assert sig["document_title"]
        assert sig["document_hash"] and len(sig["document_hash"]) == 64  # sha256 hex
        assert sig["signed_name"] == "TEST Sign Grower"
        assert sig["signed_at"]
        assert "ip" in sig
        assert "user_agent" in sig
        assert r.json()["signature_status"]["signed_count"] == 1
        assert r.json()["application"]["status"] == "approved"

        # Cannot re-sign same doc
        r2 = s.post(
            f"{BASE_URL}/api/me/application/sign",
            json={"document_id": PRIMARY, "signed_name": "TEST Sign Grower", "confirm": True},
        )
        assert r2.status_code == 400
        assert "already signed" in r2.json()["detail"].lower()

        # Sign the rest (status should remain approved until last one)
        for doc_id in REQUIRED_DOCS[1:]:
            r = s.post(
                f"{BASE_URL}/api/me/application/sign",
                json={"document_id": doc_id, "signed_name": "TEST Sign Grower", "confirm": True},
            )
            assert r.status_code == 200, f"{doc_id}: {r.text}"

        body = r.json()
        assert body["signature_status"]["signed_count"] == 7
        assert body["signature_status"]["complete"] is True
        assert body["application"]["status"] == "active"
        assert body["application"]["activated_at"]
        assert len(body["application"]["signatures"]) == 7

        # GET re-confirms persisted state
        r = s.get(f"{BASE_URL}/api/me/application")
        assert r.status_code == 200
        body = r.json()
        assert body["application"]["status"] == "active"
        assert body["application"]["activated_at"]
        assert len(body["application"]["signatures"]) == 7
        ids = [sg["document_id"] for sg in body["application"]["signatures"]]
        assert set(ids) == set(REQUIRED_DOCS)

        # Admin detail also reflects activation + signatures
        r = admin_session.get(f"{BASE_URL}/api/admin/applications/{app_id}")
        assert r.status_code == 200
        adata = r.json()
        assert adata["application"]["status"] == "active"
        assert adata["signature_status"]["complete"] is True
        assert adata["signature_status"]["signed_count"] == 7

        # Active app: still cannot edit
        r = s.put(f"{BASE_URL}/api/me/application", json={"data": _full_app_data()})
        assert r.status_code == 400
