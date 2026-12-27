"""Authentication, customer profile, and saved shipping address routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Address, User
from app.security import (
    USER_SESSION_KEY,
    get_current_user,
    get_optional_user,
    is_safe_next_url,
    verify_csrf_token,
)
from app.services.auth_service import (
    authenticate_user,
    change_password,
    create_address,
    register_customer,
    update_profile,
)
from app.services.cart_service import merge_guest_cart_into_user
from app.services.flash import add_flash
from app.templating import build_context, templates

router = APIRouter(tags=["auth"])


@router.get("/register", response_class=HTMLResponse)
def register_form(
    request: Request,
    next: str = Query(default="/"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    if user:
        return RedirectResponse(is_safe_next_url(next, "/account"), status_code=status.HTTP_303_SEE_OTHER)
    ctx = build_context(
        request,
        db=db,
        user=None,
        extra={"page_title": "Create Account — Cart Pulse", "next_url": is_safe_next_url(next, "/"), "form_data": {}},
    )
    return templates.TemplateResponse(request, "auth/register.html", ctx)


@router.post("/register")
def register_submit(
    request: Request,
    csrf_token: str = Form(...),
    full_name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(default=""),
    password: str = Form(...),
    confirm_password: str = Form(...),
    next: str = Form(default="/"),
    db: Session = Depends(get_db),
):
    verify_csrf_token(request, csrf_token)
    safe_next = is_safe_next_url(next, "/")
    try:
        new_user = register_customer(
            db,
            full_name=full_name,
            email=email,
            phone=phone,
            password=password,
            confirm_password=confirm_password,
        )
    except ValueError as exc:
        ctx = build_context(
            request,
            db=db,
            user=None,
            extra={
                "page_title": "Create Account — Cart Pulse",
                "next_url": safe_next,
                "error_message": str(exc),
                "form_data": {"full_name": full_name, "email": email, "phone": phone},
            },
        )
        return templates.TemplateResponse(request, "auth/register.html", ctx, status_code=status.HTTP_400_BAD_REQUEST)

    # Start authenticated session & merge any guest cart
    request.session[USER_SESSION_KEY] = new_user.id
    merge_guest_cart_into_user(db, request, new_user)
    add_flash(request, f"Welcome to Cart Pulse, {new_user.full_name}!", "success")
    return RedirectResponse(safe_next, status_code=status.HTTP_303_SEE_OTHER)


@router.get("/login", response_class=HTMLResponse)
def login_form(
    request: Request,
    next: str = Query(default="/"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    if user:
        dest = "/admin" if user.is_admin and next.startswith("/admin") else is_safe_next_url(next, "/account")
        return RedirectResponse(dest, status_code=status.HTTP_303_SEE_OTHER)
    ctx = build_context(
        request,
        db=db,
        user=None,
        extra={"page_title": "Log In — Cart Pulse", "next_url": is_safe_next_url(next, "/"), "email_value": ""},
    )
    return templates.TemplateResponse(request, "auth/login.html", ctx)


@router.post("/login")
def login_submit(
    request: Request,
    csrf_token: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    next: str = Form(default="/"),
    db: Session = Depends(get_db),
):
    verify_csrf_token(request, csrf_token)
    safe_next = is_safe_next_url(next, "/")
    user = authenticate_user(db, email=email, password=password)
    if not user:
        ctx = build_context(
            request,
            db=db,
            user=None,
            extra={
                "page_title": "Log In — Cart Pulse",
                "next_url": safe_next,
                "email_value": email,
                "error_message": "Invalid email or password. Please check your credentials and try again.",
            },
        )
        return templates.TemplateResponse(request, "auth/login.html", ctx, status_code=status.HTTP_401_UNAUTHORIZED)

    # Rotate CSRF token on privilege change & bind user session
    request.session[USER_SESSION_KEY] = user.id
    merge_guest_cart_into_user(db, request, user)
    add_flash(request, f"Welcome back, {user.full_name}!", "success")
    if user.is_admin and safe_next == "/":
        return RedirectResponse("/admin", status_code=status.HTTP_303_SEE_OTHER)
    return RedirectResponse(safe_next, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(...),
):
    verify_csrf_token(request, csrf_token)
    request.session.clear()
    add_flash(request, "You have been logged out safely.", "info")
    return RedirectResponse("/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/account", response_class=HTMLResponse)
def account_profile(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": "My Profile — Cart Pulse",
            "active_account_tab": "profile",
        },
    )
    return templates.TemplateResponse(request, "account/profile.html", ctx)


@router.post("/account/profile")
def update_profile_submit(
    request: Request,
    csrf_token: str = Form(...),
    full_name: str = Form(...),
    phone: str = Form(default=""),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    try:
        update_profile(db, user, full_name=full_name, phone=phone)
        add_flash(request, "Profile updated successfully.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/account", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/account/password")
def change_password_submit(
    request: Request,
    csrf_token: str = Form(...),
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    try:
        change_password(db, user, current_password, new_password, confirm_password)
        add_flash(request, "Password changed successfully.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/account", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/account/addresses", response_class=HTMLResponse)
def addresses_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    addresses = list(
        db.scalars(
            select(Address)
            .where(Address.user_id == user.id)
            .order_by(Address.is_default.desc(), Address.id.desc())
        ).all()
    )
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": "Saved Addresses — Cart Pulse",
            "active_account_tab": "addresses",
            "addresses": addresses,
        },
    )
    return templates.TemplateResponse(request, "account/addresses.html", ctx)


@router.post("/account/addresses")
def add_address_submit(
    request: Request,
    csrf_token: str = Form(...),
    label: str = Form(default="Home"),
    recipient_name: str = Form(...),
    phone: str = Form(...),
    line1: str = Form(...),
    line2: str = Form(default=""),
    city: str = Form(...),
    state: str = Form(...),
    pincode: str = Form(...),
    is_default: str = Form(default=""),
    next: str = Form(default="/account/addresses"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    safe_next = is_safe_next_url(next, "/account/addresses")
    try:
        create_address(
            db,
            user,
            label=label,
            recipient_name=recipient_name,
            phone=phone,
            line1=line1,
            line2=line2,
            city=city,
            state=state,
            pincode=pincode,
            is_default=is_default in ("1", "true", "on"),
        )
        add_flash(request, "Shipping address saved.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(safe_next, status_code=status.HTTP_303_SEE_OTHER)


@router.post("/account/addresses/{address_id}/default")
def set_default_address(
    address_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    addr = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if not addr:
        raise HTTPException(status_code=404, detail="Address not found.")
    db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
    addr.is_default = True
    db.commit()
    add_flash(request, "Default address updated.", "success")
    return RedirectResponse("/account/addresses", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/account/addresses/{address_id}/delete")
def delete_address(
    address_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    verify_csrf_token(request, csrf_token)
    addr = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if not addr:
        raise HTTPException(status_code=404, detail="Address not found.")
    was_default = addr.is_default
    db.delete(addr)
    db.flush()
    if was_default:
        replacement = db.scalar(
            select(Address).where(Address.user_id == user.id).order_by(Address.id.desc()).limit(1)
        )
        if replacement:
            replacement.is_default = True
    db.commit()
    add_flash(request, "Address removed.", "info")
    return RedirectResponse("/account/addresses", status_code=status.HTTP_303_SEE_OTHER)
