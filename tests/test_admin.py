"""Admin authorization, product creation, inventory update, coupon, and order status tests."""

from sqlalchemy import select

from app.config import get_settings
from app.models import Category, Order, Product
from tests.conftest import extract_csrf


def test_admin_access_protection(client):
    # Unauthenticated redirects to login
    guest = client.get("/admin", follow_redirects=False)
    assert guest.status_code == 303
    assert "/login" in guest.headers["location"]

    # Regular customer receives 403 Forbidden
    login = client.get("/login")
    client.post(
        "/login",
        data={
            "csrf_token": extract_csrf(login.text),
            "email": "demo@cartpulse.in",
            "password": "DemoUser!2026",
        },
        follow_redirects=False,
    )
    forbidden = client.get("/admin")
    assert forbidden.status_code == 403


def test_admin_journey_product_inventory_order_status(client, test_db):
    settings = get_settings()
    login = client.get("/login")
    r = client.post(
        "/login",
        data={
            "csrf_token": extract_csrf(login.text),
            "email": settings.ADMIN_EMAIL,
            "password": settings.ADMIN_PASSWORD,
        },
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/admin"

    dash = client.get("/admin")
    assert dash.status_code == 200
    assert "Overview Dashboard" in dash.text
    assert "adminSalesChart" in dash.text

    with test_db() as db:
        elec = db.scalar(select(Category).where(Category.slug == "electronics"))
        order = db.scalar(select(Order).where(Order.order_number == "CP-SEED-1006"))  # Placed
        elec_id, order_id = elec.id, order.id

    # Create a new product
    new_form = client.get("/admin/products/new")
    created = client.post(
        "/admin/products/new",
        data={
            "csrf_token": extract_csrf(new_form.text),
            "name": "PulseDock USB-C 7-in-1 Hub",
            "sku": "CP-EL-999",
            "brand": "VoltCore",
            "category_id": str(elec_id),
            "price_rupees": "2499.00",
            "compare_at_rupees": "3499.00",
            "stock_quantity": "15",
            "short_description": "4K HDMI, 100W PD, SD card reader.",
            "description": "Compact aluminum hub for modern laptops.",
            "specs_text": "Ports: 7\nMaterial: Aluminum",
            "image_url": "/static/images/cat-electronics.jpg",
            "is_active": "1",
            "is_new_arrival": "1",
        },
        follow_redirects=True,
    )
    assert created.status_code == 200
    assert "PulseDock USB-C 7-in-1 Hub" in created.text

    with test_db() as db:
        prod = db.scalar(select(Product).where(Product.sku == "CP-EL-999"))
        assert prod is not None
        assert prod.price_paise == 249900
        assert prod.stock_quantity == 15
        prod_id = prod.id

    # Update inventory stock
    inv = client.get("/admin/inventory")
    inv_upd = client.post(
        f"/admin/inventory/{prod_id}/update",
        data={"csrf_token": extract_csrf(inv.text), "stock_quantity": "42"},
        follow_redirects=True,
    )
    assert "42 units" in inv_upd.text

    # Verify invalid status jump Placed -> Delivered is blocked
    od = client.get(f"/admin/orders/{order_id}")
    bad_jump = client.post(
        f"/admin/orders/{order_id}/status",
        data={"csrf_token": extract_csrf(od.text), "new_status": "Delivered"},
        follow_redirects=True,
    )
    assert "cannot change order status" in bad_jump.text.lower()

    # Valid status transition Placed -> Confirmed
    ok_jump = client.post(
        f"/admin/orders/{order_id}/status",
        data={"csrf_token": extract_csrf(bad_jump.text), "new_status": "Confirmed"},
        follow_redirects=True,
    )
    assert "Confirmed" in ok_jump.text

    # Create a coupon
    cp_page = client.get("/admin/coupons")
    cp_res = client.post(
        "/admin/coupons",
        data={
            "csrf_token": extract_csrf(cp_page.text),
            "code": "CAMPUS150",
            "description": "₹150 off student picks",
            "discount_type": "flat",
            "discount_value": "150",
            "min_order_rupees": "999",
        },
        follow_redirects=True,
    )
    assert "CAMPUS150" in cp_res.text
