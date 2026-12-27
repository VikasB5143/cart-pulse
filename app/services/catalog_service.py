"""Catalog queries, search, filtering, pagination, and reviews."""

from __future__ import annotations

import math
from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Category, Order, OrderItem, Product, Review
from app.models.base import utcnow


@dataclass
class ProductQueryResult:
    items: list[Product]
    total: int
    page: int
    per_page: int
    total_pages: int


def get_active_categories(db: Session) -> list[Category]:
    return list(
        db.scalars(
            select(Category)
            .where(Category.is_active.is_(True))
            .order_by(Category.display_order.asc(), Category.name.asc())
        ).all()
    )


def get_homepage_sections(db: Session) -> dict[str, list[Product]]:
    base_opts = (selectinload(Product.images), joinedload(Product.category))

    featured = list(
        db.scalars(
            select(Product)
            .options(*base_opts)
            .where(Product.is_active.is_(True), Product.is_featured.is_(True))
            .order_by(Product.rating_avg.desc(), Product.id.asc())
            .limit(8)
        ).all()
    )
    bestsellers = list(
        db.scalars(
            select(Product)
            .options(*base_opts)
            .where(Product.is_active.is_(True), Product.is_bestseller.is_(True))
            .order_by(Product.sold_count.desc(), Product.rating_avg.desc())
            .limit(8)
        ).all()
    )
    new_arrivals = list(
        db.scalars(
            select(Product)
            .options(*base_opts)
            .where(Product.is_active.is_(True), Product.is_new_arrival.is_(True))
            .order_by(Product.created_at.desc(), Product.id.desc())
            .limit(8)
        ).all()
    )
    deals = list(
        db.scalars(
            select(Product)
            .options(*base_opts)
            .where(
                Product.is_active.is_(True),
                Product.compare_at_price_paise.is_not(None),
                Product.compare_at_price_paise > Product.price_paise,
            )
            .order_by(
                ((Product.compare_at_price_paise - Product.price_paise) * 100 / Product.compare_at_price_paise).desc()
            )
            .limit(8)
        ).all()
    )
    return {
        "featured": featured,
        "bestsellers": bestsellers,
        "new_arrivals": new_arrivals,
        "deals": deals,
    }


def search_products(
    db: Session,
    *,
    q: str | None = None,
    category_slug: str | None = None,
    min_price_paise: int | None = None,
    max_price_paise: int | None = None,
    min_rating: float | None = None,
    in_stock_only: bool = False,
    deals_only: bool = False,
    tag: str | None = None,
    sort: str = "popular",
    page: int = 1,
    per_page: int = 12,
) -> ProductQueryResult:
    filters = [Product.is_active.is_(True)]

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        filters.append(
            or_(
                Product.name.ilike(pattern),
                Product.brand.ilike(pattern),
                Product.short_description.ilike(pattern),
                Product.description.ilike(pattern),
                Product.sku.ilike(pattern),
            )
        )

    if category_slug and category_slug.strip():
        cat = db.scalar(select(Category).where(Category.slug == category_slug.strip()))
        if cat:
            filters.append(Product.category_id == cat.id)
        else:
            return ProductQueryResult(items=[], total=0, page=1, per_page=per_page, total_pages=1)

    if min_price_paise is not None:
        filters.append(Product.price_paise >= min_price_paise)
    if max_price_paise is not None:
        filters.append(Product.price_paise <= max_price_paise)
    if min_rating is not None and min_rating > 0:
        filters.append(Product.rating_avg >= min_rating)
    if in_stock_only:
        filters.append(Product.stock_quantity > 0)
    if deals_only:
        filters.append(
            and_(
                Product.compare_at_price_paise.is_not(None),
                Product.compare_at_price_paise > Product.price_paise,
            )
        )
    if tag == "featured":
        filters.append(Product.is_featured.is_(True))
    elif tag == "bestsellers":
        filters.append(Product.is_bestseller.is_(True))
    elif tag == "new":
        filters.append(Product.is_new_arrival.is_(True))

    count_stmt = select(func.count(Product.id)).where(*filters)
    total = int(db.scalar(count_stmt) or 0)
    total_pages = max(1, math.ceil(total / per_page))
    safe_page = max(1, min(page, total_pages))

    order_clauses = {
        "price_asc": (Product.price_paise.asc(), Product.id.asc()),
        "price_desc": (Product.price_paise.desc(), Product.id.asc()),
        "rating": (Product.rating_avg.desc(), Product.rating_count.desc(), Product.id.asc()),
        "newest": (Product.created_at.desc(), Product.id.desc()),
        "popular": (Product.sold_count.desc(), Product.rating_avg.desc(), Product.id.asc()),
    }.get(sort, (Product.sold_count.desc(), Product.rating_avg.desc(), Product.id.asc()))

    stmt = (
        select(Product)
        .options(selectinload(Product.images), joinedload(Product.category))
        .where(*filters)
        .order_by(*order_clauses)
        .offset((safe_page - 1) * per_page)
        .limit(per_page)
    )
    items = list(db.scalars(stmt).all())

    return ProductQueryResult(
        items=items,
        total=total,
        page=safe_page,
        per_page=per_page,
        total_pages=total_pages,
    )


def get_product_by_slug(db: Session, slug: str, include_inactive: bool = False) -> Product | None:
    stmt = (
        select(Product)
        .options(
            selectinload(Product.images),
            joinedload(Product.category),
            selectinload(Product.reviews).joinedload(Review.user),
        )
        .where(Product.slug == slug)
    )
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    return db.scalar(stmt)


def get_related_products(db: Session, product: Product, limit: int = 4) -> list[Product]:
    return list(
        db.scalars(
            select(Product)
            .options(selectinload(Product.images), joinedload(Product.category))
            .where(
                Product.category_id == product.category_id,
                Product.id != product.id,
                Product.is_active.is_(True),
            )
            .order_by(Product.sold_count.desc(), Product.rating_avg.desc())
            .limit(limit)
        ).all()
    )


def upsert_review(
    db: Session,
    product: Product,
    user_id: int,
    rating: int,
    title: str,
    comment: str,
) -> Review:
    if rating < 1 or rating > 5:
        raise ValueError("Rating must be between 1 and 5 stars.")
    clean_title = (title or "").strip()[:120]
    clean_comment = (comment or "").strip()[:1500]
    if len(clean_comment) < 5:
        raise ValueError("Please write a short review (at least 5 characters).")

    has_purchased = (
        db.scalar(
            select(OrderItem.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(
                Order.user_id == user_id,
                OrderItem.product_id == product.id,
                Order.status != "Cancelled",
            )
            .limit(1)
        )
        is not None
    )

    existing = db.scalar(
        select(Review).where(Review.product_id == product.id, Review.user_id == user_id)
    )
    if existing:
        existing.rating = rating
        existing.title = clean_title
        existing.comment = clean_comment
        existing.is_verified_purchase = existing.is_verified_purchase or has_purchased
        existing.updated_at = utcnow()
        review = existing
    else:
        review = Review(
            product_id=product.id,
            user_id=user_id,
            rating=rating,
            title=clean_title,
            comment=clean_comment,
            is_verified_purchase=has_purchased,
        )
        db.add(review)

    db.flush()
    recompute_product_rating(db, product)
    db.commit()
    db.refresh(review)
    return review


def recompute_product_rating(db: Session, product: Product) -> None:
    avg_val, count_val = db.execute(
        select(func.coalesce(func.avg(Review.rating), 0.0), func.count(Review.id)).where(
            Review.product_id == product.id
        )
    ).one()
    product.rating_avg = round(float(avg_val or 0.0), 2)
    product.rating_count = int(count_val or 0)
