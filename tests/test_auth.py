"""Authentication, password hashing, CSRF, and authorization tests."""

from sqlalchemy import select

from app.models import User
from tests.conftest import extract_csrf


def test_register_login_logout_and_no_admin_escalation(client, test_db):
    r = client.get("/register")
    assert r.status_code == 200
    csrf = extract_csrf(r.text)

    # Attempt to smuggle role=admin during registration — must be ignored!
    resp = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "full_name": "Neha Kapoor",
            "email": "neha@example.com",
            "phone": "+91 98111 22334",
            "password": "Password123",
            "confirm_password": "Password123",
            "role": "admin",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    with test_db() as db:
        user = db.scalar(select(User).where(User.email == "neha@example.com"))
        assert user is not None
        assert user.role == "customer"
        assert user.password_hash != "Password123"
        assert user.password_hash.startswith("$argon2id$")

    # Duplicate email prevented
    r2 = client.get("/account")
    assert r2.status_code == 200
    assert "Neha Kapoor" in r2.text

    logout_csrf = extract_csrf(r2.text)
    out = client.post("/logout", data={"csrf_token": logout_csrf}, follow_redirects=False)
    assert out.status_code == 303

    r3 = client.get("/register")
    dup = client.post(
        "/register",
        data={
            "csrf_token": extract_csrf(r3.text),
            "full_name": "Another Neha",
            "email": "neha@example.com",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert dup.status_code == 400
    assert "already exists" in dup.text.lower()

    # Invalid login rejected
    bad = client.post(
        "/login",
        data={
            "csrf_token": extract_csrf(dup.text),
            "email": "neha@example.com",
            "password": "WrongPassword1",
        },
    )
    assert bad.status_code == 401

    # Valid login succeeds
    good = client.post(
        "/login",
        data={
            "csrf_token": extract_csrf(bad.text),
            "email": "neha@example.com",
            "password": "Password123",
        },
        follow_redirects=False,
    )
    assert good.status_code == 303


def test_protected_routes_and_csrf_enforced(client):
    r = client.get("/account", follow_redirects=False)
    assert r.status_code == 303
    assert "/login" in r.headers["location"]

    # Missing/invalid CSRF token rejected with 403
    r_bad = client.post(
        "/cart/add",
        data={"csrf_token": "bogus-token", "product_id": 1, "quantity": 1},
    )
    assert r_bad.status_code == 403
