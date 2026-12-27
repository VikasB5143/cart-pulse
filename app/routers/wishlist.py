"""Wishlist management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.database import get_db
from app.models import Product, User, WishlistItem
from app.security import get_current_user, get_optional_user, is_safe_next_url, verify_csrf_token
from app.services.flash import add_flash
from app.templating import build_context, templates

router = APIRouter(tags=["wishlist"])


@router.get("/account/wishlist", response_class=HTMLResponse)
def wishlist_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items = list(
        db.scalars(
            select(WishlistItem)
            .options(
                joinedload(WishlistItem.product).selectinload(Product.images),
                joinedload(WishlistItem.product).joinedload(Product.category),
            )
            .where(WishlistItem.user_id == user.id)
            .order_by(WishlistItem.created_at.desc())
        ).all()
    )
    ctx = build_context(
        request,
        db=db,
        user=user,
        extra={
            "page_title": "My Wishlist — Cart Pulse",
            "active_account_tab": "wishlist",
            "wishlist_items": items,
        },
    )
    return templates.TemplateResponse(request, "account/wishlist.html", ctx)


@router.post("/wishlist/toggle/{product_id}")
def toggle_wishlist(
    product_id: int,
    request: Request,
    csrf_token: str = Form(...),
    next: str = Form(default="/"),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    verify_csrf_token(request, csrf_token)
    wants_json = "application/json" in request.headers.get("accept", "")

    if not user:
        if wants_json:
            return JSONResponse(
                {"ok": False, "redirect": f"/login?next={is_safe_next_url(next, '/')}"},
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        add_flash(request, "Please log in to save items to your wishlist.", "info")
        return RedirectResponse(
            f"/login?next={is_safe_next_url(next, '/')}", status_code=status.HTTP_303_SEE_OTHER
        )

    product = db.get(Product, product_id)
    if not product or not product.is_active:
        if wants_json:
            return JSONResponse({"ok": False, "message": "Product unavailable"}, status_code=404)
        add_flash(request, "Product is no longer available.", "error")
        return RedirectResponse(is_safe_next_url(next, "/"), status_code=status.HTTP_303_SEE_OTHER)

    existing = db.scalar(
        select(WishlistItem).where(
            WishlistItem.user_id == user.id, WishlistItem.product_id == product.id
        )
    )
    if existing:
        db.delete(existing)
        db.commit()
        saved = False
        msg = f"Removed {product.name} from wishlist."
    else:
        db.add(WishlistItem(user_id=user.id, product_id=product.id))
        db.commit()
        saved = True
        msg = f"Saved {product.name} to wishlist."

    if wants_json:
        count = len(
            db.scalars(select(WishlistItem.id).where(WishlistItem.user_id == user.id)).all()
        )
        return JSONResponse({"ok": True, "saved": saved, "wishlist_count": count, "message": msg})

    add_flash(request, msg, "success" if saved else "info")
    return RedirectResponse(is_safe_next_url(next, "/account/wishlist"), status_code=status.HTTP_303_SEE_OTHER)
