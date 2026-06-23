"""Phase E / M2 — Territory management tests."""
import pytest
import requests
from _helpers import club_admin_credentials, load_backend_url

BASE_URL = load_backend_url()
ADMIN_EMAIL, ADMIN_PASSWORD = club_admin_credentials()


@pytest.fixture(scope="module")
def admin_session():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return s


@pytest.fixture(scope="module")
def seeded(admin_session):
    """Trigger the idempotent seed by listing."""
    r = admin_session.get(f"{BASE_URL}/api/admin/territories")
    assert r.status_code == 200, r.text
    return r.json()


class TestTerritoryList:
    def test_seeds_16_defaults_on_first_call(self, seeded):
        assert len(seeded["territories"]) >= 16
        # All 16 NZ regions should be present
        names = {t["name"] for t in seeded["territories"]}
        for r in ["Auckland", "Wellington", "Canterbury", "Otago", "Southland", "Hawke's Bay"]:
            assert r in names

    def test_totals_present(self, seeded):
        t = seeded["totals"]
        for k in ("territories", "active", "waitlist", "closed", "subscribers", "revenue_nzd"):
            assert k in t

    def test_seed_is_idempotent(self, admin_session, seeded):
        first = len(seeded["territories"])
        r = admin_session.get(f"{BASE_URL}/api/admin/territories")
        assert r.status_code == 200
        # No new records created on a second call
        assert len(r.json()["territories"]) == first


class TestTerritoryCRUD:
    @pytest.fixture
    def created_id(self, admin_session):
        payload = {
            "name": "Pytest Sample Territory",
            "region": "Otago",
            "status": "active",
            "sticker_key": "ribbon",
            "capacity_subscribers": 25,
            "delivery_days": ["mon", "wed"],
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/territories", json=payload)
        assert r.status_code == 200, r.text
        tid = r.json()["territory"]["id"]
        yield tid
        # Cleanup
        admin_session.delete(f"{BASE_URL}/api/admin/territories/{tid}")

    def test_create_persists_all_fields(self, admin_session, created_id):
        r = admin_session.get(f"{BASE_URL}/api/admin/territories/{created_id}")
        t = r.json()["territory"]
        assert t["name"] == "Pytest Sample Territory"
        assert t["region"] == "Otago"
        assert t["sticker_key"] == "ribbon"
        assert t["capacity_subscribers"] == 25
        assert "mon" in t["delivery_days"]
        assert t["current_subscribers"] == 0
        assert t["available_spaces"] == 25
        assert t["capacity_used_pct"] == 0.0

    def test_create_duplicate_name_in_same_region_rejected(self, admin_session, created_id):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/territories",
            json={"name": "Pytest Sample Territory", "region": "Otago"},
        )
        assert r.status_code == 400

    def test_create_invalid_region_rejected(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/territories",
            json={"name": "Atlantis", "region": "Atlantis"},
        )
        assert r.status_code == 400

    def test_patch_updates_fields(self, admin_session, created_id):
        r = admin_session.patch(
            f"{BASE_URL}/api/admin/territories/{created_id}",
            json={"status": "waitlist", "capacity_subscribers": 50, "notes": "Hot area"},
        )
        assert r.status_code == 200
        t = r.json()["territory"]
        assert t["status"] == "waitlist"
        assert t["capacity_subscribers"] == 50
        assert t["notes"] == "Hot area"

    def test_archive_unarchive_cycle(self, admin_session, created_id):
        a = admin_session.post(f"{BASE_URL}/api/admin/territories/{created_id}/archive")
        assert a.status_code == 200
        # Default list excludes archived
        lst = admin_session.get(f"{BASE_URL}/api/admin/territories").json()["territories"]
        assert created_id not in [t["id"] for t in lst]
        # include_archived shows it
        lst2 = admin_session.get(f"{BASE_URL}/api/admin/territories?include_archived=true").json()["territories"]
        assert created_id in [t["id"] for t in lst2]
        u = admin_session.post(f"{BASE_URL}/api/admin/territories/{created_id}/unarchive")
        assert u.status_code == 200
        assert created_id in [t["id"] for t in admin_session.get(f"{BASE_URL}/api/admin/territories").json()["territories"]]

    def test_delete_removes_record(self, admin_session):
        r = admin_session.post(
            f"{BASE_URL}/api/admin/territories",
            json={"name": "Temporary", "region": "Tasman"},
        )
        tid = r.json()["territory"]["id"]
        d = admin_session.delete(f"{BASE_URL}/api/admin/territories/{tid}")
        assert d.status_code == 200
        g = admin_session.get(f"{BASE_URL}/api/admin/territories/{tid}")
        assert g.status_code == 404


class TestTerritoryFilters:
    def test_filter_by_region(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/territories?region=Wellington")
        assert r.status_code == 200
        for t in r.json()["territories"]:
            assert t["region"] == "Wellington"

    def test_filter_by_status(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/territories?status=active")
        assert r.status_code == 200
        for t in r.json()["territories"]:
            assert t["status"] == "active"


class TestTerritoryMerge:
    def test_merge_archives_sources_into_new_target(self, admin_session):
        # Create 2 sources to merge
        a = admin_session.post(f"{BASE_URL}/api/admin/territories", json={"name": "MergeA", "region": "Canterbury", "capacity_subscribers": 10}).json()["territory"]
        b = admin_session.post(f"{BASE_URL}/api/admin/territories", json={"name": "MergeB", "region": "Canterbury", "capacity_subscribers": 15}).json()["territory"]
        r = admin_session.post(
            f"{BASE_URL}/api/admin/territories/merge",
            json={"source_ids": [a["id"], b["id"]], "target_name": "Merged Canterbury", "target_region": "Canterbury"},
        )
        assert r.status_code == 200, r.text
        target = r.json()["territory"]
        assert target["name"] == "Merged Canterbury"
        # Capacity should be summed
        assert target["capacity_subscribers"] == 25
        # Sources should be archived
        for sid in [a["id"], b["id"]]:
            g = admin_session.get(f"{BASE_URL}/api/admin/territories/{sid}").json()["territory"]
            assert g["archived"] is True
            assert g["merged_into"] == target["id"]
        # Cleanup
        admin_session.post(f"{BASE_URL}/api/admin/territories/{target['id']}/archive")


class TestGrowerAssignment:
    def test_assign_primary_grower(self, admin_session):
        # Find an existing grower
        gs = admin_session.get(f"{BASE_URL}/api/admin/growers").json()["growers"]
        if not gs:
            pytest.skip("No growers in DB to assign")
        gid = gs[0]["user"]["id"]
        t = admin_session.post(
            f"{BASE_URL}/api/admin/territories",
            json={"name": "AssignTest", "region": "Southland"},
        ).json()["territory"]
        r = admin_session.post(
            f"{BASE_URL}/api/admin/territories/{t['id']}/assign-grower",
            json={"user_id": gid, "role": "primary"},
        )
        assert r.status_code == 200
        assert r.json()["territory"]["primary_grower_id"] == gid
        # Cleanup
        admin_session.delete(f"{BASE_URL}/api/admin/territories/{t['id']}")

    def test_assign_unknown_grower_rejected(self, admin_session):
        t = admin_session.post(
            f"{BASE_URL}/api/admin/territories",
            json={"name": "AssignFail", "region": "West Coast"},
        ).json()["territory"]
        r = admin_session.post(
            f"{BASE_URL}/api/admin/territories/{t['id']}/assign-grower",
            json={"user_id": "no-such-user", "role": "primary"},
        )
        assert r.status_code == 404
        admin_session.delete(f"{BASE_URL}/api/admin/territories/{t['id']}")


class TestPublicEndpoint:
    def test_public_map_excludes_admin_fields(self):
        r = requests.get(f"{BASE_URL}/api/public/territory-map")
        assert r.status_code == 200
        rows = r.json()["territories"]
        if rows:
            sample = rows[0]
            # No notes / payment data exposed publicly
            assert "notes" not in sample
            assert "primary_grower_id" not in sample
            # Only public fields
            for k in ("id", "name", "region", "status", "color", "sticker_key"):
                assert k in sample


class TestAuthGating:
    def test_list_requires_admin(self):
        r = requests.get(f"{BASE_URL}/api/admin/territories")
        assert r.status_code in (401, 403)

    def test_create_requires_admin(self):
        r = requests.post(f"{BASE_URL}/api/admin/territories", json={"name": "X", "region": "Otago"})
        assert r.status_code in (401, 403)
