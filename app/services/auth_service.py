"""Authentication, registration, and address management services."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Address, User
from app.schemas.forms import normalize_email, validate_password, validate_phone, validate_pincode
from app.security import hash_password, verify_password


def register_customer(
    db: Session,
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    phone: str = "",
) -> User:
    """Create a new customer account (always role='customer')."""
    clean_name = (full_name or "").strip()
    if len(clean_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    if len(clean_name) > 120:
        raise ValueError("Full name is too long.")

    clean_email = normalize_email(email)
    validate_password(password)
    if password != confirm_password:
        raise ValueError("Passwords do not match.")

    clean_phone = validate_phone(phone, required=False) or None

    existing = db.scalar(select(User).where(User.email == clean_email))
    if existing:
        raise ValueError("An account with this email already exists. Please log in instead.")

    user = User(
        full_name=clean_name,
        email=clean_email,
        phone=clean_phone,
        password_hash=hash_password(password),
        role="customer",  # Never trust user-supplied roles
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    """Verify user credentials and return the active User or None."""
    try:
        clean_email = normalize_email(email)
    except ValueError:
        return None

    user = db.scalar(select(User).where(User.email == clean_email))
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def update_profile(db: Session, user: User, full_name: str, phone: str) -> User:
    clean_name = (full_name or "").strip()
    if len(clean_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    clean_phone = validate_phone(phone, required=False) or None
    user.full_name = clean_name
    user.phone = clean_phone
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str, confirm_password: str) -> None:
    if not verify_password(current_password, user.password_hash):
        raise ValueError("Your current password is incorrect.")
    validate_password(new_password)
    if new_password != confirm_password:
        raise ValueError("New passwords do not match.")
    user.password_hash = hash_password(new_password)
    db.commit()


def create_address(
    db: Session,
    user: User,
    *,
    label: str,
    recipient_name: str,
    phone: str,
    line1: str,
    line2: str = "",
    city: str,
    state: str,
    pincode: str,
    is_default: bool = False,
) -> Address:
    clean_label = (label or "Home").strip()[:40] or "Home"
    clean_name = (recipient_name or "").strip()
    if len(clean_name) < 2:
        raise ValueError("Recipient name is required.")
    clean_phone = validate_phone(phone, required=True)
    clean_line1 = (line1 or "").strip()
    if len(clean_line1) < 5:
        raise ValueError("Please enter a complete street address.")
    clean_city = (city or "").strip()
    clean_state = (state or "").strip()
    if not clean_city or not clean_state:
        raise ValueError("City and state are required.")
    clean_pin = validate_pincode(pincode)

    has_any = db.scalar(select(Address.id).where(Address.user_id == user.id).limit(1)) is not None
    make_default = bool(is_default) or not has_any

    if make_default:
        db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))

    addr = Address(
        user_id=user.id,
        label=clean_label,
        recipient_name=clean_name,
        phone=clean_phone,
        line1=clean_line1,
        line2=(line2 or "").strip() or None,
        city=clean_city,
        state=clean_state,
        pincode=clean_pin,
        country="India",
        is_default=make_default,
    )
    db.add(addr)
    db.commit()
    db.refresh(addr)
    return addr
