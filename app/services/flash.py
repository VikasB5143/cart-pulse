"""Session-based flash notifications for Post/Redirect/Get flows."""

from __future__ import annotations

from fastapi import Request

FLASH_KEY = "_flashes"


def add_flash(request: Request, message: str, category: str = "info") -> None:
    """Queue a flash alert ('success', 'error', 'warning', 'info')."""
    messages = list(request.session.get(FLASH_KEY, []))
    messages.append({"message": message, "category": category})
    request.session[FLASH_KEY] = messages


def pop_flashes(request: Request) -> list[dict[str, str]]:
    """Read and clear queued flash messages."""
    messages = request.session.pop(FLASH_KEY, [])
    if not isinstance(messages, list):
        return []
    return messages
