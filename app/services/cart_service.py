"""Shopping cart persistence (SQLite for logged-in users and guests) and merge logic."""

from __future__ import annotations

import secrets
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.models import Cart, CartItem, Coupon, Product, User
from app.security import GUEST_CART_SESSION_KEY
from app.services.coupon_service import evaluate_coupon, get_coupon_by_code


@dataclass
class CartLineView:
    item: CartItem
    product: Product
    unit_price_paise: int
    line_total_paise: int
    stock_warning: str | None = None


@dataclass
class CartSummary:
    cart: Cart | None
    lines: list[CartLineView]
    item_count: int
    subtotal_paise: int
    discount_paise: int
    shipping_paise: int
    total_paise: int
    coupon: Coupon | None
    coupon_message: str | None
    free_shipping_gap_paise: int
    has_stock_issue: bool


def _load_cart_stmt(cart_id: int):
    return (
        select(Cart)
        .options(
            joinedload(Cart.coupon),
            selectinload(Cart.items)
            .joinedload(CartItem.product)
            .selectinload(Product.images),
        )
        .where(Cart.id == cart_id)
    )


def get_existing_cart(db: Session, request: Request, user: User | None) -> Cart | None:
    if user is not None:
        cart = db.scalar(select(Cart.id).where(Cart.user_id == user.id))
        if cart is None:
            return None
        return db.scalar(_load_cart_stmt(cart))

    guest_key = request.session.get(GUEST_CART_SESSION_KEY)
    if not guest_key:
        return None
    cart_id = db.scalar(select(Cart.id).where(Cart.session_key == guest_key))
    if cart_id is None:
        return None
    return db.scalar(_load_cart_stmt(cart_id))


def get_or_create_cart(db: Session, request: Request, user: User | None) -> Cart:
    if user is not None:
        cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
        if not cart:
            cart = Cart(user_id=user.id)
            db.add(cart)
            db.commit()
            db.refresh(cart)
        return cart

    guest_key = request.session.get(GUEST_CART_SESSION_KEY)
    if guest_key:
        cart = db.scalar(select(Cart).where(Cart.session_key == guest_key))
        if cart:
            return cart

    new_key = secrets.token_urlsafe(24)
    request.session[GUEST_CART_SESSION_KEY] = new_key
    cart = Cart(session_key=new_key)
    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def add_item_to_cart(
    db: Session,
    request: Request,
    user: User | None,
    product_id: int,
    quantity: int = 1,
) -> tuple[CartItem, str]:
    if quantity < 1:
        raise ValueError("Quantity must be at least 1.")

    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise ValueError("This product is currently unavailable.")
    if product.stock_quantity <= 0:
        raise ValueError(f"{product.name} is currently out of stock.")

    cart = get_or_create_cart(db, request, user)
    existing = db.scalar(
        select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product.id)
    )
    if existing:
        desired_qty = existing.quantity + quantity
        if desired_qty > product.stock_quantity:
            existing.quantity = product.stock_quantity
            db.commit()
            db.refresh(existing)
            return existing, f"Only {product.stock_quantity} left in stock. Cart quantity adjusted."
        existing.quantity = desired_qty
        db.commit()
        db.refresh(existing)
        return existing, f"Updated {product.name} quantity to {existing.quantity} in your cart."

    safe_qty = min(quantity, product.stock_quantity)
    item = CartItem(cart_id=cart.id, product_id=product.id, quantity=safe_qty)
    db.add(item)
    db.commit()
    db.refresh(item)
    if quantity > product.stock_quantity:
        return item, f"Only {product.stock_quantity} available — added maximum stock to your cart."
    return item, f"Added {product.name} to your cart."


def update_cart_item_quantity(
    db: Session,
    request: Request,
    user: User | None,
    item_id: int,
    quantity: int,
) -> str:
    cart = get_existing_cart(db, request, user)
    if not cart:
        raise ValueError("Your cart is empty.")
    item = db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id))
    if not item:
        raise ValueError("Cart item not found.")

    if quantity <= 0:
        name = item.product.name if item.product else "Item"
        db.delete(item)
        db.commit()
        return f"Removed {name} from your cart."

    product = db.get(Product, item.product_id)
    if not product or not product.is_active or product.stock_quantity <= 0:
        db.delete(item)
        db.commit()
        return "Item is no longer available and was removed from your cart."

    if quantity > product.stock_quantity:
        item.quantity = product.stock_quantity
        db.commit()
        return f"Only {product.stock_quantity} unit(s) of {product.name} available. Quantity adjusted."

    item.quantity = quantity
    db.commit()
    return f"Updated {product.name} quantity to {quantity}."


def remove_cart_item(db: Session, request: Request, user: User | None, item_id: int) -> str:
    cart = get_existing_cart(db, request, user)
    if not cart:
        raise ValueError("Cart item not found.")
    item = db.scalar(select(CartItem).where(CartItem.id == item_id, CartItem.cart_id == cart.id))
    if not item:
        raise ValueError("Cart item not found.")
    name = item.product.name if item.product else "Item"
    db.delete(item)
    db.commit()
    return f"Removed {name} from your cart."


def apply_coupon_to_cart(db: Session, request: Request, user: User | None, code: str) -> str:
    cart = get_existing_cart(db, request, user)
    if not cart or not cart.items:
        raise ValueError("Add items to your cart before applying a coupon.")

    coupon = get_coupon_by_code(db, code)
    subtotal = sum(
        (ci.product.price_paise * ci.quantity)
        for ci in cart.items
        if ci.product and ci.product.is_active
    )
    ok, _discount, msg = evaluate_coupon(coupon, subtotal)
    if not ok or coupon is None:
        raise ValueError(msg)

    cart.coupon_id = coupon.id
    db.commit()
    return msg


def remove_coupon_from_cart(db: Session, request: Request, user: User | None) -> None:
    cart = get_existing_cart(db, request, user)
    if cart and cart.coupon_id is not None:
        cart.coupon_id = None
        db.commit()


def merge_guest_cart_into_user(db: Session, request: Request, user: User) -> None:
    """Safely merge any guest SQLite cart into the authenticated user's cart on login."""
    guest_key = request.session.pop(GUEST_CART_SESSION_KEY, None)
    if not guest_key:
        return

    guest_cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).joinedload(CartItem.product))
        .where(Cart.session_key == guest_key)
    )
    if not guest_cart:
        return

    user_cart = db.scalar(
        select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == user.id)
    )
    if not user_cart:
        user_cart = Cart(user_id=user.id)
        db.add(user_cart)
        db.flush()

    existing_by_product = {ci.product_id: ci for ci in user_cart.items}
    for g_item in guest_cart.items:
        product = g_item.product
        if not product or not product.is_active or product.stock_quantity <= 0:
            continue
        if g_item.product_id in existing_by_product:
            target = existing_by_product[g_item.product_id]
            target.quantity = min(product.stock_quantity, target.quantity + g_item.quantity)
        else:
            capped_qty = min(product.stock_quantity, g_item.quantity)
            db.add(CartItem(cart_id=user_cart.id, product_id=product.id, quantity=capped_qty))

    if user_cart.coupon_id is None and guest_cart.coupon_id is not None:
        user_cart.coupon_id = guest_cart.coupon_id

    db.delete(guest_cart)
    db.commit()


def build_cart_summary(db: Session, request: Request, user: User | None) -> CartSummary:
    settings = get_settings()
    cart = get_existing_cart(db, request, user)
    if not cart or not cart.items:
        return CartSummary(
            cart=cart,
            lines=[],
            item_count=0,
            subtotal_paise=0,
            discount_paise=0,
            shipping_paise=0,
            total_paise=0,
            coupon=None,
            coupon_message=None,
            free_shipping_gap_paise=settings.FREE_SHIPPING_THRESHOLD_PAISE,
            has_stock_issue=False,
        )

    lines: list[CartLineView] = []
    subtotal_paise = 0
    item_count = 0
    has_stock_issue = False

    for ci in cart.items:
        product = ci.product
        if not product:
            continue
        warning: str | None = None
        if not product.is_active:
            warning = "This product is no longer available. Please remove it to check out."
            has_stock_issue = True
        elif product.stock_quantity <= 0:
            warning = "Currently out of stock. Please remove it to check out."
            has_stock_issue = True
        elif ci.quantity > product.stock_quantity:
            warning = f"Only {product.stock_quantity} left in stock. Please reduce quantity."
            has_stock_issue = True

        line_total = product.price_paise * ci.quantity
        if product.is_active:
            subtotal_paise += line_total
            item_count += ci.quantity

        lines.append(
            CartLineView(
                item=ci,
                product=product,
                unit_price_paise=product.price_paise,
                line_total_paise=line_total,
                stock_warning=warning,
            )
        )

    discount_paise = 0
    active_coupon: Coupon | None = None
    coupon_msg: str | None = None
    if cart.coupon is not None:
        ok, disc, msg = evaluate_coupon(cart.coupon, subtotal_paise)
        if ok:
            discount_paise = disc
            active_coupon = cart.coupon
            coupon_msg = msg
        else:
            coupon_msg = msg

    after_discount = max(0, subtotal_paise - discount_paise)
    if after_discount == 0:
        shipping_paise = 0
        gap = settings.FREE_SHIPPING_THRESHOLD_PAISE
    elif after_discount >= settings.FREE_SHIPPING_THRESHOLD_PAISE:
        shipping_paise = 0
        gap = 0
    else:
        shipping_paise = settings.STANDARD_SHIPPING_PAISE
        gap = settings.FREE_SHIPPING_THRESHOLD_PAISE - after_discount

    total_paise = after_discount + shipping_paise

    return CartSummary(
        cart=cart,
        lines=lines,
        item_count=item_count,
        subtotal_paise=subtotal_paise,
        discount_paise=discount_paise,
        shipping_paise=shipping_paise,
        total_paise=total_paise,
        coupon=active_coupon,
        coupon_message=coupon_msg,
        free_shipping_gap_paise=gap,
        has_stock_issue=has_stock_issue,
    )
