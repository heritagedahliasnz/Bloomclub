"""Admin EDIT capability audit (iteration_13).
Covers: grower profile (GET-init -> PATCH -> publish/unpublish), application
decision, territory PATCH, subscription plan PATCH, media PATCH, etchery note
CRUD, waitlist status. Reverts mutations at the end where possible.
"""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://component-ship.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "heritagebloomclub@gmail.com"
ADMIN_PWD = "BloomAdmin2026!"


@pytest.fixture(scope="session")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PWD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


def _pick_grower_id(admin_session):
    """Return an application_id. Grower profile endpoints key on application id."""
    r = admin_session.get(f"{BASE_URL}/api/admin/applications")
    if r.status_code != 200:
        return None
    apps = r.json().get("applications", [])
    # Prefer approved/active app
    for a in apps:
        app = a.get("application", a)
        if app.get("status") in ("approved", "active"):
            return app["id"]
    for a in apps:
        app = a.get("application", a)
        if app.get("id"):
            return app["id"]
    return None


# ---------- GROWER PROFILE ----------
class TestGrowerProfile:
    def test_grower_profile_init_patch_publish_unpublish(self, admin_session):
        gid = _pick_grower_id(admin_session)
        if not gid:
            pytest.skip("No growers")

        # GET initialises the profile
        r0 = admin_session.get(f"{BASE_URL}/api/admin/growers/{gid}/profile")
        assert r0.status_code == 200, f"profile GET-init failed: {r0.text}"
        body0 = r0.json()
        original = body0.get("profile", body0) if isinstance(body0, dict) else {}
        # Snapshot fields we will mutate
        snap = {k: original.get(k, "") for k in ("farm_name", "tagline", "region", "is_published")}

        new_vals = {
            "farm_name": f"TEST_{uuid.uuid4().hex[:6]}",
            "tagline": "TEST_tagline_edit",
            "region": snap.get("region") or "Wellington",
        }
        r1 = admin_session.patch(f"{BASE_URL}/api/admin/growers/{gid}/profile", json=new_vals)
        assert r1.status_code == 200, f"PATCH grower failed: {r1.status_code} {r1.text}"

        # Refetch and assert persistence
        r2 = admin_session.get(f"{BASE_URL}/api/admin/growers/{gid}/profile")
        assert r2.status_code == 200
        body2 = r2.json()
        prof = body2.get("profile", body2) if isinstance(body2, dict) else body2
        assert prof.get("farm_name") == new_vals["farm_name"], f"farm_name not persisted: {prof}"
        assert prof.get("tagline") == new_vals["tagline"]

        # Publish -> public list contains it
        pub = admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/publish")
        assert pub.status_code in (200, 201), f"publish failed: {pub.status_code} {pub.text}"
        listed = admin_session.get(f"{BASE_URL}/api/public/growers/published")
        assert listed.status_code == 200
        body = listed.json()
        growers = body.get("growers", body) if isinstance(body, dict) else body
        ids = []
        for x in growers:
            # try multiple id fields
            ids.append(x.get("id") or x.get("grower_id") or x.get("user_id"))
        assert gid in ids or new_vals["farm_name"] in [x.get("farm_name") for x in growers], (
            f"Published grower not found in /public/growers/published. ids={ids}"
        )

        # Unpublish -> not in list
        unpub = admin_session.post(f"{BASE_URL}/api/admin/growers/{gid}/unpublish")
        assert unpub.status_code in (200, 201)
        listed2 = admin_session.get(f"{BASE_URL}/api/public/growers/published")
        body2 = listed2.json()
        growers2 = body2.get("growers", body2) if isinstance(body2, dict) else body2
        ids2 = [x.get("id") or x.get("grower_id") or x.get("user_id") for x in growers2]
        assert gid not in ids2

        # Revert content fields
        admin_session.patch(f"{BASE_URL}/api/admin/growers/{gid}/profile", json={
            "farm_name": snap["farm_name"] or "",
            "tagline": snap["tagline"] or "",
            "region": snap["region"] or "",
        })


# ---------- TERRITORY ----------
class TestTerritory:
    def test_patch_territory(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/territories")
        assert r.status_code == 200
        items = r.json().get("territories", [])
        if not items:
            pytest.skip("No territories")
        t = items[0]
        tid = t["id"]
        original = {k: t.get(k) for k in ("name", "status", "capacity_subscribers", "color", "sticker_key", "delivery_days")}
        new = {
            "name": original["name"],
            "status": original["status"],
            "capacity_subscribers": (original.get("capacity_subscribers") or 0) + 1,
            "color": "#a04545",
            "sticker_key": "bloom",
            "delivery_days": ["Mon", "Wed"],
        }
        r = admin_session.patch(f"{BASE_URL}/api/admin/territories/{tid}", json=new)
        assert r.status_code == 200, r.text
        r2 = admin_session.get(f"{BASE_URL}/api/admin/territories")
        card = next((x for x in r2.json().get("territories", []) if x["id"] == tid), None)
        assert card is not None
        assert card["capacity_subscribers"] == new["capacity_subscribers"]
        assert card["color"] == new["color"]
        assert card["sticker_key"] == new["sticker_key"]
        # Revert
        admin_session.patch(f"{BASE_URL}/api/admin/territories/{tid}", json=original)


# ---------- SUBSCRIPTION PLAN ----------
class TestSubscriptionPlan:
    def test_patch_subscription_plan(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/subscription-plans")
        assert r.status_code == 200, r.text
        plans = r.json().get("plans", [])
        if not plans:
            pytest.skip("No plans")
        p = plans[0]
        pid = p["id"]
        original = {"name": p.get("name"), "price_nzd": p.get("price_nzd")}
        new_price = float(original["price_nzd"] or 0) + 1.0
        r = admin_session.patch(f"{BASE_URL}/api/admin/subscription-plans/{pid}",
                                json={"name": original["name"], "price_nzd": new_price})
        assert r.status_code == 200, r.text
        r2 = admin_session.get(f"{BASE_URL}/api/admin/subscription-plans")
        card = next((x for x in r2.json().get("plans", []) if x["id"] == pid), None)
        assert card and float(card["price_nzd"]) == new_price
        # Revert
        admin_session.patch(f"{BASE_URL}/api/admin/subscription-plans/{pid}", json=original)


# ---------- MEDIA ----------
class TestMedia:
    def test_patch_media(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/media")
        assert r.status_code == 200, r.text
        items = r.json().get("assets", [])
        if not items:
            pytest.skip("No media")
        m = items[0]
        mid = m["id"]
        original = {"name": m.get("name", ""), "tags": m.get("tags", []), "description": m.get("description", "")}
        new = {"name": "TEST_media_title", "tags": ["test"], "description": "TEST_desc"}
        r = admin_session.patch(f"{BASE_URL}/api/admin/media/{mid}", json=new)
        if r.status_code == 404:
            # Try alternate field "title"
            r = admin_session.patch(f"{BASE_URL}/api/admin/media/{mid}", json={"title": "TEST_media_title", "tags": ["test"]})
        assert r.status_code == 200, f"media PATCH failed: {r.status_code} {r.text}"
        r2 = admin_session.get(f"{BASE_URL}/api/admin/media")
        card = next((x for x in r2.json().get("assets", []) if x["id"] == mid), None)
        assert card is not None
        # Either "name" or "title" field accepted
        title_now = card.get("name") or card.get("title")
        assert title_now == "TEST_media_title", f"Expected updated title, got: {title_now}"
        # Revert
        admin_session.patch(f"{BASE_URL}/api/admin/media/{mid}", json=original)


# ---------- ETCHERY NOTE ----------
class TestEtcheryNote:
    def test_create_edit_delete_note(self, admin_session):
        payload = {"title": "TEST_note", "body": "TEST_body", "category": "general"}
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/notes", json=payload)
        assert r.status_code in (200, 201), r.text
        # Response shape: {"note": {...}} or flat
        body = r.json()
        note = body.get("note") if isinstance(body, dict) and "note" in body else body
        nid = note["id"]
        try:
            upd = {"title": "TEST_note_v2", "body": "TEST_body_v2", "category": "production"}
            r2 = admin_session.patch(f"{BASE_URL}/api/admin/etchery/notes/{nid}", json=upd)
            assert r2.status_code == 200, r2.text
            r3 = admin_session.get(f"{BASE_URL}/api/admin/etchery/notes")
            notes = r3.json().get("notes", [])
            card = next((x for x in notes if x["id"] == nid), None)
            assert card and card["title"] == "TEST_note_v2" and card["category"] == "production"
        finally:
            admin_session.delete(f"{BASE_URL}/api/admin/etchery/notes/{nid}")


# ---------- APPLICATION DECISION ----------
class TestApplicationDecision:
    def test_application_decision_endpoint(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/applications")
        assert r.status_code == 200, r.text
        items = r.json().get("applications", [])
        # Status fields are nested under "application"
        candidates = []
        for a in items:
            app = a.get("application", a)
            if app.get("status") in ("submitted", "under_review", "draft"):
                candidates.append(app)
        if not candidates:
            pytest.skip("No mutable applications")
        target = candidates[0]
        aid = target["id"]
        # Endpoint expects {"status": "approved"} (verified via 422 probe)
        r2 = admin_session.post(f"{BASE_URL}/api/admin/applications/{aid}/decision",
                                json={"status": "approved", "review_notes": "TEST approve"})
        assert r2.status_code in (200, 201), f"decision failed: {r2.status_code} {r2.text}"
        # Verify status flipped
        r3 = admin_session.get(f"{BASE_URL}/api/admin/applications")
        items3 = r3.json().get("applications", [])
        new_target = next(
            (a.get("application", a) for a in items3 if a.get("application", a).get("id") == aid),
            None,
        )
        assert new_target and new_target.get("status") in ("approved", "active"), (
            f"Status did not flip; got {new_target}"
        )


# ---------- WAITLIST STATUS ----------
class TestWaitlistStatus:
    def test_waitlist_status(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/waitlist")
        assert r.status_code == 200, r.text
        items = r.json().get("entries", [])
        if not items:
            pytest.skip("No waitlist entries")
        w = items[0]
        wid = w["id"]
        original_status = w.get("status", "new")
        # Valid statuses: 'new', 'invited', 'subscribed', 'declined'
        new_status = "new" if original_status != "new" else "invited"
        r2 = admin_session.post(f"{BASE_URL}/api/admin/waitlist/{wid}/status",
                                json={"status": new_status})
        assert r2.status_code in (200, 201), r2.text
        r3 = admin_session.get(f"{BASE_URL}/api/admin/waitlist")
        card = next((x for x in r3.json().get("entries", []) if x["id"] == wid), None)
        assert card and card["status"] == new_status
        # Revert
        admin_session.post(f"{BASE_URL}/api/admin/waitlist/{wid}/status", json={"status": original_status})
