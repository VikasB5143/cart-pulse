"""Multi-step checkout and order confirmation routes."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Address, Order, User
from app.security import get_current_user, get_optional_user, verify_csrf_token
from app.services.auth_service import create_address
from app.services.cart_service import build_cart_summary
from app.services.flash import add_flash
from app.services.order_service import place_order_from_cart
from app.templating import build_context, templates

router = APIRouter(prefix="/checkout", tags=["checkout"])


def _checkout_redirect_if_guest(user: User | None) -> RedirectResponse | None:
    if not user:
        return RedirectResponse("/login?next=/checkout", status_code=status.HTTP_303_SEE_OTHER)
    return None


@router.get("", response_class=HTMLResponse)
def checkout_page(
    request: Request,
    step: int = Query(default=1, ge=1, le=4),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    guest_redir = _checkout_redirect_if_guest(user)
    if guest_redir:
        add_flash(request, "Please log in or create an account to check out.", "info")
        return guest_redir

    summary = build_cart_summary(db, request, user)
    if not summary.lines:
        add_flash(request, "Your cart is empty. Add items before checking out.", "warning")
        return RedirectResponse("/products", status_code=status.HTTP_303_SEE_OTHER)
    if summary.has_stock_issue:
        add_flash(request, "Please fix stock or availability issues in your cart before checkout.", "error")
        return RedirectResponse("/cart", status_code=status.HTTP_303_SEE_OTHER)

    addresses = list(
        db.scalars(
            select(Address)
            .where(Address.user_id == user.id)
            .order_by(Address.is_default.desc(), Address.id.desc())
        ).all()
    )

    state = dict(request.session.get("checkout_state", {}))
    selected_address_id = state.get("address_id")
    selected_address = None
    if selected_address_id:
        selected_address = next((a for a in addresses if a.id == selected_address_id), None)
    if not selected_address and addresses:
        selected_address = addresses[0]
        state["address_id"] = selected_address.id

    payment_method = state.get("payment_method", "cod")
    if step >= 3 and not selected_address:
        add_flash(request, "Please select or add a shipping address first.", "warning")
        step = 2

    # Ensure unique idempotency key for step 4 order submission
    if step == 4 and not state.get("idempotency_key"):
        state["idempotency_key"] = secrets.token_hex(16)
    elif not state.get("idempotency_key"):
        state["idempotency_key"] = secrets.token_hex(16)

    request.session["checkout_state"] = state

    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": f"Checkout (Step {step}/4) — Cart Pulse",
            "step": step,
            "summary": summary,
            "addresses": addresses,
            "selected_address": selected_address,
            "payment_method": payment_method,
            "checkout_notes": state.get("notes", ""),
            "idempotency_key": state.get("idempotency_key"),
        },
    )
    return templates.TemplateResponse(request, "checkout/checkout.html", ctx)


@router.post("/address")
def checkout_select_address(
    request: Request,
    csrf_token: str = Form(...),
    address_mode: str = Form(default="existing"),
    address_id: str = Form(default=""),
    label: str = Form(default="Home"),
    recipient_name: str = Form(default=""),
    phone: str = Form(default=""),
    line1: str = Form(default=""),
    line2: str = Form(default=""),
    city: str = Form(default=""),
    state_name: str = Form(default=""),
    pincode: str = Form(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    c_state = dict(request.session.get("checkout_state", {}))

    if address_mode == "new":
        try:
            addr = create_address(
                db,
                user,
                label=label,
                recipient_name=recipient_name,
                phone=phone,
                line1=line1,
                line2=line2,
                city=city,
                state=state_name,
                pincode=pincode,
                is_default=False,
            )
            c_state["address_id"] = addr.id
        except ValueError as exc:
            add_flash(request, str(exc), "error")
            return RedirectResponse("/checkout?step=2", status_code=status.HTTP_303_SEE_OTHER)
    else:
        try:
            aid = int(address_id)
        except ValueError:
            add_flash(request, "Please select a valid shipping address.", "error")
            return RedirectResponse("/checkout?step=2", status_code=status.HTTP_303_SEE_OTHER)
        addr = db.scalar(select(Address).where(Address.id == aid, Address.user_id == user.id))
        if not addr:
            add_flash(request, "Selected address was not found.", "error")
            return RedirectResponse("/checkout?step=2", status_code=status.HTTP_303_SEE_OTHER)
        c_state["address_id"] = addr.id

    request.session["checkout_state"] = c_state
    return RedirectResponse("/checkout?step=3", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/payment")
def checkout_select_payment(
    request: Request,
    csrf_token: str = Form(...),
    payment_method: str = Form(...),
    notes: str = Form(default=""),
):
    verify_csrf_token(request, csrf_token)
    if payment_method not in ("cod", "simulated_online"):
        add_flash(request, "Please choose a valid payment method.", "error")
        return RedirectResponse("/checkout?step=3", status_code=status.HTTP_303_SEE_OTHER)

    c_state = dict(request.session.get("checkout_state", {}))
    c_state["payment_method"] = payment_method
    c_state["notes"] = notes.strip()[:500]
    request.session["checkout_state"] = c_state
    return RedirectResponse("/checkout?step=4", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/place-order")
def checkout_place_order(
    request: Request,
    csrf_token: str = Form(...),
    idempotency_key: str = Form(...),
    simulate_outcome: str = Form(default="success"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    c_state = dict(request.session.get("checkout_state", {}))
    addr_id = c_state.get("address_id")
    if not addr_id:
        add_flash(request, "Please select a shipping address before placing your order.", "warning")
        return RedirectResponse("/checkout?step=2", status_code=status.HTTP_303_SEE_OTHER)

    address = db.scalar(select(Address).where(Address.id == int(addr_id), Address.user_id == user.id))
    if not address:
        add_flash(request, "Shipping address not found. Please pick another.", "error")
        return RedirectResponse("/checkout?step=2", status_code=status.HTTP_303_SEE_OTHER)

    payment_method = c_state.get("payment_method", "cod")
    notes = c_state.get("notes", "")

    try:
        order, created = place_order_from_cart(
            db,
            user=user,
            address=address,
            payment_method=payment_method,
            notes=notes,
            idempotency_key=idempotency_key.strip()[:80],
            simulate_outcome="fail" if simulate_outcome == "fail" else "success",
        )
    except ValueError as exc:
        add_flash(request, str(exc), "error")
        return RedirectResponse("/checkout?step=4", status_code=status.HTTP_303_SEE_OTHER)

    request.session.pop("checkout_state", None)
    if created:
        add_flash(request, f"Order {order.order_number} placed successfully!", "success")
    return RedirectResponse(f"/checkout/confirmation/{order.order_number}", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/confirmation/{order_number}", response_class=HTMLResponse)
def order_confirmation(
    order_number: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.order_number == order_number, Order.user_id == user.id)
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order confirmation not found.")
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": f"Order Confirmed {order.order_number} — Cart Pulse",
            "order": order,
        },
    )
    return templates.TemplateResponse(request, "checkout/confirmation.html", ctx)
