"""Category, Product, ProductImage, Review, PromoBanner, and ContactMessage models."""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class Category(Base, TimestampMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(Base, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("price_paise >= 0", name="ck_products_price_non_negative"),
        CheckConstraint(
            "compare_at_price_paise IS NULL OR compare_at_price_paise >= price_paise",
            name="ck_products_compare_gte_price",
        ),
        CheckConstraint("stock_quantity >= 0", name="ck_products_stock_non_negative"),
        Index("ix_products_cat_active_price", "category_id", "is_active", "price_paise"),
        Index("ix_products_featured_active", "is_featured", "is_active"),
        Index("ix_products_bestseller_active", "is_bestseller", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    sku: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    brand: Mapped[str] = mapped_column(String(80), default="Cart Pulse Select", nullable=False)
    short_description: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    specs_text: Mapped[str] = mapped_column(Text, default="", nullable=False)  # Key: Value per line

    # Monetary values stored as integer paise (₹1 = 100 paise)
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    compare_at_price_paise: Mapped[int | None] = mapped_column(Integer, nullable=True)

    stock_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_bestseller: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_new_arrival: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    rating_avg: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    rating_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sold_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped["Category"] = relationship(back_populates="products")
    images: Mapped[list["ProductImage"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="ProductImage.is_primary.desc(), ProductImage.sort_order.asc(), ProductImage.id.asc()",
    )
    reviews: Mapped[list["Review"]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="Review.created_at.desc()",
    )

    @property
    def primary_image_url(self) -> str:
        if self.images:
            return self.images[0].image_url
        return "/static/images/placeholder-product.svg"

    @property
    def discount_percent(self) -> int:
        if self.compare_at_price_paise and self.compare_at_price_paise > self.price_paise:
            diff = self.compare_at_price_paise - self.price_paise
            return int(round((diff / self.compare_at_price_paise) * 100))
        return 0

    @property
    def is_in_stock(self) -> bool:
        return self.stock_quantity > 0 and self.is_active

    @property
    def parsed_specs(self) -> list[tuple[str, str]]:
        rows: list[tuple[str, str]] = []
        for raw_line in (self.specs_text or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if ":" in line:
                key, val = line.split(":", 1)
                rows.append((key.strip(), val.strip()))
            else:
                rows.append(("Detail", line))
        return rows


class ProductImage(Base, TimestampMixin):
    __tablename__ = "product_images"
    __table_args__ = (Index("ix_product_images_product_primary", "product_id", "is_primary"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    image_url: Mapped[str] = mapped_column(String(500), nullable=False)
    alt_text: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    product: Mapped["Product"] = relationship(back_populates="images")


class Review(Base, TimestampMixin):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
        UniqueConstraint("product_id", "user_id", name="uq_reviews_product_user"),
        Index("ix_reviews_product_created", "product_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_verified_purchase: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    product: Mapped["Product"] = relationship(back_populates="reviews")
    user: Mapped["User"] = relationship(back_populates="reviews")


class PromoBanner(Base, TimestampMixin):
    """Database-driven homepage promotional banners."""

    __tablename__ = "promo_banners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    eyebrow: Mapped[str] = mapped_column(String(80), default="Featured Drop", nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    subtitle: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    cta_label: Mapped[str] = mapped_column(String(60), default="Shop Now", nullable=False)
    cta_url: Mapped[str] = mapped_column(String(255), default="/products", nullable=False)
    secondary_cta_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    secondary_cta_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    slot: Mapped[str] = mapped_column(String(40), default="hero", nullable=False)  # hero | strip
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class ContactMessage(Base, TimestampMixin):
    """Stores customer inquiries submitted from the Contact page."""

    __tablename__ = "contact_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
