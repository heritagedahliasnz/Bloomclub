"""Phase E2 (Etchery) - Plant Tags + Tag Orders backend regression suite.

Covers:
- Auth gating on /admin/etchery/* (401/403 for unauthenticated)
- Tag Products: auto-seed (>=2), CRUD, delete blocked when referenced
- Tag Orders: line totals & order rollups, sequential order_number from 101,
  initial timeline, status transition appends timeline, PATCH, GET single+list,
  DELETE
- Dashboard rollup: orders_this_month, in_production, completed, financials
  (revenue/cost/profit only from completed orders)

Created data is cleaned up at the end of the test class.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _helpers import club_admin_credentials, load_backend_url  # noqa: E402

BASE_URL = load_backend_url()
ADMIN_EMAIL, ADMIN_PWD = club_admin_credentials()


# ---------------------- fixtures ----------------------
@pytest.fixture(scope="module")
def admin_session() -> requests.Session:
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PWD})
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return s


@pytest.fixture(scope="module")
def created_state() -> dict:
    """Mutable shared bag to track ids for cleanup across the module."""
    return {"product_ids": [], "order_ids": []}


@pytest.fixture(scope="module", autouse=True)
def cleanup_test_data(admin_session, created_state):
    yield
    # Teardown - delete any products and orders we created.
    for oid in created_state.get("order_ids", []):
        try:
            admin_session.delete(f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}")
        except Exception:
            pass
    for pid in created_state.get("product_ids", []):
        try:
            admin_session.delete(f"{BASE_URL}/api/admin/etchery/tag-products/{pid}")
        except Exception:
            pass


# ---------------------- auth gating ----------------------
class TestAuthGating:
    def test_dashboard_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/admin/etchery/dashboard")
        assert r.status_code in (401, 403)

    def test_list_products_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/admin/etchery/tag-products")
        assert r.status_code in (401, 403)

    def test_list_orders_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/admin/etchery/tag-orders")
        assert r.status_code in (401, 403)

    def test_create_product_requires_auth(self):
        r = requests.post(f"{BASE_URL}/api/admin/etchery/tag-products",
                          json={"name": "TEST_unauth", "retail_price": 1, "production_cost": 0.5})
        assert r.status_code in (401, 403)


# ---------------------- tag products ----------------------
class TestTagProducts:
    def test_auto_seed_on_first_get(self, admin_session):
        r = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-products")
        assert r.status_code == 200
        products = r.json().get("products") or []
        assert len(products) >= 2, f"Expected at least 2 seeded products, got {len(products)}"
        names = [p.get("name") for p in products]
        # The two seeded names from etchery.py
        assert any("Standard Custom Plant Tag" in n for n in names), names
        assert any("Premium Custom Plant Tag" in n for n in names), names
        # Verify retail prices match the spec
        std = next(p for p in products if "Standard" in p.get("name", ""))
        prem = next(p for p in products if "Premium" in p.get("name", ""))
        assert std["retail_price"] == 4.5
        assert prem["retail_price"] == 9.5
        # Ensure _id is excluded
        for p in products:
            assert "_id" not in p

    def test_create_product(self, admin_session, created_state):
        payload = {
            "name": "TEST_Custom Tag",
            "style": "standard",
            "material": "Test material",
            "colour_options": ["Red", "Green"],
            "production_cost": 1.50,
            "retail_price": 5.00,
            "active": True,
            "description": "Test description",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-products", json=payload)
        assert r.status_code == 200, r.text
        prod = r.json()["product"]
        assert prod["name"] == "TEST_Custom Tag"
        assert prod["retail_price"] == 5.00
        assert prod["colour_options"] == ["Red", "Green"]
        assert "id" in prod
        created_state["product_ids"].append(prod["id"])

    def test_patch_product(self, admin_session, created_state):
        pid = created_state["product_ids"][0]
        r = admin_session.patch(
            f"{BASE_URL}/api/admin/etchery/tag-products/{pid}",
            json={"name": "TEST_Custom Tag Renamed", "retail_price": 6.50,
                  "active": False, "colour_options": ["Blue"]},
        )
        assert r.status_code == 200
        prod = r.json()["product"]
        assert prod["name"] == "TEST_Custom Tag Renamed"
        assert prod["retail_price"] == 6.50
        assert prod["active"] is False
        assert prod["colour_options"] == ["Blue"]

        # GET to verify persistence
        r2 = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-products")
        items = {p["id"]: p for p in r2.json()["products"]}
        assert items[pid]["name"] == "TEST_Custom Tag Renamed"
        assert items[pid]["retail_price"] == 6.50

    def test_delete_blocked_when_referenced(self, admin_session, created_state):
        """Delete should 400 if an order references the product."""
        pid = created_state["product_ids"][0]
        # Create an order referencing this product
        order_payload = {
            "customer_name": "TEST_BlockDelete Customer",
            "lines": [{"plant_name": "TEST_Plant", "tag_product_id": pid,
                       "style": "standard", "quantity": 1, "unit_price": 5.0,
                       "production_cost": 1.5}],
        }
        o = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json=order_payload)
        assert o.status_code == 200, o.text
        oid = o.json()["order"]["id"]
        created_state["order_ids"].append(oid)

        # Now try to delete the product - should 400
        d = admin_session.delete(f"{BASE_URL}/api/admin/etchery/tag-products/{pid}")
        assert d.status_code == 400, f"Expected 400 when product is referenced, got {d.status_code}: {d.text}"
        assert "reference" in d.text.lower() or "cannot delete" in d.text.lower()

    def test_delete_unused_product(self, admin_session, created_state):
        # Create a brand-new product (unreferenced) and delete it
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-products",
                               json={"name": "TEST_DeleteMe", "retail_price": 1.0, "production_cost": 0.2})
        assert r.status_code == 200
        pid = r.json()["product"]["id"]
        d = admin_session.delete(f"{BASE_URL}/api/admin/etchery/tag-products/{pid}")
        assert d.status_code == 200, d.text
        assert d.json().get("deleted") is True

    def test_delete_unknown_product_404(self, admin_session):
        r = admin_session.delete(f"{BASE_URL}/api/admin/etchery/tag-products/does-not-exist")
        assert r.status_code == 404


# ---------------------- tag orders ----------------------
class TestTagOrders:
    def test_create_order_with_two_lines_totals(self, admin_session, created_state):
        payload = {
            "customer_name": "TEST_Bloom Buyer",
            "grower_name": "TEST_Grower",
            "email": "test_buyer@example.com",
            "lines": [
                {"plant_name": "TEST_Dahlia A", "style": "standard", "colour": "Black",
                 "quantity": 10, "unit_price": 4.50, "production_cost": 1.20},
                {"plant_name": "TEST_Dahlia B", "style": "premium", "colour": "Brass on Black",
                 "quantity": 5, "unit_price": 9.50, "production_cost": 3.40},
            ],
            "notes": "TEST",
        }
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json=payload)
        assert r.status_code == 200, r.text
        order = r.json()["order"]
        created_state["order_ids"].append(order["id"])

        # Totals: 10*4.50 + 5*9.50 = 45 + 47.50 = 92.50
        # Cost: 10*1.20 + 5*3.40 = 12 + 17 = 29
        # Profit: 92.50 - 29 = 63.50
        # Quantity: 15
        t = order["totals"]
        assert t["quantity"] == 15
        assert t["revenue"] == 92.50, f"Got revenue={t['revenue']}"
        assert t["cost"] == 29.0, f"Got cost={t['cost']}"
        assert t["profit"] == 63.50, f"Got profit={t['profit']}"

        # Initial status & timeline
        assert order["status"] == "new"
        assert isinstance(order["timeline"], list)
        assert len(order["timeline"]) == 1
        tle = order["timeline"][0]
        assert tle["to"] == "new"
        assert tle["from"] is None
        assert "at" in tle and "by" in tle and "by_name" in tle

        # order_number sequential, >=101
        assert isinstance(order["order_number"], int)
        assert order["order_number"] >= 101

    def test_order_number_is_sequential(self, admin_session, created_state):
        # Capture current max number
        list_r = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-orders")
        existing = list_r.json().get("orders") or []
        current_max = max((o.get("order_number") or 0) for o in existing) if existing else 100

        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json={
            "customer_name": "TEST_Sequential",
            "lines": [{"plant_name": "TEST_x", "quantity": 1, "unit_price": 1.0, "production_cost": 0.5}],
        })
        assert r.status_code == 200
        order = r.json()["order"]
        created_state["order_ids"].append(order["id"])
        assert order["order_number"] == current_max + 1

    def test_status_transition_appends_timeline(self, admin_session, created_state):
        oid = created_state["order_ids"][0]
        before = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}").json()["order"]
        prev_count = len(before["timeline"])
        prev_status = before["status"]

        r = admin_session.post(
            f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}/status",
            json={"status": "confirmed", "note": "TEST_advance"},
        )
        assert r.status_code == 200, r.text
        order = r.json()["order"]
        assert order["status"] == "confirmed"
        assert len(order["timeline"]) == prev_count + 1
        last = order["timeline"][-1]
        assert last["from"] == prev_status
        assert last["to"] == "confirmed"
        assert last["note"] == "TEST_advance"
        assert "by" in last and "by_name" in last and "at" in last

    def test_patch_order_customer_and_lines(self, admin_session, created_state):
        oid = created_state["order_ids"][0]
        r = admin_session.patch(
            f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}",
            json={
                "customer_name": "TEST_Renamed Customer",
                "lines": [
                    {"plant_name": "TEST_OnlyLine", "style": "standard", "colour": "White",
                     "quantity": 2, "unit_price": 10.0, "production_cost": 2.0},
                ],
            },
        )
        assert r.status_code == 200, r.text
        order = r.json()["order"]
        assert order["customer_name"] == "TEST_Renamed Customer"
        assert len(order["lines"]) == 1
        t = order["totals"]
        # 2*10 = 20 revenue, 2*2 = 4 cost, profit 16
        assert t["revenue"] == 20.0
        assert t["cost"] == 4.0
        assert t["profit"] == 16.0
        assert t["quantity"] == 2

    def test_get_single_and_list(self, admin_session, created_state):
        oid = created_state["order_ids"][0]
        r = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}")
        assert r.status_code == 200
        order = r.json()["order"]
        assert order["id"] == oid
        assert "totals" in order
        assert "_id" not in order

        rl = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-orders")
        assert rl.status_code == 200
        data = rl.json()
        assert "orders" in data and "count" in data
        ids = [o["id"] for o in data["orders"]]
        assert oid in ids

    def test_get_orders_filter_by_status(self, admin_session, created_state):
        r = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-orders?status=confirmed")
        assert r.status_code == 200
        orders = r.json()["orders"]
        for o in orders:
            assert o["status"] == "confirmed"

    def test_delete_order(self, admin_session, created_state):
        # Make a fresh deletable order
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json={
            "customer_name": "TEST_ToDelete",
            "lines": [{"plant_name": "TEST_x", "quantity": 1, "unit_price": 1.0, "production_cost": 0.5}],
        })
        oid = r.json()["order"]["id"]
        d = admin_session.delete(f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}")
        assert d.status_code == 200
        # Verify gone
        g = admin_session.get(f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}")
        assert g.status_code == 404


# ---------------------- dashboard rollup ----------------------
class TestDashboardRollup:
    def test_dashboard_shape_and_completed_only_revenue(self, admin_session, created_state):
        # Create a fresh order, advance through to completed
        r = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json={
            "customer_name": "TEST_DashboardComplete",
            "lines": [{"plant_name": "TEST_done", "quantity": 4, "unit_price": 10.0, "production_cost": 2.5}],
        })
        assert r.status_code == 200
        oid = r.json()["order"]["id"]
        created_state["order_ids"].append(oid)

        # baseline dashboard BEFORE marking completed
        before = admin_session.get(f"{BASE_URL}/api/admin/etchery/dashboard").json()
        rev_before = before["tags"]["revenue_nzd"]
        comp_before = before["tags"]["completed"]
        month_before = before["tags"]["orders_this_month"]

        # Advance to completed (note: can directly jump statuses, status route allows any OrderStatus)
        s = admin_session.post(
            f"{BASE_URL}/api/admin/etchery/tag-orders/{oid}/status",
            json={"status": "completed", "note": "TEST_complete"},
        )
        assert s.status_code == 200

        after = admin_session.get(f"{BASE_URL}/api/admin/etchery/dashboard").json()
        # Completed count grew by 1
        assert after["tags"]["completed"] == comp_before + 1
        # Revenue grew by exactly 4 * 10 = 40, cost grew by 4 * 2.5 = 10, profit by 30
        assert round(after["tags"]["revenue_nzd"] - rev_before, 2) == 40.0
        assert round(
            after["tags"]["production_cost_nzd"] - before["tags"]["production_cost_nzd"], 2
        ) == 10.0
        assert round(
            after["tags"]["gross_profit_nzd"] - before["tags"]["gross_profit_nzd"], 2
        ) == 30.0

        # financials block mirrors tag totals
        fin = after["financials"]
        assert fin["revenue_nzd"] == after["tags"]["revenue_nzd"]
        assert fin["costs_nzd"] == after["tags"]["production_cost_nzd"]
        assert fin["profit_nzd"] == after["tags"]["gross_profit_nzd"]

        # orders_this_month was already incremented at create-time (before status change),
        # so after >= month_before. Sanity check it includes our order.
        assert after["tags"]["orders_this_month"] >= month_before
        assert after["tags"]["orders_this_month"] >= 1

    def test_in_production_counts_two_statuses(self, admin_session, created_state):
        # Create two orders, send one to sent_to_etchery and another to in_production
        r1 = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json={
            "customer_name": "TEST_InProd1",
            "lines": [{"plant_name": "TEST_p", "quantity": 1, "unit_price": 1, "production_cost": 0.5}],
        })
        r2 = admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders", json={
            "customer_name": "TEST_InProd2",
            "lines": [{"plant_name": "TEST_p", "quantity": 1, "unit_price": 1, "production_cost": 0.5}],
        })
        o1, o2 = r1.json()["order"]["id"], r2.json()["order"]["id"]
        created_state["order_ids"].extend([o1, o2])

        before = admin_session.get(f"{BASE_URL}/api/admin/etchery/dashboard").json()
        in_prod_before = before["tags"]["in_production"]

        admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders/{o1}/status",
                           json={"status": "sent_to_etchery"})
        admin_session.post(f"{BASE_URL}/api/admin/etchery/tag-orders/{o2}/status",
                           json={"status": "in_production"})

        after = admin_session.get(f"{BASE_URL}/api/admin/etchery/dashboard").json()
        assert after["tags"]["in_production"] == in_prod_before + 2
