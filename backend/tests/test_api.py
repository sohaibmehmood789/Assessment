from datetime import date, timedelta

from .conftest import login


# ----------------------------------------------------------------- price compare
def test_compare_sample_data_and_lowest(client):
    r = client.get("/api/compare/search", params={"q": "tata salt"})
    assert r.status_code == 200
    item = r.json()["items"][0]
    prices = {p["platform"]["slug"]: p for p in item["prices"]}
    assert prices["blinkit"]["price"] == 28 and prices["zepto"]["price"] == 26
    assert item["lowest_platform"] == "Zepto" and prices["zepto"]["is_lowest"]
    assert item["last_updated"] is not None


def test_compare_sort_and_filter(client):
    items = client.get("/api/compare/search", params={"sort": "price_asc"}).json()["items"]
    lows = [i["lowest_price"] for i in items]
    assert lows == sorted(lows)
    only = client.get("/api/compare/search", params={"platforms": "blinkit,zepto", "in_stock_only": True}).json()
    for i in only["items"]:
        assert all(p["platform"]["slug"] in {"blinkit", "zepto"} and p["in_stock"] for p in i["prices"])


def test_out_of_stock_never_lowest(client):
    item = client.get("/api/compare/search", params={"q": "butter"}).json()["items"][0]
    zepto = next(p for p in item["prices"] if p["platform"]["slug"] == "zepto")
    assert zepto["price"] == 57 and not zepto["in_stock"] and not zepto["is_lowest"]
    assert item["lowest_platform"] == "Blinkit"


def test_cart_compare(client):
    items = client.get("/api/compare/search", params={"q": "milk"}).json()["items"]
    body = {"items": [{"catalog_product_id": i["id"], "quantity": 2} for i in items]}
    r = client.post("/api/compare/cart", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["best_split_total"] <= min(p["total"] for p in data["platforms"] if p["complete"])


# ----------------------------------------------------------------- auth & roles
def test_validation_errors_are_readable(client):
    r = client.post("/api/auth/register", json={"email": "bad", "password": "x", "full_name": "A"})
    assert r.status_code == 422
    fields = {e["field"] for e in r.json()["errors"]}
    assert {"email", "password", "full_name"} <= fields


def test_role_based_access(client, customer_h):
    assert client.get("/api/admin/vendors").status_code == 401
    assert client.get("/api/admin/vendors", headers=customer_h).status_code == 403
    assert client.get("/api/vendor/products", headers=customer_h).status_code == 403


def test_vendor_registration_requires_approval(client, admin_h):
    r = client.post(
        "/api/auth/register",
        json={"email": "v3@test.com", "password": "Password123!", "full_name": "Test Vendor", "role": "vendor", "store_name": "Test Store"},
    )
    assert r.status_code == 201
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/vendor/me", headers=h).json()["status"] == "pending"
    assert client.get("/api/vendor/products", headers=h).status_code == 403

    vid = r.json()["user"]["vendor"]["id"]
    assert client.post(f"/api/admin/vendors/{vid}/approve", headers=admin_h).json()["status"] == "approved"
    assert client.get("/api/vendor/products", headers=h).status_code == 200


# ----------------------------------------------------------------- marketplace flow
def test_vendor_crud(client, vendor1_h):
    cats = client.get("/api/categories").json()
    body = {"name": "Test Paneer", "price": 90, "mrp": 100, "stock": 10, "unit": "200 g", "category_id": cats[0]["id"]}
    p = client.post("/api/vendor/products", json=body, headers=vendor1_h).json()
    assert p["stock"] == 10 and p["discount_pct"] == 10.0

    bad = client.post("/api/vendor/products", json={**body, "mrp": 50}, headers=vendor1_h)
    assert bad.status_code == 422  # mrp < price

    upd = client.patch(f"/api/vendor/products/{p['id']}", json={"price": 85, "stock": 7}, headers=vendor1_h).json()
    assert upd["price"] == 85 and upd["stock"] == 7
    assert client.get("/api/products", params={"q": "Test Paneer"}).json()["total"] == 1
    assert client.delete(f"/api/vendor/products/{p['id']}", headers=vendor1_h).status_code == 204
    assert client.get("/api/products", params={"q": "Test Paneer"}).json()["total"] == 0


def test_vendor_cannot_touch_other_vendors_products(client, vendor1_h, vendor2_h):
    other = client.get("/api/vendor/products", headers=vendor2_h).json()[0]
    assert client.patch(f"/api/vendor/products/{other['id']}", json={"price": 1}, headers=vendor1_h).status_code == 404


def test_checkout_splits_by_vendor_with_commission(client, customer_h, vendor1_h, vendor2_h, admin_h):
    milk = client.get("/api/products", params={"q": "Taaza"}).json()["items"][0]
    maggi = client.get("/api/products", params={"q": "Maggi"}).json()["items"][0]
    before = milk["stock"]
    order = client.post(
        "/api/orders/checkout",
        headers=customer_h,
        json={
            "items": [{"product_id": milk["id"], "quantity": 2}, {"product_id": maggi["id"], "quantity": 5}],
            "shipping_name": "Test User",
            "shipping_phone": "9000000000",
            "shipping_address": "221B Baker Street, Bengaluru",
            "payment_method": "card",
        },
    )
    assert order.status_code == 201, order.text
    o = order.json()
    assert len(o["vendor_orders"]) == 2  # split across FreshMart + Daily Needs
    assert o["total"] == 2 * 33 + 5 * 14
    by_vendor = {vo["vendor"]["store_name"]: vo for vo in o["vendor_orders"]}
    fm = by_vendor["FreshMart Grocers"]
    assert fm["commission_amount"] == round(66 * 0.10, 2) and fm["vendor_payout"] == round(66 * 0.90, 2)
    dn = by_vendor["Daily Needs Mart"]
    assert dn["commission_amount"] == round(70 * 0.12, 2)
    assert o["payments"][0]["status"] == "captured"
    assert client.get(f"/api/products/{milk['id']}").json()["stock"] == before - 2

    # Vendor workflow: confirmed -> packed -> shipped -> delivered ; illegal jump rejected
    vo_id = fm["id"]
    bad = client.patch(f"/api/vendor/orders/{vo_id}/status", json={"status": "delivered"}, headers=vendor1_h)
    assert bad.status_code == 422
    for st in ("packed", "shipped", "delivered"):
        r = client.patch(f"/api/vendor/orders/{vo_id}/status", json={"status": st}, headers=vendor1_h)
        assert r.status_code == 200, r.text
    # Other vendor can't update FreshMart's sub-order
    assert client.patch(f"/api/vendor/orders/{vo_id}/status", json={"status": "cancelled"}, headers=vendor2_h).status_code == 404

    mine = client.get(f"/api/orders/{o['id']}", headers=customer_h).json()
    assert mine["status"] == "processing"  # one delivered, one still confirmed

    # Cancel the remaining part -> stock restored, commission reversed, partial refund
    c = client.post(f"/api/orders/{o['id']}/cancel", headers=customer_h).json()
    assert c["status"] == "delivered"  # delivered + cancelled
    assert c["payments"][0]["status"] == "partially_refunded"
    assert c["payments"][0]["refunded_amount"] == 70

    # Settlement includes delivered FreshMart orders only
    today = date.today()
    s = client.post(
        "/api/admin/settlements/run",
        headers=admin_h,
        json={"period_start": str(today - timedelta(days=1)), "period_end": str(today + timedelta(days=1))},
    ).json()
    fm_settle = next(x for x in s if x["vendor_name"] == "FreshMart Grocers")
    assert fm_settle["net_payout"] == round(fm_settle["gross_amount"] - fm_settle["commission_amount"], 2)
    # Re-running settles nothing twice
    again = client.post(
        "/api/admin/settlements/run",
        headers=admin_h,
        json={"period_start": str(today - timedelta(days=1)), "period_end": str(today + timedelta(days=1))},
    ).json()
    assert again == []


def test_oversell_rejected(client, customer_h):
    soap = client.get("/api/products", params={"q": "Onion"}).json()["items"][0]
    r = client.post(
        "/api/orders/checkout",
        headers=customer_h,
        json={
            "items": [{"product_id": soap["id"], "quantity": soap["stock"] + 1}],
            "shipping_name": "Test User",
            "shipping_phone": "9000000000",
            "shipping_address": "221B Baker Street, Bengaluru",
        },
    )
    assert r.status_code == 409
    assert "Only" in r.json()["detail"]["errors"][0]


def test_suspended_vendor_products_hidden(client, admin_h):
    vendors = client.get("/api/admin/vendors", headers=admin_h).json()
    dn = next(v for v in vendors if v["store_name"] == "Daily Needs Mart")
    before = client.get("/api/products", params={"vendor": dn["slug"]}).json()["total"]
    assert before > 0
    client.post(f"/api/admin/vendors/{dn['id']}/suspend", headers=admin_h)
    assert client.get("/api/products", params={"vendor": dn["slug"]}).json()["total"] == 0
    client.post(f"/api/admin/vendors/{dn['id']}/approve", headers=admin_h)
    assert login(client, "dailyneeds@demo.com")
