"""Storefront routes: homepage, catalog/search, product detail, reviews, and info pages."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Category, ContactMessage, PromoBanner, User
from app.schemas.forms import normalize_email, parse_rupees_to_paise
from app.security import get_optional_user, verify_csrf_token
from app.services.catalog_service import (
    get_active_categories,
    get_homepage_sections,
    get_product_by_slug,
    get_related_products,
    search_products,
    upsert_review,
)
from app.services.flash import add_flash
from app.templating import build_context, templates

router = APIRouter(tags=["storefront"])

STATIC_PAGES = {
    "about": {
        "title": "About Cart Pulse",
        "subtitle": "Built for fast discovery, honest pricing, and smooth shopping across India.",
    },
    "contact": {
        "title": "Contact Us",
        "subtitle": "Have a question about an order, product, or partnership? Send us a message.",
    },
    "faq": {
        "title": "Frequently Asked Questions",
        "subtitle": "Quick answers on shipping, payments, returns, coupons, and your account.",
    },
    "shipping": {
        "title": "Shipping Policy",
        "subtitle": "Transparent delivery timelines and free shipping on orders above ₹999.",
    },
    "returns": {
        "title": "Returns & Cancellation Policy",
        "subtitle": "Easy cancellations before dispatch and straightforward return guidelines.",
    },
    "privacy": {
        "title": "Privacy Policy",
        "subtitle": "How Cart Pulse handles and protects your personal information.",
    },
    "terms": {
        "title": "Terms of Service",
        "subtitle": "Store terms for browsing, ordering, coupons, and demo payments.",
    },
}


@router.get("/", response_class=HTMLResponse)
def homepage(
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    categories = get_active_categories(db)
    sections = get_homepage_sections(db)
    hero_banners = list(
        db.scalars(
            select(PromoBanner)
            .where(PromoBanner.is_active.is_(True), PromoBanner.slot == "hero")
            .order_by(PromoBanner.display_order.asc(), PromoBanner.id.asc())
        ).all()
    )
    strip_banner = db.scalar(
        select(PromoBanner)
        .where(PromoBanner.is_active.is_(True), PromoBanner.slot == "strip")
        .order_by(PromoBanner.display_order.asc(), PromoBanner.id.asc())
        .limit(1)
    )
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": "Cart Pulse — Shop at the speed of discovery",
            "categories": categories,
            "hero_banners": hero_banners,
            "strip_banner": strip_banner,
            "featured_products": sections["featured"],
            "bestseller_products": sections["bestsellers"],
            "new_arrivals": sections["new_arrivals"],
            "deal_products": sections["deals"],
        },
    )
    return templates.TemplateResponse(request, "storefront/home.html", ctx)


def _render_product_listing(
    request: Request,
    db: Session,
    user: User | None,
    *,
    category_slug: str | None = None,
    q: str | None = None,
    min_price: str | None = None,
    max_price: str | None = None,
    rating: str | None = None,
    in_stock: str | None = None,
    deals: str | None = None,
    tag: str | None = None,
    sort: str = "popular",
    page: int = 1,
):
    settings = get_settings()
    min_paise = None
    max_paise = None
    filter_warning = None

    try:
        if min_price and min_price.strip():
            min_paise = parse_rupees_to_paise(min_price, "Minimum price", allow_blank=True)
        if max_price and max_price.strip():
            max_paise = parse_rupees_to_paise(max_price, "Maximum price", allow_blank=True)
    except ValueError as exc:
        filter_warning = str(exc)

    min_rating = None
    if rating and rating.strip():
        try:
            min_rating = float(rating)
        except ValueError:
            min_rating = None

    in_stock_bool = str(in_stock or "").lower() in ("1", "true", "on", "yes")
    deals_bool = str(deals or "").lower() in ("1", "true", "on", "yes")

    selected_category = None
    if category_slug:
        selected_category = db.scalar(select(Category).where(Category.slug == category_slug))
        if not selected_category:
            raise HTTPException(status_code=404, detail="Category not found.")

    result = search_products(
        db,
        q=q,
        category_slug=category_slug,
        min_price_paise=min_paise,
        max_price_paise=max_paise,
        min_rating=min_rating,
        in_stock_only=in_stock_bool,
        deals_only=deals_bool,
        tag=tag,
        sort=sort,
        page=page,
        per_page=settings.ITEMS_PER_PAGE,
    )

    query_params = {
        "q": q or "",
        "category": category_slug or "",
        "min_price": min_price or "",
        "max_price": max_price or "",
        "rating": rating or "",
        "in_stock": "1" if in_stock_bool else "",
        "deals": "1" if deals_bool else "",
        "tag": tag or "",
        "sort": sort,
    }
    base_url = f"/category/{category_slug}" if request.url.path.startswith("/category/") and category_slug else "/products"

    if selected_category:
        heading = selected_category.name
    elif deals_bool:
        heading = "Top Deals & Discounts"
    elif tag == "bestsellers":
        heading = "Best Sellers"
    elif tag == "new":
        heading = "New Arrivals"
    elif tag == "featured":
        heading = "Featured Products"
    elif q and q.strip():
        heading = f'Search results for "{q.strip()}"'
    else:
        heading = "All Products"

    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": f"{heading} — Cart Pulse",
            "heading": heading,
            "selected_category": selected_category,
            "result": result,
            "products": result.items,
            "query_params": query_params,
            "base_url": base_url,
            "filter_warning": filter_warning,
            "in_stock_checked": in_stock_bool,
            "deals_checked": deals_bool,
            "current_sort": sort,
            "current_rating": rating or "",
            "min_price": min_price or "",
            "max_price": max_price or "",
            "active_category_slug": category_slug or "",
            "active_tag": tag or "",
        },
    )
    return templates.TemplateResponse(request, "products/list.html", ctx)


@router.get("/products", response_class=HTMLResponse)
def product_list(
    request: Request,
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    rating: str | None = Query(default=None),
    in_stock: str | None = Query(default=None),
    deals: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    sort: str = Query(default="popular"),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    return _render_product_listing(
        request,
        db,
        user,
        category_slug=category or None,
        q=q,
        min_price=min_price,
        max_price=max_price,
        rating=rating,
        in_stock=in_stock,
        deals=deals,
        tag=tag,
        sort=sort,
        page=page,
    )


@router.get("/category/{slug}", response_class=HTMLResponse)
def category_page(
    slug: str,
    request: Request,
    q: str | None = Query(default=None),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    rating: str | None = Query(default=None),
    in_stock: str | None = Query(default=None),
    deals: str | None = Query(default=None),
    sort: str = Query(default="popular"),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    return _render_product_listing(
        request,
        db,
        user,
        category_slug=slug,
        q=q,
        min_price=min_price,
        max_price=max_price,
        rating=rating,
        in_stock=in_stock,
        deals=deals,
        sort=sort,
        page=page,
    )


@router.get("/products/{slug}", response_class=HTMLResponse)
def product_detail(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    product = get_product_by_slug(db, slug)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    related = get_related_products(db, product, limit=4)
    user_review = None
    if user:
        user_review = next((r for r in product.reviews if r.user_id == user.id), None)

    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": f"{product.name} — Cart Pulse",
            "product": product,
            "related_products": related,
            "user_review": user_review,
            "rating_distribution": {
                star: sum(1 for r in product.reviews if r.rating == star)
                for star in (5, 4, 3, 2, 1)
            },
        },
    )
    return templates.TemplateResponse(request, "products/detail.html", ctx)


@router.post("/products/{slug}/reviews")
def submit_review(
    slug: str,
    request: Request,
    csrf_token: str = Form(...),
    rating: int = Form(...),
    title: str = Form(default=""),
    comment: str = Form(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    if not user:
        add_flash(request, "Please log in to leave a product review.", "info")
        return RedirectResponse(f"/login?next=/products/{slug}", status_code=status.HTTP_303_SEE_OTHER)

    product = get_product_by_slug(db, slug)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    try:
        upsert_review(db, product, user.id, rating=rating, title=title, comment=comment)
        add_flash(request, "Thank you! Your review has been saved.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")

    return RedirectResponse(f"/products/{slug}#reviews", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/pages/{slug}", response_class=HTMLResponse)
def info_page(
    slug: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    meta = STATIC_PAGES.get(slug)
    if not meta:
        raise HTTPException(status_code=404, detail="Page not found.")
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": f"{meta['title']} — Cart Pulse",
            "page_slug": slug,
            "page_meta": meta,
        },
    )
    return templates.TemplateResponse(request, "storefront/page.html", ctx)


@router.post("/pages/contact")
def submit_contact_form(
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    email: str = Form(...),
    subject: str = Form(...),
    message: str = Form(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    clean_name = name.strip()
    clean_subject = subject.strip()
    clean_message = message.strip()
    try:
        if len(clean_name) < 2:
            raise ValueError("Please enter your name.")
        clean_email = normalize_email(email)
        if len(clean_subject) < 3:
            raise ValueError("Please enter a subject.")
        if len(clean_message) < 10:
            raise ValueError("Please enter at least 10 characters in your message.")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
        return RedirectResponse("/pages/contact", status_code=status.HTTP_303_SEE_OTHER)

    db.add(
        ContactMessage(
            name=clean_name[:120],
            email=clean_email,
            subject=clean_subject[:160],
            message=clean_message[:2000],
        )
    )
    db.commit()
    add_flash(request, "Thanks for reaching out! Your message has been recorded and our support team will respond soon.", "success")
    return RedirectResponse("/pages/contact", status_code=status.HTTP_303_SEE_OTHER)
