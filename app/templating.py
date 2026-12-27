"""Shared Jinja2 template configuration, filters, and global context builder."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Cart, CartItem, Category, User, WishlistItem
from app.security import GUEST_CART_SESSION_KEY, get_or_create_csrf_token
from app.services.flash import pop_flashes

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def format_indian_number(value: int) -> str:
    """Format integer using Indian numbering system (e.g., 129999 -> 1,29,999)."""
    neg = value < 0
    s = str(abs(int(value)))
    if len(s) <= 3:
        out = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        out = ",".join(reversed(groups)) + "," + last3
    return f"-{out}" if neg else out


def format_inr(paise: int | None, show_paise: bool = False) -> str:
    """Format integer paise as an INR currency string (e.g., ₹1,499)."""
    if paise is None:
        return "₹0"
    neg = paise < 0
    abs_paise = abs(int(paise))
    rupees, rem = divmod(abs_paise, 100)
    formatted_rupees = format_indian_number(rupees)
    prefix = "-₹" if neg else "₹"
    if show_paise or rem != 0:
        return f"{prefix}{formatted_rupees}.{rem:02d}"
    return f"{prefix}{formatted_rupees}"


def format_dt(value: datetime | None, fmt: str = "%d %b %Y, %I:%M %p") -> str:
    if not value:
        return "—"
    return value.strftime(fmt)


def format_date(value: datetime | None) -> str:
    if not value:
        return "—"
    return value.strftime("%d %b %Y")


def status_badge_class(status_text: str) -> str:
    mapping = {
        "Placed": "badge-info",
        "Confirmed": "badge-primary",
        "Packed": "badge-warning",
        "Shipped": "badge-purple",
        "Delivered": "badge-success",
        "Cancelled": "badge-danger",
    }
    return mapping.get(status_text, "badge-neutral")


def build_query_url(base_path: str, params: dict[str, Any], **overrides: Any) -> str:
    merged: dict[str, str] = {}
    for k, v in params.items():
        if v is not None and str(v) != "":
            merged[k] = str(v)
    for k, v in overrides.items():
        if v is None or str(v) == "":
            merged.pop(k, None)
        else:
            merged[k] = str(v)
    qs = urlencode(merged)
    return f"{base_path}?{qs}" if qs else base_path


templates.env.filters["inr"] = format_inr
templates.env.filters["dt"] = format_dt
templates.env.filters["date_only"] = format_date
templates.env.filters["status_badge"] = status_badge_class
templates.env.globals["build_query_url"] = build_query_url
templates.env.globals["current_year"] = datetime.now().year


def build_context(
    request: Request,
    db: Session | None = None,
    user: User | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build standard template context including nav categories, counts, CSRF, and flashes."""
    settings = get_settings()
    csrf_token = get_or_create_csrf_token(request)
    flashes = pop_flashes(request)

    nav_categories: list[Category] = []
    cart_count = 0
    wishlist_count = 0
    wishlist_ids: set[int] = set()

    if db is not None:
        nav_categories = list(
            db.scalars(
                select(Category)
                .where(Category.is_active.is_(True))
                .order_by(Category.display_order.asc(), Category.name.asc())
            ).all()
        )
        if user is not None:
            cart_count = int(
                db.scalar(
                    select(func.coalesce(func.sum(CartItem.quantity), 0))
                    .join(Cart, CartItem.cart_id == Cart.id)
                    .where(Cart.user_id == user.id)
                )
                or 0
            )
            wishlist_ids = set(
                db.scalars(
                    select(WishlistItem.product_id).where(WishlistItem.user_id == user.id)
                ).all()
            )
            wishlist_count = len(wishlist_ids)
        else:
            guest_key = request.session.get(GUEST_CART_SESSION_KEY)
            if guest_key:
                cart_count = int(
                    db.scalar(
                        select(func.coalesce(func.sum(CartItem.quantity), 0))
                        .join(Cart, CartItem.cart_id == Cart.id)
                        .where(Cart.session_key == guest_key)
                    )
                    or 0
                )

    ctx: dict[str, Any] = {
        "request": request,
        "app_name": settings.APP_NAME,
        "free_shipping_threshold_paise": settings.FREE_SHIPPING_THRESHOLD_PAISE,
        "csrf_token": csrf_token,
        "flashes": flashes,
        "current_user": user,
        "nav_categories": nav_categories,
        "cart_count": cart_count,
        "wishlist_count": wishlist_count,
        "wishlist_ids": wishlist_ids,
        "search_query": request.query_params.get("q", ""),
        "low_stock_threshold": settings.LOW_STOCK_THRESHOLD,
    }
    if extra:
        ctx.update(extra)
    return ctx
