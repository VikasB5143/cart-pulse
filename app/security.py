"""Password hashing, CSRF protection, session helpers, and authorization guards."""

from __future__ import annotations

import hmac
import secrets
from urllib.parse import urlparse

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

_hasher = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2)

CSRF_SESSION_KEY = "csrf_token"
USER_SESSION_KEY = "user_id"
GUEST_CART_SESSION_KEY = "guest_cart_key"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def get_or_create_csrf_token(request: Request) -> str:
    """Fetch existing CSRF token from session or generate a new one."""
    token = request.session.get(CSRF_SESSION_KEY)
    if not token or not isinstance(token, str):
        token = secrets.token_urlsafe(32)
        request.session[CSRF_SESSION_KEY] = token
    return token


def verify_csrf_token(request: Request, submitted_token: str | None) -> None:
    """Raise HTTP 403 if the submitted CSRF token does not match the session token."""
    expected = request.session.get(CSRF_SESSION_KEY)
    if not expected or not submitted_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing security token. Please refresh the page and try again.",
        )
    if not hmac.compare_digest(str(expected), str(submitted_token)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Security token mismatch. Please refresh the page and try again.",
        )


def is_safe_next_url(url: str | None, fallback: str = "/") -> str:
    """Allow only relative internal redirect paths to prevent open redirects."""
    if not url:
        return fallback
    url = url.strip()
    if not url.startswith("/") or url.startswith("//") or "\\" in url:
        return fallback
    parsed = urlparse(url)
    if parsed.scheme or parsed.netloc:
        return fallback
    return url


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """Return the logged-in active User or None."""
    user_id = request.session.get(USER_SESSION_KEY)
    if not user_id:
        return None
    try:
        uid = int(user_id)
    except (TypeError, ValueError):
        request.session.pop(USER_SESSION_KEY, None)
        return None
    user = db.get(User, uid)
    if not user or not user.is_active:
        request.session.pop(USER_SESSION_KEY, None)
        return None
    return user


def get_current_user(user: User | None = Depends(get_optional_user)) -> User:
    """Require an authenticated customer or admin user."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            detail="Authentication required",
            headers={"Location": "/login"},
        )
    return user


def require_admin(user: User | None = Depends(get_optional_user)) -> User:
    """Require an authenticated administrator."""
    if not user:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            detail="Admin login required",
            headers={"Location": "/login?next=/admin"},
        )
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access is required to view this page.",
        )
    return user
