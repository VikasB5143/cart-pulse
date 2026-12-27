"""Server-side validation helpers for HTML form submissions."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from email_validator import EmailNotValidError, validate_email

PHONE_RE = re.compile(r"^[0-9+\-\s()]{7,18}$")
PINCODE_RE = re.compile(r"^[1-9][0-9]{5}$")
SLUG_RE = re.compile(r"[^a-z0-9]+")


def normalize_email(raw: str) -> str:
    """Validate and normalize an email address (raises ValueError on invalid input)."""
    try:
        info = validate_email(raw.strip(), check_deliverability=False)
        return info.normalized.lower()
    except EmailNotValidError as exc:
        raise ValueError("Please enter a valid email address.") from exc


def validate_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        raise ValueError("Password must contain both letters and numbers.")
    return password


def validate_phone(raw: str, required: bool = True) -> str:
    val = (raw or "").strip()
    if not val:
        if required:
            raise ValueError("Phone number is required.")
        return ""
    if not PHONE_RE.match(val):
        raise ValueError("Please enter a valid phone number.")
    return val


def validate_pincode(raw: str) -> str:
    val = (raw or "").strip()
    if not PINCODE_RE.match(val):
        raise ValueError("Please enter a valid 6-digit Indian pincode.")
    return val


def parse_rupees_to_paise(raw: str | None, field_name: str = "Amount", allow_blank: bool = False) -> int | None:
    """Safely convert a rupee string (e.g. '1499.50') to exact integer paise."""
    if raw is None or raw.strip() == "":
        if allow_blank:
            return None
        raise ValueError(f"{field_name} is required.")
    cleaned = raw.strip().replace(",", "").replace("₹", "")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} must be a valid number.") from exc
    if dec < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    paise = int((dec * 100).to_integral_value())
    return paise


def slugify(text: str) -> str:
    """Generate a URL-friendly slug from text."""
    slug = SLUG_RE.sub("-", text.strip().lower()).strip("-")
    return slug or "item"


def parse_int(raw: str | None, field_name: str = "Value", default: int | None = None, minimum: int = 0) -> int:
    if raw is None or raw.strip() == "":
        if default is not None:
            return default
        raise ValueError(f"{field_name} is required.")
    try:
        val = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a whole number.") from exc
    if val < minimum:
        raise ValueError(f"{field_name} must be at least {minimum}.")
    return val
