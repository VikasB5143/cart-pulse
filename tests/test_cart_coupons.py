"""Shopping cart totals, stock caps, guest-cart merge, and coupon validation tests."""

from sqlalchemy import select

from app.models import Product
from tests.conftest import extract_csrf


def test_guest_cart_merge_stock_limits_and_coupons(client, test_db):
    with test_db() as db:
        headphones = db.scalar(select(Product).where(Product.sku == "CP-EL-001"))  # ₹6,499
        low_stock = db.scalar(select(Product).where(Product.sku == "CP-HK-005"))  # stock=4, ₹1,399
        hp_id, ls_id, ls_stock = headphones.id, low_stock.id, low_stock.stock_quantity

    home = client.get("/")
    csrf = extract_csrf(home.text)

    # Guest adds low-stock item exceeding stock — capped on server!
    add_res = client.post(
        "/cart/add",
        data={
            "csrf_token": csrf,
            "product_id": ls_id,
            "quantity": 999,
            "price": 1,  # Spoofed price must be ignored
            "next": "/cart",
        },
        follow_redirects=True,
    )
    assert add_res.status_code == 200
    assert f"({ls_stock * 1399:,})" not in add_res.text  # Sanity check
    assert "₹5,596" in add_res.text  # 4 * ₹1,399 = ₹5,596

    # Invalid coupon rejected
    bad_cp = client.post(
        "/cart/coupon/apply",
        data={"csrf_token": extract_csrf(add_res.text), "code": "FAKE999"},
        follow_redirects=True,
    )
    assert "not found" in bad_cp.text.lower()

    # Valid coupon PULSE10 applies (10% up to ₹500)
    ok_cp = client.post(
        "/cart/coupon/apply",
        data={"csrf_token": extract_csrf(bad_cp.text), "code": "PULSE10"},
        follow_redirects=True,
    )
    assert "PULSE10 applied" in ok_cp.text
    assert "-₹500" in ok_cp.text  # capped at ₹500
    assert "₹5,096" in ok_cp.text  # 5596 - 500 = 5096

    # Login merges guest cart into user SQLite cart
    login_page = client.get("/login")
    client.post(
        "/login",
        data={
            "csrf_token": extract_csrf(login_page.text),
            "email": "demo@cartpulse.in",
            "password": "DemoUser!2026",
        },
        follow_redirects=False,
    )
    merged_cart = client.get("/cart")
    assert merged_cart.status_code == 200
    assert "PureMist Ultrasonic Aroma Diffuser" in merged_cart.text
    assert "₹5,096" in merged_cart.text

    # Add headphones and verify server recalculates totals
    client.post(
        "/cart/add",
        data={"csrf_token": extract_csrf(merged_cart.text), "product_id": hp_id, "quantity": 1, "next": "/cart"},
        follow_redirects=True,
    )
    updated_cart = client.get("/cart")
    assert "₹11,595" in updated_cart.text  # (5596 + 6499) - 500 = 11,595
