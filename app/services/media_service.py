"""Safe image upload validation and approved URL checks."""

from __future__ import annotations

import io
import uuid
from urllib.parse import urlparse

from fastapi import UploadFile
from PIL import Image, UnidentifiedImageError

from app.config import get_settings

ALLOWED_FORMATS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}


def validate_image_url(raw_url: str | None) -> str | None:
    """Allow local /static/ paths or standard http/https image URLs only."""
    if not raw_url:
        return None
    url = raw_url.strip()
    if not url:
        return None
    if url.startswith("/static/"):
        if ".." in url:
            raise ValueError("Invalid image path.")
        return url
    parsed = urlparse(url)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return url
    raise ValueError("Image URL must start with https://, http://, or /static/.")


async def save_validated_image_upload(upload: UploadFile) -> str:
    """Verify real image bytes with Pillow, enforce size & format, store under UUID filename."""
    settings = get_settings()
    data = await upload.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(data) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        mb = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise ValueError(f"Image exceeds the {mb} MB upload limit.")

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise ValueError("Only PNG, JPEG, and WebP images are supported.")
            ext = ALLOWED_FORMATS[fmt]
            # Re-save stripped clean image to remove any malformed metadata
            dest_name = f"{uuid.uuid4().hex}{ext}"
            dest_path = settings.upload_path / dest_name
            if fmt == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            img.save(dest_path, format=fmt, optimize=True)
    except UnidentifiedImageError as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc

    return f"/static/uploads/{dest_name}"
