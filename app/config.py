"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed runtime configuration with safe local development defaults."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Cart Pulse"
    APP_ENV: str = "development"
    DEBUG: bool = True

    SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-cart-pulse-2026"
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'data' / 'cartpulse.db').as_posix()}"

    SESSION_COOKIE_NAME: str = "cp_session"
    SESSION_COOKIE_SECURE: bool = False
    SESSION_COOKIE_SAMESITE: str = "lax"
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 24 * 14  # 14 days

    FREE_SHIPPING_THRESHOLD_PAISE: int = 99900  # ₹999
    STANDARD_SHIPPING_PAISE: int = 7900  # ₹79
    ITEMS_PER_PAGE: int = 12
    LOW_STOCK_THRESHOLD: int = 10

    MAX_UPLOAD_BYTES: int = 3 * 1024 * 1024  # 3 MB
    UPLOAD_DIR: str = str(BASE_DIR / "app" / "static" / "uploads")

    ADMIN_NAME: str = "Cart Pulse Admin"
    ADMIN_EMAIL: str = "admin@cartpulse.in"
    ADMIN_PASSWORD: str = "ChangeMeAdmin!2026"

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @property
    def upload_path(self) -> Path:
        path = Path(self.UPLOAD_DIR)
        if not path.is_absolute():
            path = BASE_DIR / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def sqlite_file_path(self) -> Path | None:
        if self.DATABASE_URL.startswith("sqlite:///"):
            raw = self.DATABASE_URL.removeprefix("sqlite:///")
            if raw == ":memory:":
                return None
            p = Path(raw)
            if not p.is_absolute():
                p = BASE_DIR / p
            return p
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
