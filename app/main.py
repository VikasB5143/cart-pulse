"""Cart Pulse FastAPI application entry point."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from app.config import get_settings
from app.database import get_db
from app.routers import admin, auth, cart, checkout, orders, storefront, wishlist
from app.security import USER_SESSION_KEY
from app.models import User
from app.templating import build_context, templates

logger = logging.getLogger("cartpulse")
settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    description="Cart Pulse — Shop at the speed of discovery.",
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url=None,
)

# Signed session cookie middleware (secure=True when served over HTTPS in production)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    session_cookie=settings.SESSION_COOKIE_NAME,
    same_site=settings.SESSION_COOKIE_SAMESITE,
    https_only=settings.SESSION_COOKIE_SECURE,
    max_age=settings.SESSION_MAX_AGE_SECONDS,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


STATIC_DIR = Path(__file__).resolve().parent / "static"
# Mount persistent upload directory FIRST so uploaded images survive redeploys
# even when UPLOAD_DIR points to a mounted disk (e.g. /var/data/uploads).
app.mount("/static/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Register modular routers
app.include_router(storefront.router)
app.include_router(auth.router)
app.include_router(wishlist.router)
app.include_router(cart.router)
app.include_router(checkout.router)
app.include_router(orders.router)
app.include_router(admin.router)


@app.get("/health", tags=["system"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME}


def _safe_error_context(request: Request, status_code: int, message: str) -> dict:
    db_dep = request.app.dependency_overrides.get(get_db, get_db)
    db_gen = db_dep()
    db = next(db_gen)
    try:
        user = None
        if "session" in request.scope:
            uid = request.session.get(USER_SESSION_KEY)
            if uid:
                try:
                    user = db.get(User, int(uid))
                except (TypeError, ValueError):
                    user = None
        return build_context(
            request,
            db=db,
            user=user,
            extra={
                "page_title": f"Error {status_code} — Cart Pulse",
                "status_code": status_code,
                "error_message": message,
            },
        )
    except Exception:
        return {
            "request": request,
            "app_name": settings.APP_NAME,
            "status_code": status_code,
            "error_message": message,
            "nav_categories": [],
            "cart_count": 0,
            "wishlist_count": 0,
            "flashes": [],
            "current_user": None,
            "csrf_token": "",
        }
    finally:
        try:
            next(db_gen)
        except StopIteration:
            pass


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code in (301, 302, 303, 307, 308) and exc.headers and "Location" in exc.headers:
        return RedirectResponse(url=exc.headers["Location"], status_code=exc.status_code)

    if exc.status_code == 403:
        tpl = "errors/403.html"
        msg = exc.detail or "You do not have permission to access this resource."
    elif exc.status_code == 404:
        tpl = "errors/404.html"
        msg = exc.detail or "The page or product you requested could not be found."
    else:
        tpl = "errors/500.html"
        msg = "Something went wrong while processing your request."

    ctx = _safe_error_context(request, exc.status_code, str(msg))
    return templates.TemplateResponse(request, tpl, ctx, status_code=exc.status_code)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    ctx = _safe_error_context(
        request,
        500,
        "We hit an unexpected issue. Please try again in a moment.",
    )
    return templates.TemplateResponse(request, "errors/500.html", ctx, status_code=500)
