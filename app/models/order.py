"""Order and OrderItem ORM models with immutable price/name snapshots."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

ORDER_STATUSES = (
    "Placed",
    "Confirmed",
    "Packed",
    "Shipped",
    "Delivered",
    "Cancelled",
)

CANCELLABLE_STATUSES = ("Placed", "Confirmed", "Packed")

ALLOWED_STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "Placed": ("Confirmed", "Cancelled"),
    "Confirmed": ("Packed", "Cancelled"),
    "Packed": ("Shipped", "Cancelled"),
    "Shipped": ("Delivered",),
    "Delivered": (),
    "Cancelled": (),
}


class Order(Base, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('Placed', 'Confirmed', 'Packed', 'Shipped', 'Delivered', 'Cancelled')",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "payment_method IN ('cod', 'simulated_online')",
            name="ck_orders_payment_method",
        ),
        CheckConstraint(
            "payment_status IN ('pending', 'paid_simulated', 'refunded', 'failed')",
            name="ck_orders_payment_status",
        ),
        CheckConstraint("total_paise >= 0", name="ck_orders_total_non_negative"),
        Index("ix_orders_user_created", "user_id", "created_at"),
        Index("ix_orders_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_number: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True)

    status: Mapped[str] = mapped_column(String(20), default="Placed", nullable=False)
    payment_method: Mapped[str] = mapped_column(String(30), default="cod", nullable=False)
    payment_status: Mapped[str] = mapped_column(String(30), default="pending", nullable=False)
    payment_reference: Mapped[str | None] = mapped_column(String(80), nullable=True)

    # Monetary snapshots in integer paise
    subtotal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    shipping_paise: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    coupon_code: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # Shipping address snapshot
    shipping_name: Mapped[str] = mapped_column(String(120), nullable=False)
    shipping_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    shipping_line1: Mapped[str] = mapped_column(String(200), nullable=False)
    shipping_line2: Mapped[str | None] = mapped_column(String(200), nullable=True)
    shipping_city: Mapped[str] = mapped_column(String(80), nullable=False)
    shipping_state: Mapped[str] = mapped_column(String(80), nullable=False)
    shipping_pincode: Mapped[str] = mapped_column(String(12), nullable=False)
    shipping_country: Mapped[str] = mapped_column(String(60), default="India", nullable=False)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    stock_restored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id.asc()"
    )

    @property
    def is_cancellable(self) -> bool:
        return self.status in CANCELLABLE_STATUSES

    @property
    def formatted_address(self) -> str:
        parts = [self.shipping_line1]
        if self.shipping_line2:
            parts.append(self.shipping_line2)
        parts.extend([self.shipping_city, f"{self.shipping_state} - {self.shipping_pincode}", self.shipping_country])
        return ", ".join(parts)

    @property
    def payment_method_label(self) -> str:
        if self.payment_method == "simulated_online":
            return "Simulated Online Payment (Demo)"
        return "Cash on Delivery"

    @property
    def payment_status_label(self) -> str:
        labels = {
            "pending": "Pending",
            "paid_simulated": "Paid (Simulated)",
            "refunded": "Refunded (Simulated)",
            "failed": "Failed",
        }
        return labels.get(self.payment_status, self.payment_status.title())


class OrderItem(Base, TimestampMixin):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_qty_positive"),
        CheckConstraint("unit_price_paise >= 0", name="ck_order_items_unit_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int | None] = mapped_column(
        ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_name: Mapped[str] = mapped_column(String(180), nullable=False)
    product_sku: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    product_image_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_paise: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
    product: Mapped["Product | None"] = relationship()
