"""Request helpers shared by the route modules."""

import hmac

from fastapi import HTTPException, Request

from .auth import rate_allowed, staff_record
from .db import Database
from .errors import Forbidden
from .settings import Settings
from .teams import unread_count
from .text import clean_text


MAX_UPLOAD_BYTES = 1_500_000
SQLITE_INT = range(-2 ** 63, 2 ** 63)


def database(request: Request) -> Database:
    return request.app.state.database


def settings(request: Request) -> Settings:
    return request.app.state.settings


def page(request: Request, template: str, *, status: int = 200, **context):
    staff = getattr(request.state, "staff", None)
    if staff:
        with database(request).connect() as db:
            context.setdefault("unread", unread_count(db, staff))
    return request.app.state.templates.TemplateResponse(request, template, context, status_code=status)


def require_staff(request: Request, *, admin: bool = False) -> dict:
    staff = request.state.staff
    if not staff:
        raise HTTPException(401, "Sign in to open the staff workspace.")
    if admin and staff["role"] != "admin":
        raise HTTPException(403, "Only administrators can open this page.")
    return staff


async def staff_form(request: Request, *, admin: bool = False, max_fields: int = 16):
    """Read a signed-in staff form after checking its CSRF token."""
    staff = require_staff(request, admin=admin)
    form = await request.form(max_files=1, max_fields=max_fields, max_part_size=MAX_UPLOAD_BYTES)
    token = form.get("csrf", "")
    if not isinstance(token, str) or not hmac.compare_digest(token.encode(), request.state.csrf.encode()):
        raise HTTPException(403, "Reload this page before trying again.")
    return staff, form


def acting_staff(db, staff: dict) -> dict:
    """Reload the person inside a write transaction so a concurrent role or team change can't be bypassed."""
    fresh = staff_record(db, staff["id"])
    if not fresh:
        raise Forbidden("Your account is no longer active.")
    return fresh


def may_post(request: Request, scope: str, limit: int, seconds: int) -> None:
    client = request.client.host if request.client else "unknown"
    if not rate_allowed(database(request), scope, client, limit=limit, seconds=seconds):
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")


def form_text(form, key: str, *, multiline: bool = False) -> str:
    """A text field without control characters. Files or missing fields read as empty."""
    value = form.get(key, "")
    if not isinstance(value, str):
        return ""
    return value if multiline else clean_text(value)


def form_raw(form, key: str) -> str:
    """A text field exactly as sent (for passwords). Files or missing fields read as empty."""
    value = form.get(key, "")
    return value if isinstance(value, str) else ""


def form_int(form, key: str) -> int | None:
    """An integer field within SQLite's range, or None."""
    try:
        number = int(form_text(form, key))
    except ValueError:
        return None
    return number if number in SQLITE_INT else None
