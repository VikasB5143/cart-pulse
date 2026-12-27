"""End-to-end checkout journey, idempotency, ownership isolation, and single stock restore."""

from sqlalchemy import select

from app.models import Order, Product
from tests.conftest import extract_csrf


def _register_and_login(client, name: str, email: str, password: str = "Secret123"):
    r = client.get("/register")
    client.post(
        "/register",
        data={
            "csrf_token": extract_csrf(r.text),
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=False,
    )


def test_full_customer_checkout_idempotency_and_single_cancel_restore(client, test_db):
    with test_db() as db:
        kettle = db.scalar(select(Product).where(Product.sku == "CP-HK-001"))
        initial_stock = kettle.stock_quantity
        kettle_id = kettle.id

    _register_and_login(client, "Riya Verma", "riya@example.com")

    # Add 2 kettles (2 * 3499 = 6998)
    home = client.get("/")
    client.post(
        "/cart/add",
        data={"csrf_token": extract_csrf(home.text), "product_id": kettle_id, "quantity": 2, "next": "/cart"},
        follow_redirects=True,
    )

    # Apply coupon WELCOME200 (flat ₹200 off)
    cart_page = client.get("/cart")
    client.post(
        "/cart/coupon/apply",
        data={"csrf_token": extract_csrf(cart_page.text), "code": "WELCOME200"},
        follow_redirects=True,
    )

    # Step 2: add new shipping address
    step2 = client.get("/checkout?step=2")
    assert step2.status_code == 200
    s3 = client.post(
        "/checkout/address",
        data={
            "csrf_token": extract_csrf(step2.text),
            "address_mode": "new",
            "label": "Hostel",
            "recipient_name": "Riya Verma",
            "phone": "+91 98765 00099",
            "line1": "Block B, Campus Hostel",
            "city": "Pune",
            "state_name": "Maharashtra",
            "pincode": "411001",
        },
        follow_redirects=True,
    )
    assert "Step 3: Choose payment method" in s3.text

    # Step 3: choose simulated online payment
    s4 = client.post(
        "/checkout/payment",
        data={
            "csrf_token": extract_csrf(s3.text),
            "payment_method": "simulated_online",
            "notes": "Call at gate",
        },
        follow_redirects=True,
    )
    assert "Step 4: Final review" in s4.text
    assert "₹6,798" in s4.text  # 6998 - 200, free shipping

    import re
    idem_match = re.search(r'name="idempotency_key"\s+value="([^"]+)"', s4.text)
    assert idem_match
    idem_key = idem_match.group(1)
    csrf4 = extract_csrf(s4.text)

    # Place order twice with same idempotency key -> only ONE order created!
    conf1 = client.post(
        "/checkout/place-order",
        data={"csrf_token": csrf4, "idempotency_key": idem_key},
        follow_redirects=True,
    )
    assert conf1.status_code == 200
    assert "Order Confirmed!" in conf1.text

    conf2 = client.post(
        "/checkout/place-order",
        data={"csrf_token": csrf4, "idempotency_key": idem_key},
        follow_redirects=True,
    )
    assert conf2.status_code == 200

    with test_db() as db:
        riya_orders = list(db.scalars(select(Order).where(Order.shipping_name == "Riya Verma")).all())
        assert len(riya_orders) == 1
        order_num = riya_orders[0].order_number
        assert riya_orders[0].payment_status == "paid_simulated"
        assert riya_orders[0].total_paise == 679800
        refreshed = db.get(Product, kettle_id)
        assert refreshed.stock_quantity == initial_stock - 2

    # Customer cancels order twice -> stock restored EXACTLY ONCE!
    detail = client.get(f"/account/orders/{order_num}")
    csrf_det = extract_csrf(detail.text)
    client.post(f"/account/orders/{order_num}/cancel", data={"csrf_token": csrf_det}, follow_redirects=True)
    client.post(f"/account/orders/{order_num}/cancel", data={"csrf_token": csrf_det}, follow_redirects=True)

    with test_db() as db:
        refreshed = db.get(Product, kettle_id)
        assert refreshed.stock_quantity == initial_stock

    # Switch to a different customer and verify order ownership isolation!
    out = client.get("/account")
    client.post("/logout", data={"csrf_token": extract_csrf(out.text)}, follow_redirects=False)
    _register_and_login(client, "Vikram Rao", "vikram@example.com")

    sneak = client.get(f"/account/orders/{order_num}")
    assert sneak.status_code == 404
    vikram_account = client.get("/account")
    sneak_cancel = client.post(
        f"/account/orders/{order_num}/cancel",
        data={"csrf_token": extract_csrf(vikram_account.text)},
    )
    assert sneak_cancel.status_code == 404
