"""Role-protected admin dashboard for products, categories, inventory, orders, coupons, customers."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import get_settings
from app.database import get_db
from app.models import (
    ALLOWED_STATUS_TRANSITIONS,
    ORDER_STATUSES,
    Category,
    Coupon,
    Order,
    Product,
    ProductImage,
    User,
)
from app.schemas.forms import parse_int, parse_rupees_to_paise, slugify
from app.security import require_admin, verify_csrf_token
from app.services.admin_service import get_dashboard_metrics
from app.services.flash import add_flash
from app.services.media_service import save_validated_image_upload, validate_image_url
from app.services.order_service import update_order_status_by_admin
from app.templating import build_context, templates

router = APIRouter(prefix="/admin", tags=["admin"])


def _unique_slug(db: Session, model, base_text: str, exclude_id: int | None = None) -> str:
    candidate = slugify(base_text)
    suffix = 1
    while True:
        stmt = select(model.id).where(model.slug == candidate)
        if exclude_id is not None:
            stmt = stmt.where(model.id != exclude_id)
        if not db.scalar(stmt):
            return candidate
        suffix += 1
        candidate = f"{slugify(base_text)}-{suffix}"


@router.get("", response_class=HTMLResponse)
def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    metrics = get_dashboard_metrics(db)
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Admin Dashboard — Cart Pulse",
            "active_admin_nav": "dashboard",
            **metrics,
        },
    )
    return templates.TemplateResponse(request, "admin/dashboard.html", ctx)


# ---------------------- Products ----------------------

@router.get("/products", response_class=HTMLResponse)
def admin_products(
    request: Request,
    q: str = Query(default=""),
    category: str = Query(default=""),
    status_filter: str = Query(default=""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = (
        select(Product)
        .options(joinedload(Product.category), selectinload(Product.images))
        .order_by(Product.id.desc())
    )
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(Product.name.ilike(pat) | Product.sku.ilike(pat) | Product.brand.ilike(pat))
    if category.strip():
        cat = db.scalar(select(Category).where(Category.slug == category.strip()))
        if cat:
            stmt = stmt.where(Product.category_id == cat.id)
    if status_filter == "active":
        stmt = stmt.where(Product.is_active.is_(True))
    elif status_filter == "inactive":
        stmt = stmt.where(Product.is_active.is_(False))
    elif status_filter == "low_stock":
        stmt = stmt.where(Product.stock_quantity <= get_settings().LOW_STOCK_THRESHOLD)

    products = list(db.scalars(stmt).all())
    categories = list(db.scalars(select(Category).order_by(Category.name.asc())).all())
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Manage Products — Admin",
            "active_admin_nav": "products",
            "products": products,
            "categories": categories,
            "q": q,
            "category_filter": category,
            "status_filter": status_filter,
        },
    )
    return templates.TemplateResponse(request, "admin/products.html", ctx)


@router.get("/products/new", response_class=HTMLResponse)
def admin_product_new(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    categories = list(db.scalars(select(Category).order_by(Category.display_order.asc(), Category.name.asc())).all())
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Add Product — Admin",
            "active_admin_nav": "products",
            "categories": categories,
            "product": None,
        },
    )
    return templates.TemplateResponse(request, "admin/product_form.html", ctx)


@router.post("/products/new")
async def admin_product_create(
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    sku: str = Form(...),
    brand: str = Form(default="Cart Pulse Select"),
    category_id: str = Form(...),
    price_rupees: str = Form(...),
    compare_at_rupees: str = Form(default=""),
    stock_quantity: str = Form(...),
    short_description: str = Form(default=""),
    description: str = Form(default=""),
    specs_text: str = Form(default=""),
    image_url: str = Form(default=""),
    image_file: UploadFile | None = File(default=None),
    is_active: str = Form(default=""),
    is_featured: str = Form(default=""),
    is_bestseller: str = Form(default=""),
    is_new_arrival: str = Form(default=""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    try:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise ValueError("Product name is required.")
        clean_sku = sku.strip().upper()
        if not clean_sku:
            raise ValueError("SKU is required.")
        if db.scalar(select(Product.id).where(Product.sku == clean_sku)):
            raise ValueError(f"SKU '{clean_sku}' already exists.")

        cat_id = parse_int(category_id, "Category", minimum=1)
        if not db.get(Category, cat_id):
            raise ValueError("Please select a valid category.")

        price_paise = parse_rupees_to_paise(price_rupees, "Price")
        compare_paise = parse_rupees_to_paise(compare_at_rupees, "Original MRP", allow_blank=True)
        if compare_paise is not None and compare_paise < price_paise:
            raise ValueError("Original MRP must be greater than or equal to the selling price.")
        stock_qty = parse_int(stock_quantity, "Stock quantity", minimum=0)

        resolved_image_url = None
        if image_file and image_file.filename:
            resolved_image_url = await save_validated_image_upload(image_file)
        elif image_url.strip():
            resolved_image_url = validate_image_url(image_url)

        product = Product(
            category_id=cat_id,
            name=clean_name,
            slug=_unique_slug(db, Product, clean_name),
            sku=clean_sku,
            brand=(brand or "Cart Pulse Select").strip()[:80],
            short_description=short_description.strip()[:320],
            description=description.strip(),
            specs_text=specs_text.strip(),
            price_paise=price_paise,
            compare_at_price_paise=compare_paise,
            stock_quantity=stock_qty,
            is_active=is_active in ("1", "true", "on"),
            is_featured=is_featured in ("1", "true", "on"),
            is_bestseller=is_bestseller in ("1", "true", "on"),
            is_new_arrival=is_new_arrival in ("1", "true", "on"),
        )
        db.add(product)
        db.flush()
        if resolved_image_url:
            db.add(ProductImage(product_id=product.id, image_url=resolved_image_url, alt_text=clean_name, is_primary=True, sort_order=0))
        db.commit()
        add_flash(request, f"Created product '{product.name}'.", "success")
        return RedirectResponse(f"/admin/products/{product.id}/edit", status_code=status.HTTP_303_SEE_OTHER)
    except ValueError as exc:
        add_flash(request, str(exc), "error")
        return RedirectResponse("/admin/products/new", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/products/{product_id}/edit", response_class=HTMLResponse)
def admin_product_edit(
    product_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    product = db.scalar(
        select(Product).options(selectinload(Product.images)).where(Product.id == product_id)
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    categories = list(db.scalars(select(Category).order_by(Category.display_order.asc(), Category.name.asc())).all())
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": f"Edit {product.name} — Admin",
            "active_admin_nav": "products",
            "categories": categories,
            "product": product,
        },
    )
    return templates.TemplateResponse(request, "admin/product_form.html", ctx)


@router.post("/products/{product_id}/edit")
async def admin_product_update(
    product_id: int,
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    sku: str = Form(...),
    brand: str = Form(default="Cart Pulse Select"),
    category_id: str = Form(...),
    price_rupees: str = Form(...),
    compare_at_rupees: str = Form(default=""),
    stock_quantity: str = Form(...),
    short_description: str = Form(default=""),
    description: str = Form(default=""),
    specs_text: str = Form(default=""),
    is_active: str = Form(default=""),
    is_featured: str = Form(default=""),
    is_bestseller: str = Form(default=""),
    is_new_arrival: str = Form(default=""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    try:
        clean_name = name.strip()
        clean_sku = sku.strip().upper()
        if db.scalar(select(Product.id).where(Product.sku == clean_sku, Product.id != product.id)):
            raise ValueError(f"SKU '{clean_sku}' is already used by another product.")
        cat_id = parse_int(category_id, "Category", minimum=1)
        if not db.get(Category, cat_id):
            raise ValueError("Invalid category.")
        price_paise = parse_rupees_to_paise(price_rupees, "Price")
        compare_paise = parse_rupees_to_paise(compare_at_rupees, "Original MRP", allow_blank=True)
        if compare_paise is not None and compare_paise < price_paise:
            raise ValueError("Original MRP must be greater than or equal to the selling price.")
        stock_qty = parse_int(stock_quantity, "Stock quantity", minimum=0)

        product.name = clean_name
        product.sku = clean_sku
        product.brand = (brand or "Cart Pulse Select").strip()[:80]
        product.category_id = cat_id
        product.price_paise = price_paise
        product.compare_at_price_paise = compare_paise
        product.stock_quantity = stock_qty
        product.short_description = short_description.strip()[:320]
        product.description = description.strip()
        product.specs_text = specs_text.strip()
        product.is_active = is_active in ("1", "true", "on")
        product.is_featured = is_featured in ("1", "true", "on")
        product.is_bestseller = is_bestseller in ("1", "true", "on")
        product.is_new_arrival = is_new_arrival in ("1", "true", "on")
        db.commit()
        add_flash(request, f"Updated '{product.name}'.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(f"/admin/products/{product_id}/edit", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/toggle")
def admin_product_toggle(
    product_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    product.is_active = not product.is_active
    db.commit()
    state = "activated" if product.is_active else "deactivated"
    add_flash(request, f"'{product.name}' has been {state}.", "info")
    return RedirectResponse("/admin/products", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/images")
async def admin_product_add_image(
    product_id: int,
    request: Request,
    csrf_token: str = Form(...),
    image_url: str = Form(default=""),
    alt_text: str = Form(default=""),
    is_primary: str = Form(default=""),
    image_file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    product = db.scalar(
        select(Product).options(selectinload(Product.images)).where(Product.id == product_id)
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    try:
        resolved = None
        if image_file and image_file.filename:
            resolved = await save_validated_image_upload(image_file)
        elif image_url.strip():
            resolved = validate_image_url(image_url)
        else:
            raise ValueError("Please upload an image file or provide an image URL.")

        make_primary = is_primary in ("1", "true", "on") or not product.images
        if make_primary:
            for existing in product.images:
                existing.is_primary = False
        db.add(
            ProductImage(
                product_id=product.id,
                image_url=resolved,
                alt_text=(alt_text or product.name).strip()[:200],
                is_primary=make_primary,
                sort_order=len(product.images),
            )
        )
        db.commit()
        add_flash(request, "Image added to product gallery.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(f"/admin/products/{product_id}/edit", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/products/{product_id}/images/{image_id}/delete")
def admin_product_delete_image(
    product_id: int,
    image_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    img = db.scalar(select(ProductImage).where(ProductImage.id == image_id, ProductImage.product_id == product_id))
    if not img:
        raise HTTPException(status_code=404, detail="Image not found.")
    was_primary = img.is_primary
    db.delete(img)
    db.flush()
    if was_primary:
        nxt = db.scalar(select(ProductImage).where(ProductImage.product_id == product_id).order_by(ProductImage.id.asc()).limit(1))
        if nxt:
            nxt.is_primary = True
    db.commit()
    add_flash(request, "Product image removed.", "info")
    return RedirectResponse(f"/admin/products/{product_id}/edit", status_code=status.HTTP_303_SEE_OTHER)


# ---------------------- Categories ----------------------

@router.get("/categories", response_class=HTMLResponse)
def admin_categories(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = db.execute(
        select(Category, func.count(Product.id))
        .outerjoin(Product, Product.category_id == Category.id)
        .group_by(Category.id)
        .order_by(Category.display_order.asc(), Category.name.asc())
    ).all()
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Manage Categories — Admin",
            "active_admin_nav": "categories",
            "category_rows": rows,
        },
    )
    return templates.TemplateResponse(request, "admin/categories.html", ctx)


@router.post("/categories")
def admin_category_create(
    request: Request,
    csrf_token: str = Form(...),
    name: str = Form(...),
    description: str = Form(default=""),
    image_url: str = Form(default=""),
    display_order: str = Form(default="0"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    try:
        clean_name = name.strip()
        if len(clean_name) < 2:
            raise ValueError("Category name is required.")
        if db.scalar(select(Category.id).where(Category.name == clean_name)):
            raise ValueError("A category with this name already exists.")
        order_val = parse_int(display_order, "Display order", default=0, minimum=0)
        img_url = validate_image_url(image_url) if image_url.strip() else None
        db.add(
            Category(
                name=clean_name[:100],
                slug=_unique_slug(db, Category, clean_name),
                description=description.strip() or None,
                image_url=img_url,
                display_order=order_val,
                is_active=True,
            )
        )
        db.commit()
        add_flash(request, f"Category '{clean_name}' added.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/categories/{category_id}/toggle")
def admin_category_toggle(
    category_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    cat = db.get(Category, category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    cat.is_active = not cat.is_active
    db.commit()
    add_flash(request, f"Category '{cat.name}' {'activated' if cat.is_active else 'deactivated'}.", "info")
    return RedirectResponse("/admin/categories", status_code=status.HTTP_303_SEE_OTHER)


# ---------------------- Inventory ----------------------

@router.get("/inventory", response_class=HTMLResponse)
def admin_inventory(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    products = list(
        db.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .order_by(Product.stock_quantity.asc(), Product.name.asc())
        ).all()
    )
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Inventory & Stock — Admin",
            "active_admin_nav": "inventory",
            "products": products,
        },
    )
    return templates.TemplateResponse(request, "admin/inventory.html", ctx)


@router.post("/inventory/{product_id}/update")
def admin_inventory_update(
    product_id: int,
    request: Request,
    csrf_token: str = Form(...),
    stock_quantity: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")
    try:
        qty = parse_int(stock_quantity, "Stock quantity", minimum=0)
        product.stock_quantity = qty
        db.commit()
        add_flash(request, f"Updated stock for {product.name} to {qty}.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/admin/inventory", status_code=status.HTTP_303_SEE_OTHER)


# ---------------------- Orders ----------------------

@router.get("/orders", response_class=HTMLResponse)
def admin_orders(
    request: Request,
    status_filter: str = Query(default=""),
    q: str = Query(default=""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = (
        select(Order)
        .options(joinedload(Order.user), selectinload(Order.items))
        .order_by(Order.created_at.desc())
    )
    if status_filter in ORDER_STATUSES:
        stmt = stmt.where(Order.status == status_filter)
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(Order.order_number.ilike(pat) | Order.shipping_name.ilike(pat))

    orders = list(db.scalars(stmt).all())
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Manage Orders — Admin",
            "active_admin_nav": "orders",
            "orders": orders,
            "order_statuses": ORDER_STATUSES,
            "status_filter": status_filter,
            "q": q,
        },
    )
    return templates.TemplateResponse(request, "admin/orders.html", ctx)


@router.get("/orders/{order_id}", response_class=HTMLResponse)
def admin_order_detail(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    order = db.scalar(
        select(Order)
        .options(joinedload(Order.user), selectinload(Order.items))
        .where(Order.id == order_id)
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")
    allowed_next = ALLOWED_STATUS_TRANSITIONS.get(order.status, ())
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": f"Order {order.order_number} — Admin",
            "active_admin_nav": "orders",
            "order": order,
            "allowed_next": allowed_next,
        },
    )
    return templates.TemplateResponse(request, "admin/order_detail.html", ctx)


@router.post("/orders/{order_id}/status")
def admin_order_status_update(
    order_id: int,
    request: Request,
    csrf_token: str = Form(...),
    new_status: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    try:
        order = update_order_status_by_admin(db, order_id, new_status)
        add_flash(request, f"Order {order.order_number} updated to '{order.status}'.", "success")
    except (ValueError, LookupError) as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse(f"/admin/orders/{order_id}", status_code=status.HTTP_303_SEE_OTHER)


# ---------------------- Coupons ----------------------

@router.get("/coupons", response_class=HTMLResponse)
def admin_coupons(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    coupons = list(db.scalars(select(Coupon).order_by(Coupon.id.desc())).all())
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Manage Coupons — Admin",
            "active_admin_nav": "coupons",
            "coupons": coupons,
        },
    )
    return templates.TemplateResponse(request, "admin/coupons.html", ctx)


@router.post("/coupons")
def admin_coupon_create(
    request: Request,
    csrf_token: str = Form(...),
    code: str = Form(...),
    description: str = Form(default=""),
    discount_type: str = Form(...),
    discount_value: str = Form(...),
    min_order_rupees: str = Form(default="0"),
    max_discount_rupees: str = Form(default=""),
    usage_limit: str = Form(default=""),
    valid_until: str = Form(default=""),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    try:
        clean_code = code.strip().upper()
        if len(clean_code) < 3 or " " in clean_code:
            raise ValueError("Coupon code must be at least 3 characters without spaces.")
        if db.scalar(select(Coupon.id).where(Coupon.code == clean_code)):
            raise ValueError(f"Coupon '{clean_code}' already exists.")
        if discount_type not in ("percent", "flat"):
            raise ValueError("Invalid discount type.")

        if discount_type == "percent":
            val = parse_int(discount_value, "Discount percentage", minimum=1)
            if val > 90:
                raise ValueError("Percentage discount cannot exceed 90%.")
        else:
            val = parse_rupees_to_paise(discount_value, "Flat discount")
            if not val or val <= 0:
                raise ValueError("Flat discount must be greater than ₹0.")

        min_order_paise = parse_rupees_to_paise(min_order_rupees or "0", "Minimum order") or 0
        max_disc_paise = parse_rupees_to_paise(max_discount_rupees, "Maximum discount", allow_blank=True)
        limit_val = parse_int(usage_limit, "Usage limit", minimum=1) if usage_limit.strip() else None

        valid_until_dt = None
        if valid_until.strip():
            valid_until_dt = datetime.fromisoformat(valid_until.strip()).replace(
                hour=23, minute=59, second=59, tzinfo=timezone.utc
            )

        db.add(
            Coupon(
                code=clean_code[:40],
                description=description.strip()[:200],
                discount_type=discount_type,
                discount_value=val,
                min_order_paise=min_order_paise,
                max_discount_paise=max_disc_paise,
                usage_limit=limit_val,
                valid_until=valid_until_dt,
                is_active=True,
            )
        )
        db.commit()
        add_flash(request, f"Coupon {clean_code} created.", "success")
    except ValueError as exc:
        add_flash(request, str(exc), "error")
    return RedirectResponse("/admin/coupons", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/coupons/{coupon_id}/toggle")
def admin_coupon_toggle(
    coupon_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    verify_csrf_token(request, csrf_token)
    coupon = db.get(Coupon, coupon_id)
    if not coupon:
        raise HTTPException(status_code=404, detail="Coupon not found.")
    coupon.is_active = not coupon.is_active
    db.commit()
    add_flash(request, f"Coupon {coupon.code} {'activated' if coupon.is_active else 'deactivated'}.", "info")
    return RedirectResponse("/admin/coupons", status_code=status.HTTP_303_SEE_OTHER)


# ---------------------- Customers (limited info) ----------------------

@router.get("/customers", response_class=HTMLResponse)
def admin_customers(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = db.execute(
        select(
            User.id,
            User.full_name,
            User.email,
            User.role,
            User.is_active,
            User.created_at,
            func.count(Order.id).label("order_count"),
            func.coalesce(func.sum(Order.total_paise), 0).label("spent_paise"),
        )
        .outerjoin(Order, (Order.user_id == User.id) & (Order.status != "Cancelled"))
        .group_by(User.id)
        .order_by(User.created_at.desc())
    ).all()
    ctx = build_context(
        request,
        db=db,
        user=admin,
        extra={
            "page_title": "Customers — Admin",
            "active_admin_nav": "customers",
            "customer_rows": rows,
        },
    )
    return templates.TemplateResponse(request, "admin/customers.html", ctx)
