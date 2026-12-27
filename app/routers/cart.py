"""Shopping cart and coupon routes (guest + authenticated SQLite persistence)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Coupon, User
from app.security import get_optional_user, is_safe_next_url, verify_csrf_token
from app.services.cart_service import (
    add_item_to_cart,
    apply_coupon_to_cart,
    build_cart_summary,
    remove_cart_item,
    remove_coupon_from_cart,
    update_cart_item_quantity,
)
from app.services.flash import add_flash
from app.templating import build_context, templates

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("", response_class=HTMLResponse)
def view_cart(
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    summary = build_cart_summary(db, request, user)
    available_coupons = list(
        db.scalars(
            select(Coupon)
            .where(Coupon.is_active.is_(True))
            .order_by(Coupon.min_order_paise.asc())
            .limit(4)
        ).all()
    )
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": "Shopping Cart — Cart Pulse",
            "summary": summary,
            "available_coupons": available_coupons,
        },
    )
    return templates.TemplateResponse(request, "cart/cart.html", ctx)


@router.post("/add")
def add_to_cart(
    request: Request,
    csrf_token: str = Form(...),
    product_id: int = Form(...),
    quantity: int = Form(default=1),
    buy_now: str = Form(default="0"),
    next: str = Form(default="/cart"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    try:
        _item, msg = add_item_to_cart(db, request, user, product_id=product_id, quantity=quantity)
        add_flash(request, msg, "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
        return RedirectResponse(is_safe_next_url(next, "/products"), status_code=status.HTTP_303_SEE_OTHER)

    if buy_now == "1":
        if not user:
            add_flash(request, "Log in or register to complete your express checkout.", "info")
            return RedirectResponse("/login?next=/checkout", status_code=status.HTTP_303_SEE_OTHER)
        return RedirectResponse("/checkout", status_code=status.HTTP_303_SEE_OTHER)

    return RedirectResponse(is_safe_next_url(next, "/cart"), status_code=status.HTTP_303_SEE_OTHER)


@router.post("/items/{item_id}/update")
def update_item(
    item_id: int,
    request: Request,
    csrf_token: str = Form(...),
    quantity: int = Form(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    try:
        msg = update_cart_item_quantity(db, request, user, item_id=item_id, quantity=quantity)
        add_flash(request, msg, "info")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/items/{item_id}/remove")
def remove_item(
    item_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    try:
        msg = remove_cart_item(db, request, user, item_id=item_id)
        add_flash(request, msg, "info")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/coupon/apply")
def apply_coupon(
    request: Request,
    csrf_token: str = Form(...),
    code: str = Form(...),
    next: str = Form(default="/cart"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    try:
        msg = apply_coupon_to_cart(db, request, user, code=code)
        add_flash(request, msg, "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(is_safe_next_url(next, "/cart"), status_code=status.HTTP_303_SEE_OTHER)


@router.post("/coupon/remove")
def remove_coupon(
    request: Request,
    csrf_token: str = Form(...),
    next: str = Form(default="/cart"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    remove_coupon_from_cart(db, request, user)
    add_flash(request, "Coupon removed from your cart.", "info")
    return RedirectResponse(is_safe_next_url(next, "/cart"), status_code=status.HTTP_303_SEE_OTHER)
