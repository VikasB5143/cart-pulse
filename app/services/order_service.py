"""Order placement (transactional), simulated payment adapter, and cancellation."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models import (
    ALLOWED_STATUS_TRANSITIONS,
    Address,
    CANCELLABLE_STATUSES,
    Cart,
    CartItem,
    Coupon,
    Order,
    OrderItem,
    Product,
    User,
)
from app.models.base import utcnow
from app.services.coupon_service import evaluate_coupon


@dataclass
class PaymentResult:
    """Modular payment adapter result so a real gateway can replace the simulator later."""

    success: bool
    payment_status: str
    reference: str | None
    message: str


def process_payment_adapter(method: str, amount_paise: int, simulate_outcome: str = "success") -> PaymentResult:
    """Modular payment hook supporting COD and explicitly labeled simulated online payments.

    Never accepts or stores real card numbers, CVVs, or UPI PINs.
    """
    if method == "cod":
        return PaymentResult(
            success=True,
            payment_status="pending",
            reference=None,
            message="Cash on Delivery confirmed.",
        )
    if method == "simulated_online":
        if simulate_outcome == "fail":
            return PaymentResult(
                success=False,
                payment_status="failed",
                reference=None,
                message="Simulated payment declined (demo mode). No money was charged. Please try again or choose Cash on Delivery.",
            )
        ref = f"SIM-{secrets.token_hex(4).upper()}"
        return PaymentResult(
            success=True,
            payment_status="paid_simulated",
            reference=ref,
            message=f"Simulated online payment authorized (ref {ref}). No real charge occurred.",
        )
    raise ValueError("Unsupported payment method.")


def _generate_order_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(3).upper()
    return f"CP-{stamp}-{suffix}"


def place_order_from_cart(
    db: Session,
    user: User,
    address: Address,
    payment_method: str,
    notes: str = "",
    idempotency_key: str | None = None,
    simulate_outcome: str = "success",
) -> tuple[Order, bool]:
    """Atomically place an order from the user's persisted SQLite cart.

    Returns (order, created_new). If idempotency_key matches an existing order
    belonging to the user, returns (existing_order, False) to prevent duplicates.
    """
    if payment_method not in ("cod", "simulated_online"):
        raise ValueError("Please select a valid payment method.")

    if idempotency_key:
        existing_order = db.scalar(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.idempotency_key == idempotency_key, Order.user_id == user.id)
        )
        if existing_order:
            return existing_order, False

    settings = get_settings()

    cart = db.scalar(
        select(Cart)
        .options(
            joinedload(Cart.coupon),
            selectinload(Cart.items).joinedload(CartItem.product).selectinload(Product.images),
        )
        .where(Cart.user_id == user.id)
    )
    if not cart or not cart.items:
        raise ValueError("Your shopping cart is empty.")

    # Validate active items and stock before mutating
    subtotal_paise = 0
    order_snapshots: list[dict] = []
    for ci in cart.items:
        product = ci.product
        if not product or not product.is_active:
            raise ValueError(f"'{product.name if product else 'An item'}' is no longer available. Please remove it from your cart.")
        if ci.quantity <= 0:
            raise ValueError("Invalid item quantity in cart.")
        if product.stock_quantity < ci.quantity:
            raise ValueError(f"Only {product.stock_quantity} unit(s) of '{product.name}' remain in stock.")
        line_total = product.price_paise * ci.quantity
        subtotal_paise += line_total
        order_snapshots.append(
            {
                "product_id": product.id,
                "product_name": product.name,
                "product_sku": product.sku,
                "product_image_url": product.primary_image_url,
                "unit_price_paise": product.price_paise,
                "quantity": ci.quantity,
                "line_total_paise": line_total,
            }
        )

    discount_paise = 0
    applied_coupon: Coupon | None = None
    if cart.coupon is not None:
        ok, disc, _msg = evaluate_coupon(cart.coupon, subtotal_paise)
        if ok:
            discount_paise = disc
            applied_coupon = cart.coupon

    after_discount = max(0, subtotal_paise - discount_paise)
    shipping_paise = (
        0
        if after_discount >= settings.FREE_SHIPPING_THRESHOLD_PAISE
        else settings.STANDARD_SHIPPING_PAISE
    )
    total_paise = after_discount + shipping_paise

    # Payment check (modular adapter) before consuming stock
    pay_result = process_payment_adapter(payment_method, total_paise, simulate_outcome=simulate_outcome)
    if not pay_result.success:
        raise ValueError(pay_result.message)

    try:
        # Atomic conditional stock decrement to prevent overselling
        for snap in order_snapshots:
            res = db.execute(
                update(Product)
                .where(
                    Product.id == snap["product_id"],
                    Product.is_active.is_(True),
                    Product.stock_quantity >= snap["quantity"],
                )
                .values(
                    stock_quantity=Product.stock_quantity - snap["quantity"],
                    sold_count=Product.sold_count + snap["quantity"],
                )
            )
            if res.rowcount != 1:
                raise ValueError(f"Insufficient stock for '{snap['product_name']}'. Please review your cart and try again.")

        # Atomically increment coupon usage if limited
        coupon_code_snapshot: str | None = None
        if applied_coupon is not None:
            coupon_stmt = (
                update(Coupon)
                .where(Coupon.id == applied_coupon.id, Coupon.is_active.is_(True))
                .values(used_count=Coupon.used_count + 1)
            )
            if applied_coupon.usage_limit is not None:
                coupon_stmt = coupon_stmt.where(Coupon.used_count < applied_coupon.usage_limit)
            c_res = db.execute(coupon_stmt)
            if c_res.rowcount != 1:
                raise ValueError(f"Coupon {applied_coupon.code} is no longer available.")
            coupon_code_snapshot = applied_coupon.code

        order_number = _generate_order_number()
        while db.scalar(select(Order.id).where(Order.order_number == order_number)):
            order_number = _generate_order_number()

        order = Order(
            order_number=order_number,
            user_id=user.id,
            idempotency_key=idempotency_key or None,
            status="Placed",
            payment_method=payment_method,
            payment_status=pay_result.payment_status,
            payment_reference=pay_result.reference,
            subtotal_paise=subtotal_paise,
            discount_paise=discount_paise,
            shipping_paise=shipping_paise,
            total_paise=total_paise,
            coupon_code=coupon_code_snapshot,
            shipping_name=address.recipient_name,
            shipping_phone=address.phone,
            shipping_line1=address.line1,
            shipping_line2=address.line2,
            shipping_city=address.city,
            shipping_state=address.state,
            shipping_pincode=address.pincode,
            shipping_country=address.country,
            notes=(notes or "").strip()[:500] or None,
            stock_restored=False,
        )
        db.add(order)
        db.flush()

        for snap in order_snapshots:
            db.add(OrderItem(order_id=order.id, **snap))

        # Clear cart items and coupon
        for ci in list(cart.items):
            db.delete(ci)
        cart.coupon_id = None

        db.commit()
    except Exception:
        db.rollback()
        raise

    loaded = db.scalar(
        select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
    )
    return loaded, True


def _restore_order_stock_once(db: Session, order: Order) -> None:
    """Restore product stock for each item in a cancelled order (caller ensures single execution)."""
    items = list(db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all())
    for item in items:
        if item.product_id is not None:
            db.execute(
                update(Product)
                .where(Product.id == item.product_id)
                .values(
                    stock_quantity=Product.stock_quantity + item.quantity,
                    sold_count=Product.sold_count - item.quantity,
                )
            )


def cancel_order_by_customer(db: Session, order_id: int, user: User) -> Order:
    """Cancel an eligible customer order atomically and restore stock exactly once."""
    order = db.scalar(
        select(Order).where(Order.id == order_id, Order.user_id == user.id)
    )
    if not order:
        raise LookupError("Order not found.")
    if order.status not in CANCELLABLE_STATUSES:
        raise ValueError(f"Orders in '{order.status}' status can no longer be cancelled.")

    now = utcnow()
    new_pay_status = "refunded" if order.payment_status == "paid_simulated" else order.payment_status
    res = db.execute(
        update(Order)
        .where(
            Order.id == order.id,
            Order.user_id == user.id,
            Order.status.in_(CANCELLABLE_STATUSES),
            Order.stock_restored.is_(False),
        )
        .values(
            status="Cancelled",
            stock_restored=True,
            cancelled_at=now,
            payment_status=new_pay_status,
            updated_at=now,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise ValueError("This order has already been cancelled or updated.")

    _restore_order_stock_once(db, order)
    db.commit()
    return db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order.id))


def update_order_status_by_admin(db: Session, order_id: int, new_status: str) -> Order:
    """Validate status transition and restore stock atomically if transitioning to Cancelled."""
    order = db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order_id))
    if not order:
        raise LookupError("Order not found.")
    if new_status == order.status:
        return order
    allowed = ALLOWED_STATUS_TRANSITIONS.get(order.status, ())
    if new_status not in allowed:
        raise ValueError(f"Cannot change order status from '{order.status}' to '{new_status}'.")

    now = utcnow()
    if new_status == "Cancelled":
        new_pay_status = "refunded" if order.payment_status == "paid_simulated" else order.payment_status
        res = db.execute(
            update(Order)
            .where(
                Order.id == order.id,
                Order.status == order.status,
                Order.stock_restored.is_(False),
            )
            .values(
                status="Cancelled",
                stock_restored=True,
                cancelled_at=now,
                payment_status=new_pay_status,
                updated_at=now,
            )
        )
        if res.rowcount != 1:
            db.rollback()
            raise ValueError("Order status changed concurrently; please refresh.")
        _restore_order_stock_once(db, order)
        db.commit()
    else:
        values: dict = {"status": new_status, "updated_at": now}
        if new_status == "Delivered":
            values["delivered_at"] = now
            if order.payment_method == "cod" and order.payment_status == "pending":
                values["payment_status"] = "paid_simulated"
        db.execute(update(Order).where(Order.id == order.id).values(**values))
        db.commit()

    return db.scalar(
        select(Order)
        .options(selectinload(Order.items), joinedload(Order.user))
        .where(Order.id == order.id)
    )
