"""Customer order history, detail, and cancellation routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import Order, User
from app.security import get_current_user, verify_csrf_token
from app.services.flash import add_flash
from app.services.order_service import cancel_order_by_customer
from app.templating import build_context, templates

router = APIRouter(prefix="/account/orders", tags=["orders"])


@router.get("", response_class=HTMLResponse)
def order_history(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
        ).all()
    )
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": "My Orders — Cart Pulse",
            "active_account_tab": "orders",
            "orders": orders,
        },
    )
    return templates.TemplateResponse(request, "account/orders.html", ctx)


@router.get("/{order_number}", response_class=HTMLResponse)
def order_detail(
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
        raise HTTPException(status_code=404, detail="Order not found.")
    steps = ["Placed", "Confirmed", "Packed", "Shipped", "Delivered"]
    current_step_index = steps.index(order.status) if order.status in steps else -1
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": f"Order {order.order_number} — Cart Pulse",
            "active_account_tab": "orders",
            "order": order,
            "tracking_steps": steps,
            "current_step_index": current_step_index,
        },
    )
    return templates.TemplateResponse(request, "account/order_detail.html", ctx)


@router.post("/{order_number}/cancel")
def cancel_order(
    order_number: str,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    order = db.scalar(
        select(Order).where(Order.order_number == order_number, Order.user_id == user.id)
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    try:
        cancel_order_by_customer(db, order.id, user)
        add_flash(request, f"Order {order.order_number} has been cancelled and stock restored.", "info")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(f"/account/orders/{order.order_number}", status_code=status.HTTP_303_SEE_OTHER)
