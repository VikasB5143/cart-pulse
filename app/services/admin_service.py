"""Admin analytics, dashboard metrics, and chart series."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import Order, Product, User


def get_dashboard_metrics(db: Session) -> dict:
    settings = get_settings()
    total_orders = int(db.scalar(select(func.count(Order.id))) or 0)
    total_customers = int(
        db.scalar(select(func.count(User.id)).where(User.role == "customer")) or 0
    )
    total_products = int(db.scalar(select(func.count(Product.id))) or 0)
    active_products = int(
        db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True))) or 0
    )
    low_stock_count = int(
        db.scalar(
            select(func.count(Product.id)).where(
                Product.is_active.is_(True),
                Product.stock_quantity <= settings.LOW_STOCK_THRESHOLD,
            )
        )
        or 0
    )
    total_sales_paise = int(
        db.scalar(
            select(func.coalesce(func.sum(Order.total_paise), 0)).where(
                Order.status != "Cancelled"
            )
        )
        or 0
    )
    pending_orders = int(
        db.scalar(
            select(func.count(Order.id)).where(
                Order.status.in_(("Placed", "Confirmed", "Packed"))
            )
        )
        or 0
    )

    recent_orders = list(
        db.scalars(
            select(Order)
            .options(joinedload(Order.user))
            .order_by(Order.created_at.desc())
            .limit(6)
        ).all()
    )

    low_stock_products = list(
        db.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(
                Product.is_active.is_(True),
                Product.stock_quantity <= settings.LOW_STOCK_THRESHOLD,
            )
            .order_by(Product.stock_quantity.asc(), Product.name.asc())
            .limit(6)
        ).all()
    )

    # Last 14 days sales chart series based on real orders
    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    sales_by_day = {d: 0 for d in days}
    orders_by_day = {d: 0 for d in days}

    cutoff = datetime.combine(days[0], datetime.min.time(), tzinfo=timezone.utc)
    recent_non_cancelled = db.scalars(
        select(Order).where(Order.created_at >= cutoff, Order.status != "Cancelled")
    ).all()
    for ord_obj in recent_non_cancelled:
        d = ord_obj.created_at.date()
        if d in sales_by_day:
            sales_by_day[d] += ord_obj.total_paise
            orders_by_day[d] += 1

    chart_labels = [d.strftime("%d %b") for d in days]
    chart_sales_rupees = [round(sales_by_day[d] / 100, 2) for d in days]
    chart_orders_count = [orders_by_day[d] for d in days]

    # Status breakdown
    status_rows = db.execute(
        select(Order.status, func.count(Order.id)).group_by(Order.status)
    ).all()
    status_breakdown = {row[0]: int(row[1]) for row in status_rows}

    return {
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "total_customers": total_customers,
        "total_products": total_products,
        "active_products": active_products,
        "low_stock_count": low_stock_count,
        "total_sales_paise": total_sales_paise,
        "recent_orders": recent_orders,
        "low_stock_products": low_stock_products,
        "chart_labels": chart_labels,
        "chart_sales_rupees": chart_sales_rupees,
        "chart_orders_count": chart_orders_count,
        "status_breakdown": status_breakdown,
    }
