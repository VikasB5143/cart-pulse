"""Coupon validation and discount computation (integer paise)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Coupon


def _as_aware_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_coupon_by_code(db: Session, code: str) -> Coupon | None:
    cleaned = (code or "").strip().upper()
    if not cleaned:
        return None
    return db.scalar(select(Coupon).where(Coupon.code == cleaned))


def evaluate_coupon(coupon: Coupon | None, subtotal_paise: int) -> tuple[bool, int, str]:
    """Validate a coupon against the current cart subtotal.

    Returns (is_valid, discount_paise, message).
    """
    if coupon is None:
        return False, 0, "Coupon code not found."
    if not coupon.is_active:
        return False, 0, "This coupon is no longer active."

    now = datetime.now(timezone.utc)
    valid_from = _as_aware_utc(coupon.valid_from)
    valid_until = _as_aware_utc(coupon.valid_until)
    if valid_from and now < valid_from:
        return False, 0, "This coupon is not active yet."
    if valid_until and now > valid_until:
        return False, 0, "This coupon has expired."

    if coupon.usage_limit is not None and coupon.used_count >= coupon.usage_limit:
        return False, 0, "This coupon has reached its usage limit."

    if subtotal_paise <= 0:
        return False, 0, "Add items to your cart before applying a coupon."

    if subtotal_paise < coupon.min_order_paise:
        needed_rupees = (coupon.min_order_paise - subtotal_paise + 99) // 100
        min_rupees = coupon.min_order_paise // 100
        return (
            False,
            0,
            f"Minimum order of ₹{min_rupees:,} required for {coupon.code} (add ₹{needed_rupees:,} more).",
        )

    if coupon.discount_type == "percent":
        discount = (subtotal_paise * coupon.discount_value) // 100
        if coupon.max_discount_paise is not None:
            discount = min(discount, coupon.max_discount_paise)
    else:
        discount = coupon.discount_value

    discount = max(0, min(discount, subtotal_paise))
    return True, discount, f"Coupon {coupon.code} applied!"
