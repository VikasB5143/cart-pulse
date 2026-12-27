"""Storefront catalog, search, filtering, sorting, pagination, and review tests."""

from tests.conftest import extract_csrf


def test_homepage_and_catalog_search(client):
    home = client.get("/")
    assert home.status_code == 200
    assert "Cart" in home.text and "Pulse" in home.text
    assert "Shop by Category" in home.text
    assert "Electronics" in home.text

    # Search finds matching seeded product
    s = client.get("/products?q=Gooseneck&sort=price_asc")
    assert s.status_code == 200
    assert "BrewCraft Matte Black Electric Gooseneck Kettle" in s.text

    # Empty state when nothing matches
    empty = client.get("/products?q=nonexistent-xyz-999")
    assert empty.status_code == 200
    assert "No products match your search" in empty.text


def test_category_filters_and_pagination(client):
    cat = client.get("/category/electronics?in_stock=1&max_price=5000&sort=price_desc")
    assert cat.status_code == 200
    assert "Electronics" in cat.text
    assert "PulseSound ANC Wireless Over-Ear Headphones" not in cat.text  # ₹6,499 > ₹5,000

    p1 = client.get("/products?page=1")
    p2 = client.get("/products?page=2")
    assert p1.status_code == 200 and p2.status_code == 200
    assert "Showing 12 of 36 products" in p1.text
    assert "Showing 12 of 36 products" in p2.text


def test_product_detail_and_review(client):
    pdp = client.get("/products/pulsesound-anc-wireless-headphones")
    assert pdp.status_code == 200
    assert "Specifications" in pdp.text
    assert "Related Products" in pdp.text

    # Login as seeded demo customer and submit a review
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
    pdp_auth = client.get("/products/chronobeat-amoled-fitness-smartwatch")
    rev = client.post(
        "/products/chronobeat-amoled-fitness-smartwatch/reviews",
        data={
            "csrf_token": extract_csrf(pdp_auth.text),
            "rating": 5,
            "title": "Crisp AMOLED screen",
            "comment": "Battery genuinely lasted over a week with daily run tracking.",
        },
        follow_redirects=True,
    )
    assert rev.status_code == 200
    assert "Crisp AMOLED screen" in rev.text
